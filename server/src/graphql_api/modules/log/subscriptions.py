import logging
from collections.abc import AsyncGenerator

import strawberry
from strawberry.types import Info

import core.pubsub as pubsub
from core.config import InfrakitchenConfig
from graphql_api.helpers import authenticate_subscription
from graphql_api.modules.log.permissions import check_log_entity_access

logger = logging.getLogger(__name__)


@strawberry.type
class LogStreamMessage:
    """A single log entry streamed from the execution pipeline."""

    entity_id: str
    entity: str
    level: str
    data: str
    revision: int
    execution_start: int
    audit_log_id: str | None = None
    created_at: str | None = None
    trace_id: str | None = None


@strawberry.type
class LogSubscription:
    @strawberry.subscription
    async def log_stream(
        self,
        info: Info,
        entity_name: str,
        entity_id: str,
    ) -> AsyncGenerator[LogStreamMessage, None]:
        """Subscribe to real-time log messages for a specific entity.

        Listens on the ``logs.<entity_name>.<entity_id>`` pubsub topic, where
        ``EntityLogger`` publishes saved lines in batches, and yields each line
        as a typed ``LogStreamMessage``.
        """
        if InfrakitchenConfig().websocket is False:
            raise PermissionError("WebSocket subscriptions are disabled")

        await authenticate_subscription(info)

        if not entity_name or not entity_id:
            raise ValueError("entity_name and entity_id are required")

        # Same permission as the logs query
        await check_log_entity_access(info, entity_name)

        topic = pubsub.logs_topic(entity_name, entity_id)
        logger.info("GraphQL subscription: listening on %s", topic)
        try:
            async with pubsub.hub.subscribe(topic) as batches:
                async for batch in batches:
                    for line in batch.get("lines", []):
                        yield LogStreamMessage(
                            entity_id=str(batch.get("entity_id", entity_id)),
                            entity=batch.get("entity", entity_name),
                            level=line.get("level", "info"),
                            data=line.get("data", ""),
                            revision=batch.get("revision", 1),
                            execution_start=batch.get("execution_start", 1),
                            audit_log_id=batch.get("audit_log_id"),
                            created_at=line.get("created_at"),
                            trace_id=batch.get("trace_id"),
                        )
        finally:
            logger.debug("GraphQL subscription: cleaned up log stream for %s", entity_id)
