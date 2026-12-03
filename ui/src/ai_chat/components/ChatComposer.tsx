import { KeyboardEvent, useState } from "react";

import { HeroPaperAirplaneIcon, HeroStopCircleIcon } from "../../icons";
import { Button, MenuItem, TextField } from "../../ui";
import { AiIntegrationOption, AiModelOption } from "../types";

import { ChatModelPicker } from "./ChatModelPicker";

interface ChatComposerProps {
  integrations: AiIntegrationOption[];
  integrationId: string;
  onIntegrationChange: (integrationId: string) => void;
  models: AiModelOption[];
  modelsLoading: boolean;
  modelsError: string | null;
  /** "" is the integration's default model. */
  model: string;
  onModelChange: (model: string) => void;
  responding: boolean;
  sending: boolean;
  onSend: (text: string) => Promise<boolean>;
  onStop: () => void;
}

/** Message input. Enter sends, Shift+Enter adds a line. */
export const ChatComposer = ({
  integrations,
  integrationId,
  onIntegrationChange,
  models,
  modelsLoading,
  modelsError,
  model,
  onModelChange,
  responding,
  sending,
  onSend,
  onStop,
}: ChatComposerProps) => {
  const [text, setText] = useState("");
  const canSend = !!text.trim() && !!integrationId && !responding && !sending;

  const submit = async () => {
    if (!canSend) return;
    const sent = await onSend(text.trim());
    if (sent) setText("");
  };

  const handleKeyDown = (event: KeyboardEvent<HTMLElement>) => {
    if (
      event.key === "Enter" &&
      !event.shiftKey &&
      !event.nativeEvent.isComposing
    ) {
      event.preventDefault();
      void submit();
    }
  };

  return (
    <div className="flex flex-col gap-2">
      <TextField
        multiline
        minRows={2}
        maxRows={10}
        fullWidth
        placeholder="Ask about your infrastructure, or ask for a change…"
        value={text}
        onChange={(event) => setText(event.target.value)}
        onKeyDown={handleKeyDown}
        disabled={sending}
        autoFocus
      />
      <div className="flex flex-wrap items-center gap-2">
        {integrations.length > 1 ? (
          <div className="w-56">
            <TextField
              select
              size="small"
              fullWidth
              value={integrationId}
              onChange={(event) => onIntegrationChange(event.target.value)}
              disabled={responding || sending}
            >
              {integrations.map((integration) => (
                <MenuItem key={integration.id} value={integration.id}>
                  {integration.name}
                </MenuItem>
              ))}
            </TextField>
          </div>
        ) : null}
        {integrationId ? (
          <ChatModelPicker
            models={models}
            loading={modelsLoading}
            error={modelsError}
            value={model}
            onChange={onModelChange}
            disabled={responding || sending}
          />
        ) : null}
        <span className="flex-1 text-caption text-fg-muted">
          The AI acts with your permissions. Check changes before approving
          them.
        </span>
        {responding ? (
          <Button startIcon={<HeroStopCircleIcon />} onClick={onStop}>
            Stop
          </Button>
        ) : (
          <Button
            variant="contained"
            startIcon={<HeroPaperAirplaneIcon />}
            onClick={() => void submit()}
            disabled={!canSend}
            loading={sending}
          >
            Send
          </Button>
        )}
      </div>
    </div>
  );
};
