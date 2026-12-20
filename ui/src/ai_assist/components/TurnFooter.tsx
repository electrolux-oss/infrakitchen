import { Alert, Button } from "../../ui";
import { AiAssistTurn } from "../types";

const STOP_MESSAGES: Record<string, string> = {
  max_iterations:
    "The AI stopped after reaching the limit of steps for one response. Ask it to continue.",
  max_tokens:
    "The response reached the output limit and was cut off. Ask the AI to continue.",
  refusal: "The model declined to continue this request.",
  cancelled: "You stopped this response.",
};

const formatTokens = (value?: number) =>
  value === undefined ? "0" : value.toLocaleString();

interface TurnFooterProps {
  turn: AiAssistTurn;
  onRetry?: () => void;
  /** A message is being sent: Retry waits for it. */
  retrying?: boolean;
}

/** How the last response ended and what it used. */
export const TurnFooter = ({ turn, onRetry, retrying }: TurnFooterProps) => {
  const usage = turn.usage ?? {};
  const stopMessage = turn.stopReason ? STOP_MESSAGES[turn.stopReason] : null;
  // sending the same message again cannot help when the conversation is too long
  const canRetry = !!onRetry && turn.stopReason !== "context_length";

  return (
    <div className="flex flex-col gap-2">
      {turn.status === "error" ? (
        <Alert
          severity="error"
          action={
            canRetry ? (
              <Button
                size="small"
                variant="text"
                onClick={onRetry}
                loading={retrying}
              >
                Retry
              </Button>
            ) : undefined
          }
        >
          {turn.error || "The response failed."}
        </Alert>
      ) : stopMessage ? (
        <Alert severity={turn.stopReason === "cancelled" ? "info" : "warning"}>
          {stopMessage}
        </Alert>
      ) : null}
      {turn.finishedAt && usage.iterations ? (
        <div className="text-caption text-fg-muted">
          {turn.model} · {formatTokens(usage.input_tokens)} input (
          {formatTokens(usage.cache_read_input_tokens)} cached) ·{" "}
          {formatTokens(usage.output_tokens)} output tokens
          {usage.tool_calls ? ` · ${usage.tool_calls} tool calls` : ""}
          {usage.write_calls ? ` (${usage.write_calls} changes)` : ""}
        </div>
      ) : null}
    </div>
  );
};
