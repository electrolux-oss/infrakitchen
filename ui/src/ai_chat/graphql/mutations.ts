import {
  AI_CHAT_MESSAGE_FIELDS,
  AI_CHAT_TURN_FIELDS,
  AI_CONVERSATION_FIELDS,
} from "./fragments";

export const SEND_AI_CHAT_MESSAGE = `
  mutation SendAiChatMessage($input: AiChatSendInput!) {
    sendAiChatMessage(input: $input) {
      conversation { ${AI_CONVERSATION_FIELDS} }
      turn { ${AI_CHAT_TURN_FIELDS} }
      userMessage { ${AI_CHAT_MESSAGE_FIELDS} }
    }
  }
`;

export const CANCEL_AI_CHAT_TURN = `
  mutation CancelAiChatTurn($turnId: UUID!) {
    cancelAiChatTurn(turnId: $turnId) { ${AI_CHAT_TURN_FIELDS} }
  }
`;

export const DELETE_AI_CONVERSATION = `
  mutation DeleteAiConversation($id: UUID!) {
    deleteAiConversation(id: $id)
  }
`;
