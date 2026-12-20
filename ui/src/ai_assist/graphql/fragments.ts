import {
  buildNestedSelection,
  buildSelection,
} from "../../common/graphql/buildGraphqlFields";

export const AI_ASSIST_GRAPHQL_FIELDS = {
  turn: [
    "id",
    "conversationId",
    "status",
    "stopReason",
    "error",
    "usage",
    "model",
    "finishedAt",
  ] as const,
  conversation: [
    "id",
    "title",
    "integrationId",
    "createdAt",
    "updatedAt",
  ] as const,
  // the integration a conversation uses, as `aiConversations` returns it
  conversationIntegration: ["id", "name", "integrationProvider"] as const,
  message: [
    "id",
    "seq",
    "turnId",
    "role",
    "content",
    "model",
    "stopReason",
    "usage",
    "createdAt",
  ] as const,
  streamEvent: [
    "type",
    "seq",
    "turnId",
    "step",
    "blockIndex",
    "kind",
    "text",
    "toolCallId",
    "toolName",
    "isError",
    "readOnly",
    "status",
    "stopReason",
    "error",
    "level",
    "entities",
  ] as const,
};

export const AI_ASSIST_TURN_FIELDS = buildSelection(
  AI_ASSIST_GRAPHQL_FIELDS.turn,
);

export const AI_CONVERSATION_FIELDS = `
  ${buildSelection(AI_ASSIST_GRAPHQL_FIELDS.conversation)}
  ${buildNestedSelection("integration", buildSelection(AI_ASSIST_GRAPHQL_FIELDS.conversationIntegration))}
  ${buildNestedSelection("activeTurn", AI_ASSIST_TURN_FIELDS)}
  ${buildNestedSelection("latestTurn", AI_ASSIST_TURN_FIELDS)}
`;

export const AI_ASSIST_MESSAGE_FIELDS = buildSelection(
  AI_ASSIST_GRAPHQL_FIELDS.message,
);

export const AI_ASSIST_STREAM_EVENT_FIELDS = buildSelection(
  AI_ASSIST_GRAPHQL_FIELDS.streamEvent,
);
