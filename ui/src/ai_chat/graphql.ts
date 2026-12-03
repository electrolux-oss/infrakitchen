const TURN_FIELDS = `
  id
  conversationId
  status
  stopReason
  error
  usage
  provider
  model
  createdAt
  startedAt
  finishedAt
`;

export const CONVERSATION_FIELDS = `
  id
  title
  model
  integrationId
  integration { id name integrationProvider }
  createdAt
  updatedAt
  activeTurn { ${TURN_FIELDS} }
  latestTurn { ${TURN_FIELDS} }
`;

export const MESSAGE_FIELDS = `
  id
  seq
  turnId
  role
  content
  model
  stopReason
  usage
  createdAt
`;

export const AI_CONVERSATIONS_QUERY = `
  query AiConversations($offset: Int!, $limit: Int!) {
    aiConversations(offset: $offset, limit: $limit) { ${CONVERSATION_FIELDS} }
  }
`;

export const AI_CONVERSATION_QUERY = `
  query AiConversation($id: UUID!) {
    aiConversation(id: $id) { ${CONVERSATION_FIELDS} }
  }
`;

export const AI_CHAT_MESSAGES_QUERY = `
  query AiChatMessages(
    $conversationId: UUID!
    $afterSeq: Int
    $beforeSeq: Int
    $limit: Int!
  ) {
    aiChatMessages(
      conversationId: $conversationId
      afterSeq: $afterSeq
      beforeSeq: $beforeSeq
      limit: $limit
    ) {
      ${MESSAGE_FIELDS}
    }
  }
`;

export const AI_INTEGRATIONS_QUERY = `
  query AiIntegrations($filter: JSON) {
    integrations(filter: $filter, access: READ, sort: ["name", "ASC"]) {
      id
      name
      integrationProvider
    }
  }
`;

export const SEND_AI_CHAT_MESSAGE = `
  mutation SendAiChatMessage($input: AiChatSendInput!) {
    sendAiChatMessage(input: $input) {
      conversation { ${CONVERSATION_FIELDS} }
      turn { ${TURN_FIELDS} }
      userMessage { ${MESSAGE_FIELDS} }
    }
  }
`;

export const CANCEL_AI_CHAT_TURN = `
  mutation CancelAiChatTurn($turnId: UUID!) {
    cancelAiChatTurn(turnId: $turnId) { ${TURN_FIELDS} }
  }
`;

export const DELETE_AI_CONVERSATION = `
  mutation DeleteAiConversation($id: UUID!) {
    deleteAiConversation(id: $id)
  }
`;

export const AI_CHAT_STREAM_SUBSCRIPTION = `
  subscription AiChatStream($conversationId: UUID!) {
    aiChatStream(conversationId: $conversationId) {
      type
      seq
      turnId
      step
      blockIndex
      kind
      text
      toolCallId
      toolName
      isError
      readOnly
      status
      stopReason
      error
      level
      entities
    }
  }
`;

export const AI_MODELS_QUERY = `
  query AiModels($integrationId: UUID!) {
    aiModels(integrationId: $integrationId) {
      id
      displayName
    }
  }
`;
