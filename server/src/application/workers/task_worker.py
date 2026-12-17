import asyncio
import logging
import socket
import time
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from datetime import date, datetime, UTC
from typing import Any, Literal
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import inspect as sa_inspect
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError

from application.executors.task import ExecutorTask
from application.finops.sync.task import FinopsSyncTask, get_finops_sync_task
from application.resources.task import ResourceTask
from application.service_builds.task import ServiceBuildTask, get_service_build_task
from application.source_code_versions.task import SourceCodeVersionTask
from application.source_codes.task import SourceCodeTask
from application.storages.task import StorageTask
from application.workers.utils import (
    get_workflow_task,
    get_executor_task,
    get_source_code_task,
    get_source_code_version_task,
    get_storage_task,
    get_resource_task,
    get_workspace_task,
)
from application.worker_templates.dependencies import get_worker_template_service
from application.workflows.task import WorkflowTask
from application.workspaces.task import WorkspaceTask
from core.audit_logs.handler import fail_unfinished_audit_log_execution, set_audit_log_execution
from core.tools.task import ToolTask, get_tool_task
from core.config import Settings
from core.constants.model import EventType, ModelActions, ModelStatus
from core.dependencies import get_async_session
from core.utils.event_sender import flush_all_pending_senders
from core.notifications.controller import NotificationEvent, publish_notification_event
from core.notifications.text import action_label, entity_reference, notification_message, notification_title
from core.errors import (
    CannotProceed,
    ChildrenIsNotReady,
    CloudExecutionError,
    CloudWrongCredentials,
    EntityWrongState,
    ExitWithoutSave,
    ParentIsNotReady,
    TaskFailure,
)
from core.scheduler.executor import SchedulerExecutor
from core.task_queue.crud import TaskQueueCRUD
from core.task_queue.listener import listen_task_queue
from core.task_queue.model import TaskQueueItemDTO, TaskQueueKind
from core.task_queue.service import TaskQueueService
from core.users.dependencies import get_user_service
from core.users.model import UserDTO
from core.workers.crud import WorkerCRUD
from core.workers.functions import get_host_metadata
from core.workers.model import POOL_METADATA_KEY, WorkerDTO
from core.workers.service import WorkerService
from prometheus_client import Counter

logger = logging.getLogger("TaskWorker")


prometheus_counter = Counter("tasks_total", "Total executed tasks", ["job_type", "status"])


def error_details(e: Exception) -> dict[str, Any] | None:
    if not isinstance(e, ValidationError):
        return None
    # Inputs are omitted because they can contain configuration values or secrets
    return {
        "type": type(e).__name__,
        "title": e.title,
        "items": [
            {"loc": ".".join(str(part) for part in err["loc"]), "msg": err["msg"], "type": err["type"]}
            for err in e.errors(include_url=False, include_input=False)
        ],
    }


TaskController = (
    SourceCodeTask
    | SourceCodeVersionTask
    | StorageTask
    | ResourceTask
    | WorkspaceTask
    | ExecutorTask
    | WorkflowTask
    | ToolTask
    | ServiceBuildTask
    | FinopsSyncTask
)

SessionFactory = Callable[[], AbstractAsyncContextManager[AsyncSession]]


def _loaded_entity_name(task_controller: Any) -> str | None:
    """Name of the task's entity, read without lazy loading (the session may be rolled back already)."""
    instance = getattr(task_controller, f"{task_controller.logger.entity_name}_instance", None)
    if instance is None:
        return None
    state = sa_inspect(instance, raiseerr=False)
    name = state.dict.get("name") if state is not None else getattr(instance, "name", None)
    return name if isinstance(name, str) else None


class RequeueTask(Exception):
    """Raised by exception handlers to put the task back in the queue after ``delay`` seconds."""

    def __init__(self, delay: float):
        super().__init__(f"Requeue in {delay}s")
        self.delay: float = delay


