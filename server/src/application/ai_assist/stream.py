"""Streams the progress of an AI assist response to browsers through pubsub.

Events are display-only: the stored messages are the source of truth. Text deltas are merged and
sent every few hundred milliseconds in chunks that fit a NOTIFY payload; large content (tool results)
is never sent here, only a `message_saved` event that tells the UI to fetch the stored message.
"""

import logging
import time
from typing import Any
from uuid import UUID

import core.pubsub as pubsub

logger = logging.getLogger(__name__)

# characters per delta event: UTF-8 takes up to 4 bytes each and JSON escapes up to 6 (control characters),
# so an event stays below pubsub.MAX_PAYLOAD_BYTES even then
MAX_DELTA_CHARS = 1200


class TurnStreamPublisher:
    def __init__(self, conversation_id: UUID, turn_id: UUID, flush_ms: int = 100):
        self.conversation_id: str = str(conversation_id)
        self.turn_id: str = str(turn_id)
        self.topic: str = pubsub.ai_assist_topic(conversation_id)
        self.flush_seconds: float = flush_ms / 1000
        self._seq: int = 0
        self._pending: list[dict[str, Any]] = []
        self._last_flush: float = time.monotonic()

    def _event(self, event_type: str, **fields: Any) -> dict[str, Any]:
        self._seq += 1
        return {
            "type": event_type,
            "seq": self._seq,
            "conversation_id": self.conversation_id,
            "turn_id": self.turn_id,
            **fields,
        }

    async def delta(self, step: int, block_index: int, kind: str, text: str) -> None:
        last = self._pending[-1] if self._pending else None
        if last and last["step"] == step and last["block_index"] == block_index and last["kind"] == kind:
            last["text"] += text
        else:
            self._pending.append({"step": step, "block_index": block_index, "kind": kind, "text": text})
        if time.monotonic() - self._last_flush >= self.flush_seconds:
            await self.flush()

    async def emit(self, event_type: str, **fields: Any) -> None:
        """Send an event after the deltas before it."""
        await self.flush(extra=(event_type, fields))

    async def flush(self, extra: tuple[str, dict[str, Any]] | None = None) -> None:
        events: list[dict[str, Any]] = []
        for pending in self._pending:
            text: str = pending["text"]
            for start in range(0, len(text), MAX_DELTA_CHARS):
                events.append(
                    self._event(
                        "delta",
                        step=pending["step"],
                        block_index=pending["block_index"],
                        kind=pending["kind"],
                        text=text[start : start + MAX_DELTA_CHARS],
                    )
                )
        self._pending = []
        self._last_flush = time.monotonic()
        if extra is not None:
            # numbered after the deltas so the order of `seq` is the order of events
            events.append(self._event(extra[0], **extra[1]))
        if not events:
            return
        try:
            await pubsub.publish_many((self.topic, event) for event in events)
        except Exception as e:
            # streaming is best effort; the UI reloads stored messages
            logger.warning("Could not publish AI assist events for %s: %s", self.turn_id, e)
