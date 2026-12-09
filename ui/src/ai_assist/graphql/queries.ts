import { INTEGRATION_SHORT_FIELDS } from "../../integrations/graphql/fragments";

import {
  AI_ASSIST_MESSAGE_FIELDS,
  AI_ASSIST_STREAM_EVENT_FIELDS,
  AI_CONVERSATION_FIELDS,
} from "./fragments";

export const AI_CONVERSATIONS_QUERY = `
  query AiConversations($offset: Int!, $limit: Int!) {
    aiConversations(offset: $offset, limit: $limit) { ${AI_CONVERSATION_FIELDS} }
  }
`;

export const AI_CONVERSATION_QUERY = `
  query AiConversation($id: UUID!) {
    aiConversation(id: $id) { ${AI_CONVERSATION_FIELDS} }
  }
`;

export const AI_ASSIST_MESSAGES_QUERY = `
  query AiAssistMessages(
    $conversationId: UUID!
    $afterSeq: Int
    $limit: Int!
  ) {
    aiAssistMessages(
      conversationId: $conversationId
      afterSeq: $afterSeq
      limit: $limit
    ) {
      ${AI_ASSIST_MESSAGE_FIELDS}
    }
  }
`;

/** Enabled AI integrations the user can read, so can chat with. */
export const AI_INTEGRATIONS_QUERY = `
  query AiIntegrations($filter: JSON) {
    integrations(filter: $filter, access: READ, sort: ["name", "ASC"]) {
      ${INTEGRATION_SHORT_FIELDS}
    }
  }
`;

export const AI_ASSIST_STREAM_SUBSCRIPTION = `
  subscription AiAssistStream($conversationId: UUID!) {
    aiAssistStream(conversationId: $conversationId) { ${AI_ASSIST_STREAM_EVENT_FIELDS} }
  }
`;