class TaskWorker:
    """Pulls tasks from the DB task queue and runs them one at a time.

    The worker only connects outwards (to Postgres), so any number of workers can be
    started on any node: each one registers itself, claims tasks with a lease and keeps
    the lease alive with heartbeats while a task runs.
    """

    def __init__(
        self,
        name: str,
        session_factory: SessionFactory = get_async_session,
        settings: Settings | None = None,
    ) -> None:
        self.name: str = name
        self.session_factory: SessionFactory = session_factory
        self.settings: Settings = settings or Settings()
        self.worker: WorkerDTO = WorkerDTO(name=name, host=self.settings.WORKER_HOST or socket.gethostname())
        self.current_task: TaskQueueItemDTO | None = None
        # The running task's execution, so a lost lease can abort it
        self._execution: asyncio.Task[None] | None = None
        self._lease_lost: bool = False
        self._wakeup: asyncio.Event = asyncio.Event()
        self._stopping: asyncio.Event = asyncio.Event()

    @property
    def worker_id(self) -> UUID:
        if self.worker.id is None:
            raise ValueError("Worker ID is not set. Make sure to register the worker before processing tasks.")
        return self.worker.id

    @property
    def worker_template_id(self) -> UUID | None:
        """The template an on-demand worker was spawned from; it only runs tasks routed to it.
        None for static workers, which run tasks routed to no template."""
        return UUID(self.settings.WORKER_TEMPLATE_ID) if self.settings.WORKER_TEMPLATE_ID else None

    @asynccontextmanager
    async def queue(self) -> AsyncIterator[TaskQueueService]:
        async with self.session_factory() as session:
            yield TaskQueueService(crud=TaskQueueCRUD(session=session))

    @asynccontextmanager
    async def workers(self) -> AsyncIterator[WorkerService]:
        async with self.session_factory() as session:
            yield WorkerService(crud=WorkerCRUD(session=session))

    # Lifecycle

    async def register(self) -> None:
        self.worker.host_metadata = await get_host_metadata()
        if self.settings.WORKER_TEMPLATE_ID:
            self.worker.host_metadata[POOL_METADATA_KEY] = self.settings.WORKER_TEMPLATE_ID
        async with self.workers() as worker_service:
            self.worker = await worker_service.save_worker(self.worker)

    async def run(self) -> None:
        await self.register()
        logger.info(f"Worker {self.name} ({self.worker_id}) started")
        background = [
            asyncio.create_task(self.heartbeat_loop()),
            asyncio.create_task(self.listen_loop()),
        ]
        last_work_at = time.monotonic()
        try:
            while not self._stopping.is_set():
                try:
                    did_work = await self.run_once()
                except asyncio.CancelledError:
                    raise
                except Exception as e:
                    logger.error(f"Worker loop error: {e}", exc_info=True)
                    did_work = False
                if did_work:
                    last_work_at = time.monotonic()
                elif await self.idle_expired(last_work_at):
                    self.stop(f"idle for {self.settings.WORKER_IDLE_EXIT_SECONDS}s")
                else:
                    await self.wait_for_work()
        finally:
            for task in background:
                _ = task.cancel()
            await self.set_status("offline")
            logger.info(f"Worker {self.name} stopped")

    async def idle_expired(self, last_work_at: float) -> bool:
        """On-demand workers exit once idle long enough and no task is waiting for a worker."""
        idle_exit_seconds = self.settings.WORKER_IDLE_EXIT_SECONDS
        if idle_exit_seconds <= 0 or time.monotonic() - last_work_at < idle_exit_seconds:
            return False
        try:
            async with self.queue() as queue:
                if await queue.count_claimable(self.worker_template_id):
                    return False
            # Offline before the final check: the autoscaler stops counting this worker as free,
            # so a task queued from now on gets a new worker instead of waiting for this one
            await self.set_status("offline")
            async with self.queue() as queue:
                if await queue.count_claimable(self.worker_template_id) == 0:
                    return True
        except Exception as e:
            logger.error(f"Failed to check the task queue before idle exit: {e}")
        if self.worker.status == "offline":
            await self.set_status("free")
        return False

    def stop(self, reason: str = "draining") -> None:
        """Stop claiming new tasks; the current task is finished first."""
        logger.info(f"Worker {self.name} stops claiming tasks: {reason}")
        self._stopping.set()
        self._wakeup.set()

    async def wait_for_work(self) -> None:
        try:
            _ = await asyncio.wait_for(self._wakeup.wait(), timeout=self.settings.WORKER_POLL_INTERVAL)
        except TimeoutError:
            pass
        self._wakeup.clear()

    async def heartbeat_loop(self) -> None:
        while True:
            await asyncio.sleep(self.settings.WORKER_HEARTBEAT_SECONDS)
            try:
                await self.heartbeat()
            except Exception as e:
                logger.error(f"Heartbeat failed: {e}")

    async def heartbeat(self) -> None:
        async with self.workers() as worker_service:
            self.worker = await worker_service.save_worker(self.worker)
        # Lets idle workers of a disabled template exit without waiting for their idle timeout
        if await self.template_disabled():
            self.stop("its worker template is disabled or deleted")
        task = self.current_task
        if task is not None:
            async with self.queue() as queue:
                extended = await queue.heartbeat(task.id, self.worker_id, self.settings.WORKER_LEASE_SECONDS)
            if not extended:
                self.abort_current_task(task)

    def abort_current_task(self, task: TaskQueueItemDTO) -> None:
        """Stop a task this worker no longer owns.

        The lease expired (e.g. the worker lost the DB for longer than the lease) and another
        worker reaped the task, failing it and its entity. Carrying on would run e.g. a tofu
        apply in parallel with a retry the user starts after seeing the failure.
        """
        execution = self._execution
        if execution is None or execution.done() or self.current_task is not task:
            return
        logger.error(f"Lost the lease on task {task.id} ({task.entity} {task.entity_id}); aborting it")
        self._lease_lost = True
        _ = execution.cancel()

    async def listen_loop(self) -> None:
        """Wake up immediately on NOTIFY instead of waiting for the next poll."""
        await listen_task_queue(self._wakeup.set, name="Task queue")

    async def set_status(
        self, status: Literal["free", "busy", "offline"], task_info: dict[str, str] | None = None
    ) -> None:
        if self.worker.id is None:
            return
        try:
            async with self.workers() as worker_service:
                await worker_service.change_worker_status(self.worker.id, status)
                # Kept once the task finished, so the Workers page shows the last task of each worker
                if status == "busy":
                    await worker_service.set_current_task(self.worker.id, task_info)
            self.worker.status = status
        except Exception as e:
            logger.error(f"Failed to set worker status {status}: {e}")

    # Task processing

    async def run_once(self) -> bool:
        """Reap one dead worker's task or claim and run one queued task. Returns True if work was done."""
        async with self.queue() as queue:
            expired = await queue.claim_expired(
                self.worker_id, self.settings.WORKER_LEASE_SECONDS, self.worker_template_id
            )
        if expired is not None:
            await self.reap(expired)
            return True

        if self._stopping.is_set():
            return False

        if await self.template_disabled():
            # The tasks of a disabled template wait until it is enabled again
            self.stop("its worker template is disabled or deleted")
            return False

        async with self.queue() as queue:
            item = await queue.claim(self.worker_id, self.settings.WORKER_LEASE_SECONDS, self.worker_template_id)
        if item is None:
            return False

        await self.process_task(item)
        return True

    async def template_disabled(self) -> bool:
        """True for an on-demand worker whose worker template is no longer enabled: it must not take new tasks."""
        if self.worker_template_id is None:
            return False
        try:
            async with self.session_factory() as session:
                status = await get_worker_template_service(session).get_status(self.worker_template_id)
        except Exception as e:
            # Keep working rather than stalling the queue when the check itself fails
            logger.error(f"Failed to check the worker template status: {e}")
            return False
        return status != ModelStatus.ENABLED

    async def process_task(self, item: TaskQueueItemDTO) -> None:
        self.current_task = item
        task_info = {
            "task_id": str(item.id),
            "entity": item.entity,
            "entity_id": str(item.entity_id),
            "action": item.action or "",
            "started_at": datetime.now(UTC).isoformat(),
        }
        await self.set_status("busy", task_info)
        self._lease_lost = False
        self._execution = asyncio.create_task(self._execute_in_session(item))
        try:
            await self._execution
        except asyncio.CancelledError:
            if not self._lease_lost:
                raise
            # The reaper already failed the task and its entity; nothing left to record
            logger.warning(f"Task {item.id} aborted after losing its lease")
        except RequeueTask as e:
            async with self.queue() as queue:
                _ = await queue.requeue(item.id, self.worker_id, e.delay)
        except TaskFailure as e:
            async with self.queue() as queue:
                _ = await queue.fail(item.id, self.worker_id, str(e))
        except Exception as e:
            logger.error(f"Task {item.id} failed: {e}", exc_info=True)
            async with self.queue() as queue:
                _ = await queue.fail(item.id, self.worker_id, f"{type(e).__name__}: {e}")
        else:
            async with self.queue() as queue:
                _ = await queue.complete(item.id, self.worker_id)
        finally:
            self._execution = None
            self.current_task = None
            await self.set_status("free")
            async with self.workers() as worker_service:
                await worker_service.increment_tasks_completed(self.worker.id)

    async def _execute_in_session(self, item: TaskQueueItemDTO) -> None:
        async with self.session_factory() as session:
            try:
                await self.execute_task(session, item)
                # Write tasks and events buffered after the controller's last commit
                await flush_all_pending_senders()
            except BaseException:
                # Includes cancellation after a lost lease
                await session.rollback()
                raise

    async def execute_task(self, session: AsyncSession, item: TaskQueueItemDTO) -> None:
        if item.kind == TaskQueueKind.SCHEDULER_JOB:
            await self.process_scheduler_job(session, item)
            return

        task_controller = await self.build_task_controller(session, item)
        action = item.action

        audit_log_id = item.payload.get("audit_log_id")
        execution: dict[str, Any] = {
            "status": "running",
            "entity": item.entity,
            "action": action,
            "worker": self.worker.host,
            "attempt": item.retries + 1,
            "started_at": datetime.now(UTC).isoformat(),
        }
        await self._update_audit_log_execution(audit_log_id, execution)

        # Main task flow
        status = "failed"
        try:
            await task_controller.start_pipeline()
            status = "success"
            await self._send_success_notification(task_controller, action)
            prometheus_counter.labels(item.entity, "success").inc()
        except Exception as e:
            status = "failed"
            execution["error"] = f"{type(e).__name__}: {e}"
            if details := error_details(e):
                execution["error_details"] = details
            prometheus_counter.labels(item.entity, "error").inc()
            try:
                await self.handle_exception(e, item, task_controller, action)
            except RequeueTask:
                status = "retry"
                raise
        finally:
            if status == "failed" and await self._entity_is_healthy(task_controller):
                status = "warning"
            await self._add_log_footer(task_controller, status)
            finished_at = datetime.now(UTC)
            execution.update(
                status=status,
                finished_at=finished_at.isoformat(),
                duration_seconds=int(finished_at.timestamp()) - task_controller.logger.execution_start,
                details=getattr(task_controller.logger, "result", {}),
            )
            await self._update_audit_log_execution(audit_log_id, execution)

    async def build_task_controller(self, session: AsyncSession, item: TaskQueueItemDTO) -> TaskController:
        action = item.action
        if not action:
            raise CannotProceed("Action is not defined in task")

        if not item.entity_id:
            raise CannotProceed("Entity id is not defined in task")

        user_id = item.payload.get("user")
        if not user_id:
            raise CannotProceed("User is not defined in task")

        if not item.entity:
            raise CannotProceed("Entity controller is not defined in task")

        user = await get_user_service(session=session).get_dto_by_id(user_id)
        if not user:
            raise CannotProceed(f"User {user_id} not found")

        return await self.get_task_controller(
            session=session,
            entity_controller=item.entity,
            obj_id=item.entity_id,
            user=user,
            action=ModelActions(action),
            trace_id=item.payload.get("trace_id"),
            audit_log_id=item.payload.get("audit_log_id"),
            step_id=item.payload.get("step_id"),
            resource_id=item.payload.get("resource_id"),
            step_status=item.payload.get("step_status"),
            date_from=item.payload.get("date_from"),
            date_to=item.payload.get("date_to"),
        )

    async def process_scheduler_job(self, session: AsyncSession, item: TaskQueueItemDTO) -> None:
        job_id = item.payload.get("job_id")
        if not job_id:
            raise CannotProceed("Scheduler job_id is not defined in task")

        job_type = item.payload.get("job_type")
        if not job_type:
            raise CannotProceed("Scheduler job_type is not defined in task")

        job_script = item.payload.get("job_script")
        if not job_script:
            raise CannotProceed("Scheduler job_script is not defined in task")

        job_executor = SchedulerExecutor(session)

        await job_executor.execute(job_type=job_type, script=job_script)
        await session.commit()

    async def reap(self, item: TaskQueueItemDTO) -> None:
        """Fail a task whose worker died. IaC runs are never re-run automatically."""
        error = "Worker lost (lease expired)"
        logger.warning(f"Reaping task {item.id} ({item.entity} {item.entity_id}): {error}")
        if item.kind == TaskQueueKind.ENTITY_TASK:
            try:
                async with self.session_factory() as session:
                    task_controller = await self.build_task_controller(session, item)
                    task_controller.logger.error(error)
                    await task_controller.make_failed()
                    await task_controller.logger.save_log()
                    await session.commit()
                    await self.send_task_notification(task_controller, item.action, "failed", reason=error)
            except Exception as e:
                logger.error(f"Failed to mark entity of reaped task {item.id} as failed: {e}")

            if audit_log_id := item.payload.get("audit_log_id"):
                try:
                    await fail_unfinished_audit_log_execution(audit_log_id, error)
                except Exception as e:
                    logger.error(f"Failed to mark audit log {audit_log_id} of reaped task {item.id} as failed: {e}")

        async with self.queue() as queue:
            # claim_expired leased the task to this worker, so it may now fail it
            _ = await queue.fail(item.id, self.worker_id, error)

    async def get_task_controller(
        self,
        session: AsyncSession,
        entity_controller: str,
        obj_id: UUID,
        user: UserDTO,
        action: ModelActions,
        trace_id: str | None = None,
        audit_log_id: UUID | None = None,
        step_id: str | None = None,
        resource_id: str | None = None,
        step_status: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> TaskController:
        match entity_controller:
            case "source_code":
                return await get_source_code_task(
                    session=session,
                    obj_id=obj_id,
                    user=user,
                    action=action,
                    trace_id=trace_id,
                    audit_log_id=audit_log_id,
                )
            case "source_code_version":
                return await get_source_code_version_task(
                    session=session,
                    obj_id=obj_id,
                    user=user,
                    action=action,
                    trace_id=trace_id,
                    audit_log_id=audit_log_id,
                )
            case "storage":
                return await get_storage_task(
                    session=session,
                    obj_id=obj_id,
                    user=user,
                    action=action,
                    trace_id=trace_id,
                    audit_log_id=audit_log_id,
                )
            case "resource":
                return await get_resource_task(
                    session=session,
                    obj_id=obj_id,
                    user=user,
                    action=action,
                    trace_id=trace_id,
                    audit_log_id=audit_log_id,
                )
            case "workspace":
                return await get_workspace_task(
                    session=session,
                    obj_id=obj_id,
                    user=user,
                    action=action,
                    trace_id=trace_id,
                    audit_log_id=audit_log_id,
                )
            case "executor":
                return await get_executor_task(
                    session=session,
                    obj_id=obj_id,
                    user=user,
                    action=action,
                    trace_id=trace_id,
                    audit_log_id=audit_log_id,
                )
            case "workflow":
                return await get_workflow_task(
                    session=session,
                    obj_id=obj_id,
                    user=user,
                    action=action,
                    trace_id=trace_id,
                    step_id=step_id,
                    resource_id=resource_id,
                    step_status=step_status,
                )
            case "tool":
                return await get_tool_task(
                    session=session,
                    obj_id=obj_id,
                    user=user,
                    action=action,
                    trace_id=trace_id,
                    audit_log_id=audit_log_id,
                )
            case "service_build":
                return await get_service_build_task(
                    session=session,
                    obj_id=obj_id,
                    user=user,
                    action=action,
                    trace_id=trace_id,
                    audit_log_id=audit_log_id,
                )
            case "finops_cost_source":
                return await get_finops_sync_task(
                    session=session,
                    obj_id=obj_id,
                    user=user,
                    action=action,
                    trace_id=trace_id,
                    audit_log_id=audit_log_id,
                    date_from=date.fromisoformat(date_from) if date_from else None,
                    date_to=date.fromisoformat(date_to) if date_to else None,
                )
            case _:
                raise CannotProceed(f"Unknown entity controller: {entity_controller}")

    # Exception handling

    @staticmethod
    def retry_delay(item: TaskQueueItemDTO) -> float:
        """Back off 5s, 10s, 20s, ... between not-ready retries."""
        return 5.0 * (2**item.retries)

    async def _fail_timed_out(self, e, task_controller, action=None):
        task_controller.logger.error("Task is timed out")
        await task_controller.make_failed()
        await task_controller.logger.save_log()
        await self.send_task_notification(task_controller, action, "timed out")
        raise TaskFailure("Task is timed out") from e

    async def handle_is_not_ready_exception(self, e, item: TaskQueueItemDTO, task_controller, action=None):
        task_controller.logger.warning(f"{item.retries}/{item.max_retries} {e}")
        if item.retries >= item.max_retries:
            await self._fail_timed_out(e, task_controller, action)
        make_retry = getattr(task_controller, "make_retry", None)
        if make_retry is not None:
            await make_retry(item.retries, item.max_retries)
        await task_controller.logger.save_log()
        raise RequeueTask(self.retry_delay(item)) from e

    async def handle_is_not_right_state_exception(self, e, item: TaskQueueItemDTO, task_controller, action=None):
        if item.retries >= item.max_retries:
            await self._fail_timed_out(e, task_controller, action)
        await task_controller.logger.save_log()
        raise RequeueTask(self.retry_delay(item)) from e

    async def handle_generic_exception(self, e, task_controller, error_type, action=None):
        task_controller.logger.error(f"{error_type}: {e}")
        await task_controller.make_failed()
        await task_controller.logger.save_log()
        await self.send_task_notification(task_controller, action, "failed", reason=error_type)
        raise TaskFailure(f"{error_type}: {e}") from e

    async def handle_exit_without_state_exception(self, e, task_controller, action=None):
        error_message = f"ExitWithoutSave: {e}"
        task_controller.logger.error(error_message)
        await task_controller.logger.save_log()
        await self.send_task_notification(task_controller, action, "failed", reason=error_message)
        # The entity status is untouched, so tell the parent workflow or its step would wait forever.
        # A failed dry run has already reported its result, a drift check never belongs to a workflow.
        notify_workflow = getattr(task_controller, "_notify_workflow_callback", None)
        if notify_workflow is not None and action not in (
            ModelActions.DRYRUN,
            ModelActions.DRYRUN_WITH_TEMP_STATE,
            ModelActions.CHECK_DRIFT,
        ):
            await notify_workflow(step_status=ModelStatus.ERROR)
        raise TaskFailure(error_message) from e

    async def handle_unexpected_exception(self, e, task_controller, action=None):
        logger.error(f"Unhandled exception: {e}", exc_info=True)
        task_controller.logger.error("Unhandled exception occurred")
        await task_controller.make_failed()
        await task_controller.logger.save_log()

        error_message = f"UnhandledException: {e}"
        await self.send_task_notification(task_controller, action, "failed", reason=error_message)
        raise TaskFailure(error_message) from e

    async def send_task_notification(
        self,
        task_controller,
        action: str | None,
        outcome: Literal["succeeded", "failed", "timed out"],
        reason: str | None = None,
    ):
        # a drift check is shown by the drift label, and only new drift is notified (ResourceDriftTask.check_drift)
        if action == ModelActions.CHECK_DRIFT:
            return
        logger.debug(f"Preparing to send notification - entity_id: {task_controller.logger.entity_id}")
        entity_type = task_controller.logger.entity_name
        entity_name = _loaded_entity_name(task_controller)
        action_text = action_label(action)
        entity = entity_reference(entity_type, entity_name, task_controller.logger.entity_id)
        outcome_text = "completed successfully" if outcome == "succeeded" else outcome
        message = f"{action_text} for {entity} {outcome_text}"
        event_message = NotificationEvent(
            message=notification_message(f"{message}: {reason}" if reason else message),
            title=notification_title(entity_type, f"{action_text} {outcome}"),
            status="success" if outcome == "succeeded" else "error",
            entity_id=task_controller.logger.entity_id,
            entity_type=entity_type,
            entity_name=entity_name,
            event_type=EventType.EXECUTE,
        )
        await publish_notification_event(event_message)

    async def _add_log_footer(self, task_controller, status: str):
        if not hasattr(task_controller.logger, "add_log_footer"):
            return
        try:
            task_controller.logger.add_log_footer(status)
            await task_controller.logger.save_log()
        except Exception as e:
            logger.error(f"Failed to save log footer: {e}", exc_info=True)

    async def _entity_is_healthy(self, task_controller) -> bool:
        """Task failed only in a side effect (e.g. workspace sync), the entity itself is fine"""
        if not hasattr(task_controller, "entity_is_healthy"):
            return False
        try:
            return await task_controller.entity_is_healthy()
        except Exception as e:
            logger.error(f"Failed to check entity state: {e}", exc_info=True)
            return False

    async def _update_audit_log_execution(self, audit_log_id: str | None, execution: dict[str, Any]):
        if not audit_log_id:
            return
        try:
            await set_audit_log_execution(audit_log_id, execution)
        except Exception as e:
            logger.error(f"Failed to save execution result to audit log {audit_log_id}: {e}", exc_info=True)

    async def _send_success_notification(self, task_controller, action):
        await self.send_task_notification(task_controller, action, "succeeded")

    async def handle_exception(self, e, item: TaskQueueItemDTO, task_controller, action=None):
        if isinstance(e, ParentIsNotReady) or isinstance(e, ChildrenIsNotReady):
            await self.handle_is_not_ready_exception(e, item, task_controller, action=action)
        elif isinstance(e, EntityWrongState):
            await self.handle_is_not_right_state_exception(e, item, task_controller, action=action)
        elif isinstance(e, CannotProceed):
            await self.handle_generic_exception(e, task_controller, "CannotProceed", action=action)
        elif isinstance(e, CloudWrongCredentials):
            await self.handle_generic_exception(e, task_controller, "CloudWrongCredentials", action=action)
        elif isinstance(e, CloudExecutionError):
            await self.handle_generic_exception(e, task_controller, "CloudExecutionError", action=action)
        elif isinstance(e, ExitWithoutSave):
            await self.handle_exit_without_state_exception(e, task_controller, action=action)
        elif isinstance(e, AssertionError):
            await self.handle_generic_exception(e, task_controller, "AssertionError", action=action)
        elif isinstance(e, IntegrityError):
            await self.handle_generic_exception(e, task_controller, "IntegrityError", action=action)
        elif isinstance(e, FileNotFoundError):
            await self.handle_generic_exception(e, task_controller, "FileNotFoundError", action=action)
        else:
            await self.handle_unexpected_exception(e, task_controller, action=action)
