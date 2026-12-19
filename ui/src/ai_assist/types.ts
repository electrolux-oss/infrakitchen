import type { GqlIntegrationShort } from "../integrations/graphql";

/** Provider-neutral content blocks, as the server stores them. */
export interface AiEntityRef {
  entity: string;
  id: string;
  name?: string | null;
}

export type AiContentBlock =
  | { type: "text"; text: string }
  | { type: "context"; text: string }
  | { type: "thinking"; text: string; redacted?: boolean }
  | {
      type: "tool_call";
      id: string;
      name: string;
      input: Record<string, unknown>;
      read_only?: boolean | null;
    }
  | {
      type: "tool_result";
      tool_call_id: string;
      tool_name: string;
      content: string;
      is_error: boolean;
      truncated: boolean;
      entities: AiEntityRef[];
    }
  | { type: "notice"; level: "info" | "warning" | "error"; text: string };

export type AiToolCallBlock = Extract<AiContentBlock, { type: "tool_call" }>;
export type AiToolResultBlock = Extract<
  AiContentBlock,
  { type: "tool_result" }
>;

export type AiTurnStatus =
  "pending" | "running" | "complete" | "error" | "cancelled";

export interface AiTurnUsage {
  input_tokens?: number;
  output_tokens?: number;
  cache_read_input_tokens?: number;
  cache_creation_input_tokens?: number;
  iterations?: number;
  tool_calls?: number;
  write_calls?: number;
}

export interface AiAssistTurn {
  id: string;
  conversationId: string;
  status: AiTurnStatus;
  stopReason: string | null;
  error: string | null;
  usage: AiTurnUsage;
  model: string;
  finishedAt: string | null;
}

export interface AiConversation {
  id: string;
  title: string;
  integrationId: string | null;
  integration: Pick<
    GqlIntegrationShort,
    "id" | "name" | "integrationProvider"
  > | null;
  createdAt: string;
  updatedAt: string;
  activeTurn: AiAssistTurn | null;
  latestTurn: AiAssistTurn | null;
}

export interface AiAssistMessage {
  id: string;
  seq: number;
  turnId: string;
  role: "user" | "assistant" | "tool";
  content: AiContentBlock[];
  model: string | null;
  stopReason: string | null;
  usage: AiTurnUsage | null;
  createdAt: string;
}

export interface AiAssistStreamEvent {
  type:
    | "turn_started"
    | "block_start"
    | "delta"
    | "reset"
    | "notice"
    | "tool_started"
    | "tool_finished"
    | "message_saved"
    | "turn_finished";
  seq: number;
  turnId: string;
  step: number | null;
  blockIndex: number | null;
  kind: string | null;
  text: string | null;
  toolCallId: string | null;
  toolName: string | null;
  isError: boolean | null;
  /** block_start of a tool call: whether the tool only reads. */
  readOnly: boolean | null;
  status: string | null;
  stopReason: string | null;
  error: string | null;
  level: string | null;
  entities: AiEntityRef[] | null;
}

/** Progress of a tool call while the response runs, from stream events. */
export type ToolRunState = "running" | "done" | "error";

/** A notice streamed while the response runs, e.g. a switch to a fallback model. */
export interface LiveNotice {
  /** `<turn>:<step>:notice:<n>`: dropped with the drafts of its step. */
  key: string;
  level: string;
  text: string;
}

/** A block the model is still writing, built from stream events. */
export interface AiDraftBlock {
  key: string;
  kind: "text" | "thinking" | "tool_call";
  text: string;
  toolCallId?: string | null;
  toolName?: string | null;
  readOnly?: boolean | null;
}
