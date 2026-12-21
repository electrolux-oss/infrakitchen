"""Runs AI assist responses: the agent loop between the model and the InfraKitchen tools.

A response runs as a background task in the process that received the message, so it keeps going
when the user leaves the page. Each finished step is stored; progress is streamed through pubsub.
"""

import asyncio
import contextvars
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import core.pubsub as pubsub
from application.general_settings.dependencies import get_ai_assist_settings_service, get_mcp_settings_service
from application.general_settings.model import AiAssistSettingsDTO, McpSettingsDTO
from application.integrations.crud import IntegrationCRUD
from application.integrations.dependencies import get_integration_service
from application.integrations.model import IntegrationDTO
from core.adapters.ai_types import (
    AIBlockStartEvent,
    AIDeltaEvent,
    AIEntityRef,
    AIMessage,
    AINoticeBlock,
    AINoticeEvent,
    AIProviderError,
    AIStreamResetEvent,
    AIToolCallBlock,
    AIToolResultBlock,
    AITurnCompleteEvent,
    AITurnRequest,
    AIUsage,
)
from core.adapters.functions import connected_ai_adapter
from core.adapters.provider_adapters import AIProviderAdapter
from core.dependencies import get_async_session
from mcp_server.in_process import get_in_process_server

from .crud import AiAssistCRUD
from .history import dump_blocks, error_results, to_ai_message
from .model import AiAssistTurnStatus
from .prompts import system_prompt
from .service import close_open_tool_calls
from .stream import TurnStreamPublisher
from .tools import McpToolbox, ToolLimits
from .usage import record_turn_usage

logger = logging.getLogger(__name__)

# entity links sent with a tool_finished event, at most this many and bytes (the rest of the event is small,
# so it fits a NOTIFY payload); the stored result has all of them
MAX_STREAMED_ENTITY_REFS = 20
MAX_STREAMED_ENTITY_BYTES = 6000


def streamable_entity_refs(entities: list[AIEntityRef]) -> list[dict[str, Any]]:
    refs: list[dict[str, Any]] = []
    size = 0
    for ref in entities[:MAX_STREAMED_ENTITY_REFS]:
        item = ref.model_dump() | {"name": (ref.name or "")[:80]}
        size += pubsub.encoded_size(item)
        if size > MAX_STREAMED_ENTITY_BYTES:
            break
        refs.append(item)
    return refs


class TurnLeaseLost(Exception):
    """The turn was ended elsewhere (e.g. marked interrupted after missed heartbeats); stop without saving."""


@dataclass
class TurnOutcome:
    status: AiAssistTurnStatus = AiAssistTurnStatus.ERROR
    stop_reason: str | None = None
    error: str | None = None
    usage: AIUsage = field(default_factory=AIUsage)
    iterations: int = 0
    tool_calls: int = 0
    write_calls: int = 0

    def usage_dict(self) -> dict[str, Any]:
        return {
            **self.usage.model_dump(),
            "iterations": self.iterations,
            "tool_calls": self.tool_calls,
            "write_calls": self.write_calls,
        }


@dataclass
class TurnContext:
    turn_id: UUID
    conversation_id: UUID
    model: str
    authorization: str
    publisher: TurnStreamPublisher
    outcome: TurnOutcome
    # what an administrator allows the tools to do (Settings → MCP), read when the response starts
    mcp_settings: McpSettingsDTO
    # instructions and limits (Settings → AI Assist), read when the response starts
    ai_settings: AiAssistSettingsDTO
    # tool calls running now; if the response stops, they may have made their change
    running_calls: set[str] = field(default_factory=set)
    # tool calls of a saved step that have no stored result yet; only they need closing when the response ends
    open_calls: set[str] = field(default_factory=set)

    @property
    def client_tag(self) -> str:
        return f"infrakitchen-ai-assist/{self.conversation_id}"


