import json
import logging
import os
from typing import Any

import aiofiles

from core.config import Settings
from core.custom_entity_log_controller import EntityLogger
from core.errors import ShellExecutionError

from core.tools.shell_client import ShellScriptClient

from .tf_drift import DriftResult, parse_drift_json, parse_drift_text
from .tf_summary import parse_apply_summary, parse_plan_summary

logger = logging.getLogger(__name__)


class OtfClient:
    """
    Terraform/OpenTofu Client
    """

    def __init__(
        self,
        workspace_path: str,
        environment_variables: dict[str, str],
        variables: dict[str, Any],
        backend_storage_config: str,
        logger: EntityLogger,
        tool_path: str | None = None,
        workspace: str | None = None,
    ):
        self.workspace_path: str = workspace_path
        self.environment_variables: dict[str, str] = environment_variables
        self._use_plugin_cache()
        self.backend_storage_config: str = backend_storage_config
        self.logger: EntityLogger = logger
        self.variables: dict[str, Any] = variables
        # path to a specific tofu/terraform executable, the runtime `tofu` is used when not set
        self.tool_path: str | None = tool_path
        # tofu workspace for backends keyed by workspace instead of a state path (pg)
        self.workspace: str | None = workspace

    def _use_plugin_cache(self) -> None:
        """Install providers from the worker's shared cache instead of downloading them for every task."""
        settings = Settings()
        cache_dir = settings.TF_PLUGIN_CACHE_DIR
        if not settings.TF_PLUGIN_CACHE_ENABLED or not cache_dir:
            return
        os.makedirs(cache_dir, exist_ok=True)
        _ = self.environment_variables.setdefault("TF_PLUGIN_CACHE_DIR", cache_dir)
        # without it, the cache is skipped for templates without a `.terraform.lock.hcl`;
        # the lock file it would "break" is thrown away with the task workspace
        _ = self.environment_variables.setdefault("TF_PLUGIN_CACHE_MAY_BREAK_DEPENDENCY_LOCK_FILE", "true")

    async def init_tf_workspace(self):
        await self._generate_tfvar()
        await self._generate_backend_tfvar()

    async def _generate_tfvar(self):
        self.logger.info('Generate the "terraform.tfvars.json" file with all variables')
        async with aiofiles.open(os.path.join(self.workspace_path, "terraform.tfvars.json"), "w") as f:
            _ = await f.write(
                json.dumps(
                    (self.variables),
                    indent=2,
                )
            )

    async def _generate_backend_tfvar(self) -> None:
        """
        Generate backend.tfvars file.

        This method generates a backend.tfvars file based on the provided configuration.
        It writes the file to the specified resource directory and returns the filename.
        """
        self.logger.info("Generate backend.tfvars file")
        if not self.backend_storage_config:
            raise ValueError("backend_storage_config is required")

        async with aiofiles.open(os.path.join(self.workspace_path, "backend.tfvars"), "w") as f:
            await f.write(self.backend_storage_config)

        self.logger.info(
            f"Backend config generated. {self.backend_storage_config} File path is {self.workspace_path}/backend.tfvars"
        )

    async def _run_command(self, command_args: str | list[str], log_stdout: bool = True) -> str:
        """
        Run Terraform command and print realtime output
        """

        self.logger.info(f"Running Tofu command: {command_args}")
        ssp = ShellScriptClient(
            command=self.tool_path or "tofu",
            command_args=command_args,
            workspace_path=self.workspace_path,
            environment_variables=self.environment_variables,
            logger=self.logger,
            log_stdout=log_stdout,
        )
        try:
            return await ssp.run_shell_command()
        except ShellExecutionError as e:
            raise ShellExecutionError(f"Tofu command {command_args} failed") from e

    async def init(self):
        """
        Initialize Terraform.

        This method initializes Terraform with the specified backend bucket.
        If no backend bucket is specified, Terraform is initialized without a backend.
        """
        self.logger.info("Initializing Tofu...")
        await self._run_command("init -force-copy -reconfigure -backend-config=backend.tfvars")
        if self.workspace:
            # TF_WORKSPACE can't be used, init fails when the workspace doesn't exist yet
            await self._run_command(["workspace", "select", "-or-create=true", self.workspace])

    async def apply(self, command_args: str = "-auto-approve=true"):
        """
        Apply Tofu configuration.
        """
        self.logger.info("Applying Tofu...")
        output = await self._run_command(f"apply {command_args}")
        self.logger.add_result(apply=parse_apply_summary(output))

    async def destroy(self, command_args: str = "-auto-approve=true"):
        """
        Destroy Tofu configuration.
        """
        self.logger.info("Destroying Tofu...")
        output = await self._run_command(f"destroy {command_args}")
        self.logger.add_result(destroy=parse_apply_summary(output))

    async def dry_run(self, command_args: str = "", destroy: bool = False):
        """
        Dry run Tofu configuration.
        """
        if destroy:
            self.logger.info("Planning Tofu destroy...")
            output = await self._run_command(f"plan -destroy {command_args}")
        else:
            output = await self._run_command(f"plan {command_args}")
        self.logger.add_result(plan=parse_plan_summary(output))

    async def drift_check(self) -> DriftResult:
        """
        Plan the configuration against the real infrastructure; the drift is what the next apply would change.
        Nothing is changed. The state is not locked: a plan doesn't write it, and InfraKitchen never runs two
        tasks of a resource at once, so a lock would only make an apply started outside of InfraKitchen fail
        while the check runs. The drift is read from `tofu show -json`; when that fails, from the plan output.
        """
        self.logger.info("Checking Tofu drift...")
        plan_file = "drift.tfplan"
        output = await self._run_command(f"plan -lock=false -input=false -out={plan_file}")
        try:
            # not logged: large, and it holds the attribute values of every object
            plan_json = await self._run_command(["show", "-json", plan_file], log_stdout=False)
            result = parse_drift_json(json.loads(plan_json))
        except Exception as e:
            self.logger.warning(f"Could not read the drift details, using the plan output instead: {e}")
            result = parse_drift_text(output)
        # the per-attribute changes stay out of the task result, they are saved with the drift
        self.logger.add_result(drift={key: value for key, value in result.summary.items() if key != "changes"})
        return result

    async def show_state_json(self) -> dict[str, Any]:
        """Pull the current v4 state JSON via `tofu state pull` without loading provider schemas or logging values."""
        raw = await self._run_command(["state", "pull"], log_stdout=False)
        if not raw or not raw.strip():
            raise ValueError("`tofu state pull` returned empty output")
        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            raise ValueError("`tofu state pull` did not return a JSON object")
        return parsed

    async def get_output(self) -> dict[str, Any]:
        """
        Get Tofu output.
        """
        result = await self._run_command("output -json")
        return json.loads(result)
