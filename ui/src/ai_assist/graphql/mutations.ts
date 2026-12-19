import {
  AI_ASSIST_MESSAGE_FIELDS,
  AI_ASSIST_TURN_FIELDS,
  AI_CONVERSATION_FIELDS,
} from "./fragments";

export const SEND_AI_ASSIST_MESSAGE = `
  mutation SendAiAssistMessage($input: AiAssistSendInput!) {
    sendAiAssistMessage(input: $input) {
      conversation { ${AI_CONVERSATION_FIELDS} }
      turn { ${AI_ASSIST_TURN_FIELDS} }
      userMessage { ${AI_ASSIST_MESSAGE_FIELDS} }
    }
  }
`;

export const CANCEL_AI_ASSIST_TURN = `
  mutation CancelAiAssistTurn($turnId: UUID!) {
    cancelAiAssistTurn(turnId: $turnId) { ${AI_ASSIST_TURN_FIELDS} }
  }
`;

export const DELETE_AI_CONVERSATION = `
  mutation DeleteAiConversation($id: UUID!) {
    deleteAiConversation(id: $id)
  }
`;
