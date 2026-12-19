from typing import Any
from uuid import uuid4

import pytest

import application.ai_assist.stream as stream_module
import core.pubsub as pubsub
from application.ai_assist.runner import MAX_STREAMED_ENTITY_BYTES, streamable_entity_refs
from application.ai_assist.stream import TurnStreamPublisher
from core.adapters.ai_types import AIEntityRef


@pytest.mark.asyncio
async def test_delta_events_fit_a_notify_payload_whatever_the_text(monkeypatch):
    """Control characters take 6 bytes each in JSON; streamed text is split so every event still fits."""
    published: list[tuple[str, dict[str, Any]]] = []

    async def fake_publish_many(messages):
        published.extend(messages)

    monkeypatch.setattr(stream_module.pubsub, "publish_many", fake_publish_many)
    publisher = TurnStreamPublisher(uuid4(), uuid4())

    await publisher.delta(0, 0, "text", "\x01" * 5000)
    await publisher.flush()

    assert "".join(data["text"] for _, data in published) == "\x01" * 5000
    for topic, data in published:
        assert len(pubsub.encode(topic, data).encode()) <= pubsub.MAX_PAYLOAD_BYTES


def test_streamed_entity_links_fit_a_notify_payload():
    # names of 80 four-byte characters: 20 links would not fit
    entities = [AIEntityRef(entity="resource", id=str(uuid4()), name="😀" * 200) for _ in range(30)]

    refs = streamable_entity_refs(entities)

    assert 0 < len(refs) < 20
    assert all(len(ref["name"]) == 80 for ref in refs)
    assert sum(pubsub.encoded_size(ref) for ref in refs) <= MAX_STREAMED_ENTITY_BYTES
