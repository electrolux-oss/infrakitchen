from collections import defaultdict
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
import logging
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from application.common.schema import DependencyConfig
from application.resources.schema import ResourceCreate, Variables
from application.resources.service import ResourceService
from application.source_code_versions.service import SourceCodeVersionService
from application.templates.service import TemplateService
from application.workflows.functions import resolve_parent_nodes, step_key
from application.workflows.model import Workflow, WorkflowStep
from application.workflows.schema import WiringRule, WorkflowResponse, WorkflowStepResponse
from application.workflows.service import WorkflowService
from core.base_models import PatchBodyModel
from core.constants.model import ModelActions, ModelState, ModelStatus, WorkflowAction
from core.custom_entity_log_controller import EntityLogger
from core.errors import CannotProceed
from core.users.model import UserDTO
from core.utils.event_sender import EventSender

logger = logging.getLogger(__name__)


class WorkflowTask:
    def __init__(
        self,
        session: AsyncSession,
        workflow_service: WorkflowService,
        workflow_instance: Workflow,
        template_service: TemplateService,
        resource_service: ResourceService,
        source_code_version_service: SourceCodeVersionService,
        logger: EntityLogger,
        user: UserDTO,
        event_sender: EventSender,
        action: ModelActions,
        step_id: str | None = None,
        step_status: str | None = None,
    ) -> None:
        self.session: AsyncSession = session
        self.workflow_service: WorkflowService = workflow_service
        self.workflow_instance: Workflow = workflow_instance
        self.workflow_pydantic: WorkflowResponse = WorkflowResponse.model_validate(workflow_instance)
        self.event_sender: EventSender = event_sender
        self.logger: EntityLogger = logger
        self.resource_service: ResourceService = resource_service
        self.template_service: TemplateService = template_service
        self.source_code_version_service: SourceCodeVersionService = source_code_version_service
        self.user: UserDTO = user
        self.action: ModelActions = action
        self.step_id: str | None = step_id
        # Result reported by a resource task that leaves the resource status untouched (dry run)
        self.step_status: str | None = step_status

    # workflow states
    async def start_pipeline(self):
        self.logger.debug(f"Starting pipeline for {self.workflow_pydantic.id} with action {self.action}")
        self.resource_service.audit_log_handler.trace_id = str(self.workflow_pydantic.id)
        match self.action:
            case ModelActions.EXECUTE:
                match self.workflow_instance.action:
                    case WorkflowAction.DESTROY:
                        await self.destroy_entity()
                    case WorkflowAction.PLAN:
                        await self.run_resource_steps(self.manage_plan_step, continue_on_error=True, rerunnable=True)
                    case WorkflowAction.APPLY:
                        await self.run_resource_steps(self.manage_apply_step, rerunnable=True)
                    case _:
                        await self.execute_entity()
            case _:
                raise CannotProceed(f"Unknown action: {self.action}")

    async def manage_resource(self, step: WorkflowStep):
        async def create_resource():
            if step.resource_id:
                self.logger.debug(f"Step {step.id} already has resource {step.resource_id}, skipping resource creation")
                return

            template = await self.template_service.get_by_id(step.template_id)
            if not template:
                raise CannotProceed(f"Template {step.template_id} not found for step {step.id}")

            name_pattern = step.resource_name or template.configuration.naming_convention
            if not name_pattern:
                raise CannotProceed(f"Template {template.id} does not have a naming convention defined")

            # Parents outside the workflow are selected explicitly, the others are created by earlier steps
            parent_resources = [r.id for r in step.parent_resource_ids]
            selected_parent_templates = {r.template_id for r in step.parent_resource_ids}
            parent_resources += [
                stp.resource_id
                for stp in self._parent_steps(
                    step, [parent.id for parent in template.parents if parent.id not in selected_parent_templates]
                )
                if stp.resource_id is not None
            ]

            # Resolve wired variables and dependency config from upstream resources
            wired_vars, wired_config = await self._resolve_wired_variables(step)
            if wired_vars:
                step.resolved_variables = {**step.resolved_variables, **wired_vars}
                flag_modified(step, "resolved_variables")
                self.logger.info(f"Resolved wired variables for step {step.id}: {list(wired_vars.keys())}")
            if wired_config:
                step.resolved_dependency_config = {**(step.resolved_dependency_config or {}), **wired_config}
                flag_modified(step, "resolved_dependency_config")
                self.logger.info(f"Resolved wired dependency config for step {step.id}: {list(wired_config.keys())}")

            storage_path = f"service-catalog/{template.template}/{name_pattern}/terraform.tfstate"
            resource = ResourceCreate(
                name=name_pattern,
                template_id=step.template_id,
                source_code_version_id=step.source_code_version_id,
                parents=parent_resources,
                integration_ids=[i.id for i in step.integration_ids],
                secret_ids=[s.id for s in step.secret_ids],
                variables=[Variables(name=k, value=v) for k, v in step.resolved_variables.items()],
                dependency_config=[
                    DependencyConfig(name=k, value=str(v), inherited_by_children=True)
                    for k, v in (step.resolved_dependency_config or {}).items()
                    if v is not None
                ],
                dependency_tags=[],
                # Abstract resources have no tf state
                storage_id=None if template.abstract else step.storage_id,
                storage_path=None if template.abstract else storage_path,
                workspace_id=None,
            )
            created_resource = await self.resource_service.create(
                resource=resource,
                requester=self.user,
            )
            step.resource_id = created_resource.id
            await self.change_step_status(
                step,
                new_status=ModelStatus.APPROVAL_PENDING,
                send_task=True,
            )

        if step.status == ModelStatus.PENDING or (step.status == ModelStatus.ERROR and step.resource_id is None):
            await self.change_step_status(
                step,
                new_status=ModelStatus.IN_PROGRESS,
            )
            await create_resource()
        elif step.status == ModelStatus.APPROVAL_PENDING and step.resource_id:
            self.logger.info(f"Step {step.id} is pending approval, approving resource {step.resource_id}")
            resource = await self.resource_service.get_by_id(step.resource_id)
            if not resource:
                raise CannotProceed(f"Resource {step.resource_id} not found for step {step.id}")

            if resource.status == ModelStatus.APPROVAL_PENDING:
                approved = await self.resource_service.patch_action(
                    resource.id,
                    PatchBodyModel(action=ModelActions.APPROVE),
                    requester=self.user,
                )
                await self.change_step_status(
                    step,
                    new_status=approved.status,
                    send_task=True,
                )
            else:
                await self.change_step_status(
                    step,
                    new_status=resource.status,
                    send_task=True,
                )

        elif step.resource_id:
            resource = await self.resource_service.get_by_id(step.resource_id)
            if not resource:
                raise CannotProceed(f"Resource {step.resource_id} not found for step {step.id}")

            if resource.status == ModelStatus.DONE:
                # Resource provisioning complete - mark step done
                step.completed_at = datetime.now(UTC)
                await self.change_step_status(
                    step,
                    new_status=ModelStatus.DONE,
                )
            elif resource.status == ModelStatus.READY:
                # Resource task will callback via trace_id when done
                resource = await self.resource_service.patch_action(
                    step.resource_id,
                    PatchBodyModel(action=ModelActions.EXECUTE),
                    requester=self.user,
                    trace_id=str(self.workflow_pydantic.id),
                )
                await self.change_step_status(
                    step,
                    new_status=resource.status,
                )
            elif resource.status == ModelStatus.ERROR and step.status != ModelStatus.ERROR:
                raise CannotProceed(f"Resource {resource.id} is in error state")
            elif resource.status == ModelStatus.ERROR and step.status == ModelStatus.ERROR:
                resource = await self.resource_service.patch_action(
                    step.resource_id,
                    PatchBodyModel(action=ModelActions.EXECUTE),
                    requester=self.user,
                    trace_id=str(self.workflow_pydantic.id),
                )
                await self.change_step_status(
                    step,
                    new_status=resource.status,
                )
            elif resource.status == ModelStatus.IN_PROGRESS:
                self.logger.debug(f"Step {step.id} resource {step.resource_id} still in progress, waiting for callback")
                await self.change_step_status(
                    step,
                    new_status=ModelStatus.IN_PROGRESS,
                )
            else:
                # Sync step status with resource status
                await self.change_step_status(
                    step,
                    new_status=resource.status,
                )
        else:
            raise CannotProceed(f"Step {step.id} is in unexpected state {step.status} without resource")

    async def execute_entity(self):
        self.logger.info(f"Executing workflow {self.workflow_pydantic.id}")

        if self.workflow_instance.status == ModelStatus.PENDING:
            self.workflow_instance.started_at = datetime.now(UTC)

        await self.change_entity_status(new_status=ModelStatus.IN_PROGRESS)

        # If a specific step_id was provided, process only that step
        if self.step_id:
            target_step = next((s for s in self.workflow_instance.steps if str(s.id) == self.step_id), None)
            if target_step and target_step.status == ModelStatus.PENDING:
                target_step.started_at = datetime.now(UTC)

            if target_step and target_step.status != ModelStatus.DONE:
                self.logger.info(f"Processing targeted step {self.step_id}")
                try:
                    await self.manage_resource(target_step)
                except Exception as exc:
                    await self.change_step_status(
                        target_step,
                        new_status=ModelStatus.ERROR,
                        error_message=str(exc),
                    )
                    await self.change_entity_status(new_status=ModelStatus.ERROR)
                    return

                # After targeted step completes, launch any newly unblocked steps
                if target_step.status == ModelStatus.DONE:
                    await self._launch_ready_steps()
                return

        # No specific step - process all ready steps (initial launch)
        await self._launch_ready_steps()

    async def _launch_ready_steps(self):
        """Find and launch all steps at the current position level."""
        # Group steps by position (already ordered by position via relationship)
        steps = self.workflow_instance.steps

        # Find the lowest position that has non-DONE steps
        current_position: int | None = None
        for step in steps:
            if step.status != ModelStatus.DONE:
                current_position = step.position
                break

        if current_position is None:
            # All steps are DONE
            self.logger.info("All workflow steps completed")
            self.workflow_instance.completed_at = datetime.now(UTC)
            await self.change_entity_status(new_status=ModelStatus.DONE)
            return

        # Check that all steps at prior positions are DONE
        for step in steps:
            if step.position < current_position and step.status != ModelStatus.DONE:
                self.logger.warning(f"Step {step.id} at position {step.position} is not done, cannot proceed")
                return

        # Collect all steps at the current position that need processing
        current_steps = [s for s in steps if s.position == current_position]

        # If any step at this level is in-progress, wait for callbacks
        if all(s.status in (ModelStatus.IN_PROGRESS) for s in current_steps):
            return

        has_error = False
        for step in current_steps:
            if step.status == ModelStatus.DONE:
                continue
            if step.status in (ModelStatus.IN_PROGRESS):
                continue

            try:
                await self.manage_resource(step)
            except Exception as exc:
                await self.session.rollback()
                has_error = True
                await self.change_step_status(
                    step,
                    new_status=ModelStatus.ERROR,
                    error_message=str(exc),
                )

        if has_error:
            await self.change_entity_status(new_status=ModelStatus.ERROR)
            return

        # If all steps at current position completed immediately, advance to next level
        all_current_done = all(s.status == ModelStatus.DONE for s in current_steps)
        if all_current_done:
            await self._launch_ready_steps()

    # change entity state depends on task state
    async def change_entity_status(
        self,
        new_status: ModelStatus | None = None,
        event_type: str = ModelActions.EXECUTE,
    ) -> None:
        if new_status:
            self.workflow_instance.status = new_status

        await self.session.commit()
        refreshed = await self.workflow_service.crud.get_by_id(self.workflow_pydantic.id)
        if refreshed:
            self.workflow_instance = refreshed

        response_model = WorkflowResponse.model_validate(self.workflow_instance)
        await self.event_sender.send_event(response_model, event_type)

    async def change_step_status(
        self,
        step: WorkflowStep,
        new_status: ModelStatus | None = None,
        error_message: str | None = None,
        send_task: bool = False,
    ) -> None:
        if new_status:
            step.status = new_status

        step.error_message = error_message

        await self.session.commit()
        refreshed = await self.workflow_service.crud.get_by_id(self.workflow_pydantic.id)
        if refreshed:
            self.workflow_instance = refreshed

        response_model = WorkflowResponse.model_validate(self.workflow_instance)
        await self.event_sender.send_event(response_model, ModelActions.EXECUTE)
        self.logger.info(f"Step {step.id} status updated to {step.status}")
        if send_task:
            await self.event_sender.send_task(
                self.workflow_pydantic.id,
                requester=self.user,
                action=ModelActions.EXECUTE,
                extra_metadata={"step_id": str(step.id)},
                delay_seconds=0,
            )
            self.logger.info(f"Sent task to process step {step.id}")
        # The commit above already flushed; write what was buffered after it now
        await self.event_sender.flush()

    def _parent_steps(self, step: WorkflowStep, parent_template_ids: list[UUID]) -> list[WorkflowStep]:
        """
        Steps creating the parents of ``step``. When a parent template has several copies,
        the parent is the copy wired into this step.
        """
        steps_by_node = {step_key(stp): stp for stp in self.workflow_instance.steps}
        nodes_by_template: dict[UUID, list[UUID]] = defaultdict(list)
        for node_id, stp in steps_by_node.items():
            nodes_by_template[stp.template_id].append(node_id)
        wiring = [WiringRule.model_validate(w) for w in self.workflow_instance.wiring_snapshot]

        parents, ambiguous = resolve_parent_nodes(step_key(step), parent_template_ids, nodes_by_template, wiring)
        if ambiguous:
            raise CannotProceed(
                f"Step '{step.node_label or step.id}' is wired from several or none of the copies of its parent "
                f"template {ambiguous[0]}, so its parent is unknown"
            )
        return [steps_by_node[node_id] for node_id in parents.values()]

    def _external_parent_resource_id(self, step: WorkflowStep, template_id: UUID) -> UUID | None:
        """
        The resource selected outside the workflow for ``template_id``: the parent selected for ``step``,
        else the one selected for another step, e.g. when ``step`` only reads outputs of the template.
        """
        for stp in [step, *self.workflow_instance.steps]:
            for parent in stp.parent_resource_ids:
                if parent.template_id == template_id:
                    return parent.id
        return None

    async def _source_value(self, resource_id: UUID, rule: WiringRule) -> tuple[bool, Any]:
        """Value of the wired output or dependency config of a resource, and whether it was found."""
        resource = await self.resource_service.get_by_id(resource_id)
        if not resource:
            self.logger.warning(f"Resource {resource_id} not found for wire {rule.source_output}")
            return False, None

        entries = resource.dependency_config if rule.source_type == "dependency_config" else resource.outputs
        for entry in entries:
            if entry.name == rule.source_output:
                return True, entry.value
        self.logger.warning(f"{rule.source_type} '{rule.source_output}' not found in resource {resource_id}")
        return False, None

    async def _resolve_wired_variables(self, step: WorkflowStep) -> tuple[dict[str, Any], dict[str, Any]]:
        """
        Resolve the wires targeting this step's blueprint node into input variables and dependency config.

        The source of a wire is an output or a dependency config value of:
        - a completed step of the workflow, read from its resource;
        - a template outside the workflow, read from the parent resource selected for it;
        - otherwise a constant block: the value is inferred from a completed step that
          received the same constant through another wire.
        """
        wired_vars: dict[str, Any] = {}
        wired_config: dict[str, Any] = {}
        node_id = step_key(step)
        # workflow_pydantic is a snapshot from the task start, so an upstream step completed
        # earlier in this same task would still look unfinished there; use the current state
        workflow = WorkflowResponse.model_validate(self.workflow_instance)
        step_by_node: dict[UUID, WorkflowStepResponse] = {step_key(s): s for s in workflow.steps}

        for rule in workflow.wiring_snapshot:
            if rule.target_node != node_id:
                continue

            target = wired_config if rule.target_type == "dependency_config" else wired_vars
            source_step = step_by_node.get(rule.source_node)

            if source_step:
                if source_step.resource_id and source_step.status == ModelStatus.DONE:
                    found, value = await self._source_value(source_step.resource_id, rule)
                    if found:
                        target[rule.target_variable] = value
                continue

            if external_resource_id := self._external_parent_resource_id(step, rule.source_template_id):
                found, value = await self._source_value(external_resource_id, rule)
                if found:
                    target[rule.target_variable] = value
                continue

            # Constant block: infer the value from another completed step it is wired to
            for other_rule in workflow.wiring_snapshot:
                if (
                    other_rule.source_node == rule.source_node
                    and other_rule.source_output == rule.source_output
                    and other_rule.target_node != node_id
                ):
                    other_step = step_by_node.get(other_rule.target_node)
                    if other_step and other_step.status == ModelStatus.DONE:
                        other_values = (
                            other_step.resolved_dependency_config
                            if other_rule.target_type == "dependency_config"
                            else other_step.resolved_variables
                        )
                        if other_rule.target_variable in other_values:
                            target[rule.target_variable] = other_values[other_rule.target_variable]
                            break
            else:
                self.logger.warning(
                    f"Could not resolve wire {rule.source_template_id}:{rule.source_output} → {rule.target_variable}"
                )

        return wired_vars, wired_config

    async def make_failed(self) -> None:
        await self.change_entity_status(new_status=ModelStatus.ERROR)

    async def destroy_entity(self):
        await self.run_resource_steps(self.manage_destroy_step)

    async def run_resource_steps(
        self,
        handler: Callable[[WorkflowStep], Awaitable[None]],
        continue_on_error: bool = False,
        rerunnable: bool = False,
    ):
        """
        Drive a workflow whose steps act on existing resources (destroy, plan, apply).

        Steps run level by level in position order. With continue_on_error a
        failed step does not stop the next levels; the workflow ends in ERROR
        once every step has finished. A rerunnable workflow that is DONE runs
        every step again when the user starts it.
        """
        self.logger.info(f"Running {self.workflow_instance.action} workflow {self.workflow_pydantic.id}")

        if rerunnable and not self.step_id and self.workflow_instance.status == ModelStatus.DONE:
            for step in self.workflow_instance.steps:
                step.status = ModelStatus.PENDING
                step.error_message = None
                step.started_at = None
                step.completed_at = None
            self.workflow_instance.status = ModelStatus.PENDING
            self.workflow_instance.completed_at = None

        if self.workflow_instance.status == ModelStatus.PENDING:
            self.workflow_instance.started_at = datetime.now(UTC)

        if continue_on_error and not self.step_id and self.workflow_instance.status == ModelStatus.ERROR:
            # A re-run of a finished workflow retries the steps that failed last time
            for step in self.workflow_instance.steps:
                if step.status == ModelStatus.ERROR:
                    step.status = ModelStatus.PENDING
                    step.error_message = None

        await self.change_entity_status(new_status=ModelStatus.IN_PROGRESS)

        if self.step_id:
            target_step = next((s for s in self.workflow_instance.steps if str(s.id) == self.step_id), None)
            if target_step and target_step.status == ModelStatus.PENDING:
                target_step.started_at = datetime.now(UTC)

            finished = self._finished_statuses(continue_on_error)
            if target_step and target_step.status not in finished:
                self.logger.info(f"Processing targeted step {self.step_id}")
                try:
                    await handler(target_step)
                except Exception as exc:
                    await self.change_step_status(
                        target_step,
                        new_status=ModelStatus.ERROR,
                        error_message=str(exc),
                    )

                if target_step.status == ModelStatus.ERROR and not continue_on_error:
                    await self.change_entity_status(new_status=ModelStatus.ERROR)
                    return

                if target_step.status in finished:
                    await self._launch_ready_level(handler, continue_on_error)
                return

        await self._launch_ready_level(handler, continue_on_error)

    @staticmethod
    def _finished_statuses(continue_on_error: bool) -> tuple[str, ...]:
        if continue_on_error:
            return (ModelStatus.DONE, ModelStatus.ERROR)
        return (ModelStatus.DONE,)

    async def _launch_ready_level(
        self,
        handler: Callable[[WorkflowStep], Awaitable[None]],
        continue_on_error: bool,
    ):
        """Find and launch all steps at the current lowest unfinished position."""
        finished = self._finished_statuses(continue_on_error)
        steps = self.workflow_instance.steps

        current_position: int | None = None
        for step in steps:
            if step.status not in finished:
                current_position = step.position
                break

        if current_position is None:
            failed = any(s.status == ModelStatus.ERROR for s in steps)
            self.logger.info(f"All workflow steps finished{' with errors' if failed else ''}")
            self.workflow_instance.completed_at = datetime.now(UTC)
            await self.change_entity_status(new_status=ModelStatus.ERROR if failed else ModelStatus.DONE)
            return

        for step in steps:
            if step.position < current_position and step.status not in finished:
                self.logger.warning(f"Step {step.id} at position {step.position} is not finished, cannot proceed")
                return

        current_steps = [s for s in steps if s.position == current_position]

        has_error = False
        for step in current_steps:
            if step.status in finished or step.status == ModelStatus.IN_PROGRESS:
                continue

            if step.status == ModelStatus.PENDING:
                step.started_at = datetime.now(UTC)
            try:
                await handler(step)
            except Exception as exc:
                await self.session.rollback()
                has_error = True
                await self.change_step_status(
                    step,
                    new_status=ModelStatus.ERROR,
                    error_message=str(exc),
                )

        if has_error and not continue_on_error:
            await self.change_entity_status(new_status=ModelStatus.ERROR)
            return

        if all(s.status in finished for s in current_steps):
            await self._launch_ready_level(handler, continue_on_error)

    async def manage_plan_step(self, step: WorkflowStep):
        """
        Drive a single plan step.

          PENDING     → issue DRYRUN with trace_id → IN_PROGRESS
          IN_PROGRESS → the dry run reports its result in step_status → DONE / ERROR

        A dry run never changes the resource status, so the result can only come
        from the callback.
        """
        if step.resource_id is None:
            raise CannotProceed(f"Plan step {step.id} has no resource_id")

        if step.status == ModelStatus.PENDING:
            resource = await self.resource_service.get_by_id(step.resource_id)
            if not resource:
                raise CannotProceed(f"Resource {step.resource_id} not found for plan step {step.id}")

            if resource.abstract:
                step.completed_at = datetime.now(UTC)
                await self.change_step_status(step, new_status=ModelStatus.DONE)
                return

            await self.resource_service.patch_action(
                step.resource_id,
                PatchBodyModel(action=ModelActions.DRYRUN),
                requester=self.user,
                trace_id=str(self.workflow_pydantic.id),
            )
            # Commits the resource's audit log along with the step
            await self.change_step_status(step, new_status=ModelStatus.IN_PROGRESS)
            return

        if self.step_status == ModelStatus.DONE:
            step.completed_at = datetime.now(UTC)
            await self.change_step_status(step, new_status=ModelStatus.DONE)
        elif self.step_status == ModelStatus.ERROR:
            await self.change_step_status(
                step, new_status=ModelStatus.ERROR, error_message="Plan failed, see the workflow logs"
            )
        else:
            # Only a lost worker reports back without a result
            await self.change_step_status(step, new_status=ModelStatus.ERROR, error_message="Plan did not finish")

    async def manage_apply_step(self, step: WorkflowStep):
        """
        Drive a single apply step. Approvals are never given here: a resource
        that needs one fails the step, and the user re-runs the workflow after
        approving it.

          PENDING / ERROR → issue EXECUTE with trace_id → IN_PROGRESS
          IN_PROGRESS     → resource DONE → DONE, resource ERROR → ERROR
        """
        if step.resource_id is None:
            raise CannotProceed(f"Apply step {step.id} has no resource_id")

        resource = await self.resource_service.get_by_id(step.resource_id)
        if not resource:
            raise CannotProceed(f"Resource {step.resource_id} not found for apply step {step.id}")

        if step.status == ModelStatus.ERROR and self.step_id:
            # Late callback for a failed step, e.g. a retried run that finished after all.
            # Failed applies are only re-run when the user runs the workflow again.
            if resource.status == ModelStatus.DONE:
                step.completed_at = datetime.now(UTC)
                await self.change_step_status(step, new_status=ModelStatus.DONE)
            return

        if step.status in (ModelStatus.PENDING, ModelStatus.ERROR):
            if resource.abstract:
                step.completed_at = datetime.now(UTC)
                await self.change_step_status(step, new_status=ModelStatus.DONE)
                return

            self._ensure_can_apply(resource)
            await self.resource_service.patch_action(
                step.resource_id,
                PatchBodyModel(action=ModelActions.EXECUTE),
                requester=self.user,
                trace_id=str(self.workflow_pydantic.id),
            )
            # Commits the resource's audit log along with the step
            await self.change_step_status(step, new_status=ModelStatus.IN_PROGRESS)
            return

        # Callback from the resource task: apply only queues it, so the status
        # seen here is the result of the run
        if self.step_status == ModelStatus.ERROR:
            raise CannotProceed(f"Apply failed for resource {resource.name}")
        if resource.status == ModelStatus.DONE:
            step.completed_at = datetime.now(UTC)
            await self.change_step_status(step, new_status=ModelStatus.DONE)
        elif resource.status == ModelStatus.ERROR:
            raise CannotProceed(f"Apply failed for resource {resource.name}")
        elif resource.status in (ModelStatus.QUEUED, ModelStatus.IN_PROGRESS):
            self.logger.debug(f"Apply step {step.id} resource {step.resource_id} still running, waiting for callback")
        else:
            raise CannotProceed(f"Resource {resource.name} has unexpected status {resource.status} after apply")

    @staticmethod
    def _ensure_can_apply(resource: Any) -> None:
        if resource.status == ModelStatus.APPROVAL_PENDING:
            raise CannotProceed(f"Resource {resource.name} is waiting for approval, approve it and run again")
        if resource.status == ModelStatus.REJECTED:
            raise CannotProceed(f"Resource {resource.name} changes were rejected")
        if resource.status in (ModelStatus.QUEUED, ModelStatus.IN_PROGRESS):
            raise CannotProceed(f"Resource {resource.name} is already running")
        if resource.state not in (ModelState.PROVISION, ModelState.PROVISIONED):
            raise CannotProceed(f"Resource {resource.name} cannot be applied in state {resource.state}")

    async def manage_destroy_step(self, step: WorkflowStep):
        """
        Drive a single destroy step through its lifecycle, mirroring
        manage_resource for the create path.

        State machine:
          PENDING + resource DESTROYED+DONE   → step DONE immediately (already finished)
          PENDING + resource in DESTROY state → skip re-issuing DESTROY, enter callback loop
          PENDING + resource not yet in destroy flow → call DESTROY action on resource
          APPROVAL_PENDING → call APPROVE, then EXECUTE with trace_id
          READY            → call EXECUTE with trace_id → IN_PROGRESS
          IN_PROGRESS      → wait for callback
          resource DESTROYED+DONE → step DONE
          ERROR            → raise CannotProceed
        """
        if step.resource_id is None:
            raise CannotProceed(f"Destroy step {step.id} has no resource_id")

        if step.status == ModelStatus.PENDING:
            resource = await self.resource_service.get_by_id(step.resource_id)
            if not resource:
                raise CannotProceed(f"Resource {step.resource_id} not found for destroy step {step.id}")

            # Resource already fully destroyed — mark step done immediately
            if resource.state == ModelState.DESTROYED and resource.status == ModelStatus.DONE:
                step.completed_at = datetime.now(UTC)
                await self.change_step_status(step, new_status=ModelStatus.DONE)
                return

            # Resource already in DESTROY flow — skip re-issuing DESTROY action,
            # enter the callback loop with the resource's current status
            if resource.state == ModelState.DESTROY:
                if resource.status == ModelStatus.ERROR:
                    # Previous attempt failed — retry by calling EXECUTE
                    await self.change_step_status(step, new_status=ModelStatus.IN_PROGRESS)
                    resource = await self.resource_service.patch_action(
                        step.resource_id,
                        PatchBodyModel(action=ModelActions.EXECUTE),
                        requester=self.user,
                        trace_id=str(self.workflow_pydantic.id),
                    )
                    await self.change_step_status(
                        step,
                        new_status=resource.status,
                        send_task=resource.status == ModelStatus.APPROVAL_PENDING,
                    )
                else:
                    await self.change_step_status(
                        step,
                        new_status=resource.status,
                        send_task=resource.status in (ModelStatus.APPROVAL_PENDING, ModelStatus.READY),
                    )
                return

            # Normal path: resource not yet in destroy flow — issue DESTROY
            await self.change_step_status(step, new_status=ModelStatus.IN_PROGRESS)
            resource = await self.resource_service.patch_action(
                step.resource_id,
                PatchBodyModel(action=ModelActions.DESTROY),
                requester=self.user,
                trace_id=str(self.workflow_pydantic.id),
            )
            # Reflect initial status back onto the step
            await self.change_step_status(
                step,
                new_status=resource.status,
                send_task=resource.status == ModelStatus.APPROVAL_PENDING,
            )
            return

        # For subsequent callbacks, load current resource state
        resource = await self.resource_service.get_by_id(step.resource_id)
        if not resource:
            raise CannotProceed(f"Resource {step.resource_id} not found for destroy step {step.id}")

        if resource.state == ModelState.DESTROYED and resource.status == ModelStatus.DONE:
            step.completed_at = datetime.now(UTC)
            await self.change_step_status(step, new_status=ModelStatus.DONE)

        elif resource.status == ModelStatus.APPROVAL_PENDING:
            self.logger.info(f"Destroy step {step.id}: approving resource {step.resource_id}")
            approved = await self.resource_service.patch_action(
                resource.id,
                PatchBodyModel(action=ModelActions.APPROVE),
                requester=self.user,
            )
            await self.change_step_status(
                step,
                new_status=approved.status,
                send_task=True,
            )

        elif resource.status == ModelStatus.READY:
            resource = await self.resource_service.patch_action(
                step.resource_id,
                PatchBodyModel(action=ModelActions.EXECUTE),
                requester=self.user,
                trace_id=str(self.workflow_pydantic.id),
            )
            await self.change_step_status(step, new_status=resource.status)

        elif resource.status == ModelStatus.IN_PROGRESS:
            self.logger.debug(
                f"Destroy step {step.id} resource {step.resource_id} still in progress, waiting for callback"
            )
            await self.change_step_status(step, new_status=ModelStatus.IN_PROGRESS)

        elif resource.status == ModelStatus.ERROR and step.status != ModelStatus.ERROR:
            raise CannotProceed(f"Resource {resource.id} is in error state during cascade destroy")

        elif resource.status == ModelStatus.ERROR and step.status == ModelStatus.ERROR:
            resource = await self.resource_service.patch_action(
                step.resource_id,
                PatchBodyModel(action=ModelActions.EXECUTE),
                requester=self.user,
                trace_id=str(self.workflow_pydantic.id),
            )
            await self.change_step_status(step, new_status=resource.status)

        else:
            await self.change_step_status(step, new_status=resource.status)
