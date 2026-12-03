import { useNavigate } from "react-router";

import { useConfig } from "../../common/context/ConfigContext";
import { usePermissionProvider } from "../../common/context/PermissionContext";
import { HeroChatBubbleLeftRightIcon } from "../../icons";
import { AnthropicIcon, GeminiIcon, LlamaCppIcon } from "../../icons/Icons";
import { Button } from "../../ui";

/** Shown when the user can use no AI integration yet. */
export const NoAiIntegrationState = () => {
  const { linkPrefix } = useConfig();
  const { checkActionPermission } = usePermissionProvider();
  const navigate = useNavigate();
  const canCreate = checkActionPermission("api:integration", "write");

  return (
    <div className="flex flex-col items-center gap-3 px-6 py-16 text-center">
      <HeroChatBubbleLeftRightIcon className="size-10 text-fg-muted" />
      <h2 className="m-0 text-h6">Connect an AI provider</h2>
      <p className="m-0 max-w-md text-body2 text-fg-muted">
        AI chat uses an AI integration: a provider&apos;s API key or your own
        llama.cpp server. The AI reads and changes InfraKitchen with your own
        permissions.
      </p>
      {canCreate ? (
        <div className="flex flex-wrap justify-center gap-2">
          <Button
            variant="contained"
            startIcon={<AnthropicIcon />}
            onClick={() =>
              navigate(`${linkPrefix}integrations/anthropic/setup`)
            }
          >
            Connect Anthropic
          </Button>
          <Button
            variant="outlined"
            startIcon={<GeminiIcon />}
            onClick={() => navigate(`${linkPrefix}integrations/gemini/setup`)}
          >
            Connect Google Gemini
          </Button>
          <Button
            variant="outlined"
            startIcon={<LlamaCppIcon />}
            onClick={() => navigate(`${linkPrefix}integrations/llamacpp/setup`)}
          >
            Connect llama.cpp
          </Button>
        </div>
      ) : (
        <p className="m-0 text-body2 text-fg-muted">
          Ask an administrator to share an AI integration with you.
        </p>
      )}
    </div>
  );
};