class AiAssistTurnRunner:
    def __init__(self) -> None:
        self._tasks: dict[UUID, asyncio.Task[None]] = {}
        self._toolbox: McpToolbox | None = None
        self._shutting_down: bool = False

    def toolbox(self) -> McpToolbox:
        if self._toolbox is None:
            self._toolbox = McpToolbox(get_in_process_server())
        return self._toolbox

    def start(self, turn_id: UUID, authorization: str) -> None:
        """Run a pending response in the background. ``authorization`` is what the tools act with."""
        # a fresh context: nothing from the request (pending event senders, token scopes) leaks in
        task = asyncio.create_task(
            self._run(turn_id, authorization), name=f"ai-assist-{turn_id}", context=contextvars.Context()
        )
        self._tasks[turn_id] = task
        task.add_done_callback(lambda _: self._tasks.pop(turn_id, None))

    def cancel_local(self, turn_id: UUID) -> bool:
        task = self._tasks.get(turn_id)
        if task is None or task.done():
            return False
        _ = task.cancel()
        return True

    async def shutdown(self, grace_s: float = 5) -> None:
        self._shutting_down = True
        tasks = list(self._tasks.values())
        for task in tasks:
            _ = task.cancel()
        if tasks:
            _ = await asyncio.wait(tasks, timeout=grace_s)

    async def _run(self, turn_id: UUID, authorization: str) -> None:
        outcome = TurnOutcome()
        context: TurnContext | None = None
        side_tasks: list[asyncio.Task[None]] = []
        current = asyncio.current_task()
        started = False
        deadline: asyncio.Timeout | None = None
        turn_timeout = 0
        try:
            async with get_async_session() as session:
                crud = AiAssistCRUD(session)
                turn = await crud.get_turn(turn_id)
                if turn is None or turn.status != AiAssistTurnStatus.PENDING:
                    return
                now = datetime.now(UTC)
                turn.status = AiAssistTurnStatus.RUNNING
                turn.started_at = now
                turn.heartbeat_at = now
                integration = (
                    await IntegrationCRUD(session).get_by_id(turn.integration_id) if turn.integration_id else None
                )
                # an integration that authenticates through a linked AWS integration (Bedrock)
                adapter_kwargs: dict[str, Any] = {}
                if integration is not None and integration.configuration.get("aws_integration_id"):
                    aws_configuration = await get_integration_service(session).resolve_linked_aws_configuration(
                        IntegrationDTO.model_validate(integration).configuration
                    )
                    if aws_configuration:
                        adapter_kwargs["aws_configuration"] = aws_configuration
                rows = await crud.list_messages(turn.conversation_id)
                mcp_settings = await get_mcp_settings_service(session).get()
                ai_settings = await get_ai_assist_settings_service(session).get()
                await session.commit()
                started = True
                conversation_id = turn.conversation_id
                model = turn.model

            turn_timeout = ai_settings.turn_timeout_seconds
            publisher = TurnStreamPublisher(conversation_id, turn_id, ai_settings.stream_flush_ms)
            context = TurnContext(
                turn_id, conversation_id, model, authorization, publisher, outcome, mcp_settings, ai_settings
            )
            await publisher.emit("turn_started", status=AiAssistTurnStatus.RUNNING.value)

            if current is not None:
                side_tasks.append(asyncio.create_task(self._heartbeat(turn_id, current, ai_settings.heartbeat_seconds)))
                side_tasks.append(asyncio.create_task(self._listen_for_cancel(turn_id, current)))

            if integration is None:
                raise AIProviderError("The AI integration of this conversation was deleted.", "not_found")
            history = [to_ai_message(row) for row in rows]
            async with connected_ai_adapter(
                integration.integration_provider,
                integration.configuration,
                integration_id=integration.id,
                **adapter_kwargs,
            ) as adapter:
                async with asyncio.timeout(turn_timeout) as deadline:
                    outcome.stop_reason = await self._loop(adapter, history, context)
            outcome.status = AiAssistTurnStatus.COMPLETE
        except asyncio.CancelledError:
            outcome.status = AiAssistTurnStatus.CANCELLED
            outcome.stop_reason = "interrupted" if self._shutting_down else "cancelled"
            if self._shutting_down:
                outcome.status = AiAssistTurnStatus.ERROR
                outcome.error = "The response was interrupted because the server is shutting down."
            if current is not None:
                _ = current.uncancel()
        except TimeoutError as e:
            if deadline is not None and deadline.expired():
                outcome.stop_reason = "timeout"
                outcome.error = f"The response took longer than {turn_timeout} seconds and was stopped."
            else:
                # e.g. a database or network timeout, not the response's own limit
                outcome.error = f"Unexpected error: {e or 'timed out'}"
                logger.exception("AI assist response %s failed", turn_id)
        except TurnLeaseLost:
            logger.warning("AI assist response %s was ended elsewhere; stopped it", turn_id)
        except AIProviderError as e:
            outcome.error = str(e)
            # e.g. "context_length", so the UI can tell why
            outcome.stop_reason = e.kind
            logger.warning("AI assist response %s failed: %s (request %s)", turn_id, e, e.request_id)
        except Exception as e:
            outcome.error = f"Unexpected error: {e}"
            logger.exception("AI assist response %s failed", turn_id)
        finally:
            for task in side_tasks:
                _ = task.cancel()
            if started:
                await asyncio.shield(self._finalize(turn_id, outcome, context))

    async def _loop(self, adapter: AIProviderAdapter, history: list[AIMessage], context: TurnContext) -> str:
        settings = context.ai_settings
        toolbox = self.toolbox()
        specs = await toolbox.specs(context.mcp_settings)
        read_only = {spec.name: spec.read_only for spec in specs}
        publisher = context.publisher
        outcome = context.outcome

        for step in range(settings.max_tool_iterations):
            outcome.iterations = step + 1
            request = AITurnRequest(
                system=system_prompt(settings.instructions),
                messages=history,
                tools=specs,
                model=context.model,
                max_tokens=settings.max_tokens,
                max_json_retries=settings.max_json_retries,
            )
            complete: AITurnCompleteEvent | None = None
            async for event in adapter.stream_turn(request):
                if isinstance(event, AIDeltaEvent):
                    await publisher.delta(step, event.index, event.kind, event.text)
                elif isinstance(event, AIBlockStartEvent):
                    await publisher.emit(
                        "block_start",
                        step=step,
                        block_index=event.index,
                        kind=event.kind,
                        tool_call_id=event.tool_call_id,
                        tool_name=event.tool_name,
                        read_only=read_only.get(event.tool_name, False) if event.tool_name else None,
                    )
                elif isinstance(event, AINoticeEvent):
                    await publisher.emit("notice", step=step, level=event.level, text=event.text)
                elif isinstance(event, AIStreamResetEvent):
                    await publisher.emit("reset", step=step, text=event.reason)
                else:
                    complete = event
            if complete is None:
                raise AIProviderError("The provider ended the response without a result.")
            outcome.usage += complete.usage

            message = complete.message
            calls = message.tool_calls()
            for call in calls:
                call.read_only = read_only.get(call.name, False)

            if complete.stop_reason == "refusal":
                # the partial output is not kept; the user sees why the response stopped
                detail = f" ({complete.stop_detail})" if complete.stop_detail else ""
                notice = AINoticeBlock(level="warning", text=f"The model declined to continue{detail}.")
                await self._append(context, AIMessage(role="assistant", content=[notice]), "refusal")
                return "refusal"

            # added before saving: if the save fails, the finalizing step still checks the stored messages
            context.open_calls.update(call.id for call in calls)
            await self._append(context, message, complete.stop_reason, complete)
            history.append(message)

            if complete.stop_reason == "max_tokens":
                if calls:
                    # a truncated tool input parses as a valid partial object; never run it
                    results = error_results(calls, "The tool input was cut off by the output limit and was not run.")
                    tool_message = AIMessage(role="tool", content=results)
                    await self._append(context, tool_message)
                    context.open_calls.clear()
                return "max_tokens"
            if complete.stop_reason == "pause_turn":
                continue
            if not calls:
                return complete.stop_reason

            await self._run_tools(calls, history, context)

        return "max_iterations"

    async def _run_tools(self, calls: list[AIToolCallBlock], history: list[AIMessage], context: TurnContext) -> None:
        publisher = context.publisher
        outcome = context.outcome
        outcome.tool_calls += len(calls)
        outcome.write_calls += sum(1 for call in calls if not call.read_only)
        for call in calls:
            await publisher.emit("tool_started", tool_call_id=call.id, tool_name=call.name)

        context.running_calls.update(call.id for call in calls)
        results: list[AIToolResultBlock] = await self.toolbox().execute_all(
            calls, context.authorization, context.client_tag, ToolLimits.from_settings(context.ai_settings)
        )
        for result in results:
            await publisher.emit(
                "tool_finished",
                tool_call_id=result.tool_call_id,
                tool_name=result.tool_name,
                is_error=result.is_error,
                entities=streamable_entity_refs(result.entities),
            )
        tool_message = AIMessage(role="tool", content=list(results))
        await self._append(context, tool_message)
        context.running_calls.clear()
        context.open_calls.clear()
        history.append(tool_message)

    async def _append(
        self,
        context: TurnContext,
        message: AIMessage,
        stop_reason: str | None = None,
        complete: AITurnCompleteEvent | None = None,
    ) -> None:
        async with get_async_session() as session:
            crud = AiAssistCRUD(session)
            # the lock keeps another process from marking the turn interrupted while this step is saved
            if not await crud.lock_active_turn(context.turn_id):
                raise TurnLeaseLost()
            _ = await crud.append_message(
                {
                    "conversation_id": context.conversation_id,
                    "turn_id": context.turn_id,
                    "role": message.role,
                    "content": dump_blocks(message.content),
                    "provider": message.provider,
                    "model": message.model,
                    "stop_reason": stop_reason,
                    "provider_content": message.provider_content,
                    "usage": complete.usage.model_dump() if complete else None,
                }
            )
            await session.commit()
        await context.publisher.emit("message_saved")

    async def _finalize(self, turn_id: UUID, outcome: TurnOutcome, context: TurnContext | None) -> None:
        conversation_id: UUID | None = None
        try:
            async with get_async_session() as session:
                crud = AiAssistCRUD(session)
                turn = await crud.get_turn(turn_id, lock=True)
                if turn is None:
                    return
                if turn.status not in (AiAssistTurnStatus.PENDING, AiAssistTurnStatus.RUNNING):
                    # already finished, e.g. marked interrupted by another process
                    return
                reason = {
                    AiAssistTurnStatus.CANCELLED: "The response was stopped before this tool ran.",
                }.get(outcome.status, "The response ended before this tool ran.")
                # a response that stored every tool result (the usual end) has nothing to close
                if context is not None and context.open_calls:
                    _ = await close_open_tool_calls(crud, turn, reason, context.running_calls)
                turn.status = outcome.status
                turn.stop_reason = outcome.stop_reason
                turn.error = outcome.error
                turn.usage = outcome.usage_dict()
                turn.finished_at = datetime.now(UTC)
                await record_turn_usage(session, turn)
                await crud.touch_conversation(turn.conversation_id)
                conversation_id = turn.conversation_id
                await session.commit()
        except Exception:
            logger.exception("Could not finish AI assist response %s", turn_id)
            return

        if conversation_id is None:
            return
        publisher = context.publisher if context else TurnStreamPublisher(conversation_id, turn_id)
        await publisher.emit(
            "turn_finished",
            status=outcome.status.value,
            stop_reason=outcome.stop_reason,
            error=outcome.error,
        )

    async def _heartbeat(self, turn_id: UUID, task: asyncio.Task[Any], interval: float) -> None:
        """Extend the lease while the response runs; stop it when a cancel was stored or the turn ended elsewhere."""
        while True:
            await asyncio.sleep(interval)
            try:
                async with get_async_session() as session:
                    lease = await AiAssistCRUD(session).heartbeat(turn_id)
                    await session.commit()
            except Exception as e:
                logger.warning("AI assist heartbeat for %s failed: %s", turn_id, e)
                continue
            if not lease.active:
                logger.warning("AI assist response %s was ended elsewhere (lease lost); stopping it", turn_id)
            if not lease.active or lease.cancel_requested_at is not None:
                _ = task.cancel()
                return

    async def _listen_for_cancel(self, turn_id: UUID, task: asyncio.Task[Any]) -> None:
        try:
            async with pubsub.hub.subscribe(pubsub.ai_assist_control_topic(turn_id)) as messages:
                # a cancel sent before this subscription started (e.g. from another server) is only stored
                async with get_async_session() as session:
                    turn = await AiAssistCRUD(session).get_turn(turn_id)
                if turn is None or turn.cancel_requested_at is not None:
                    _ = task.cancel()
                    return
                async for message in messages:
                    if message.get("action") == "cancel":
                        _ = task.cancel()
                        return
        except asyncio.CancelledError:
            raise
        except Exception as e:
            logger.warning("AI assist cancel listener for %s failed: %s", turn_id, e)


ai_assist_runner = AiAssistTurnRunner()


async def request_cancel_everywhere(turn_id: UUID) -> None:
    """Stop a response, whichever process runs it. Call after the cancel request is committed."""
    if ai_assist_runner.cancel_local(turn_id):
        return
    try:
        await pubsub.publish(pubsub.ai_assist_control_topic(turn_id), {"action": "cancel"})
    except Exception as e:
        # the runner also sees the stored request on its next heartbeat
        logger.warning("Could not publish cancel for AI assist response %s: %s", turn_id, e)
