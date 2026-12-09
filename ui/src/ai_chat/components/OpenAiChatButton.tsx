import { useNavigate } from "react-router";

import { useConfig } from "../../common/context/ConfigContext";
import { usePermissionProvider } from "../../common/context/PermissionContext";
import { HeroChatBubbleLeftRightIcon } from "../../icons";
import { IntegrationType } from "../../integrations/types";
import { Button } from "../../ui";
import { ENTITY_STATUS } from "../../utils/constants";

/** Navigation state the AI chat page reads to preselect an integration. */
export interface AiChatLocationState {
  integration_id?: string;
}

interface OpenAiChatButtonProps {
  integration: {
    id?: string;
    integrationType?: string | null;
    status?: string | null;
  };
  /** Forwarded to the button, e.g. `w-full` in a card footer. */
  className?: string;
}

/**
 * "Open chat" for an enabled AI integration: starts a new AI chat with it.
 * Hidden for other integrations, when AI chat is off or not permitted.
 */
export const OpenAiChatButton = ({
  integration,
  className,
}: OpenAiChatButtonProps) => {
  const { globalConfig, linkPrefix } = useConfig();
  const { checkActionPermission } = usePermissionProvider();
  const navigate = useNavigate();

  if (
    !integration.id ||
    integration.integrationType !== IntegrationType.AI ||
    integration.status !== ENTITY_STATUS.ENABLED ||
    !globalConfig?.ai_chat ||
    !checkActionPermission("api:ai_chat", "read")
  )
    return null;

  const state: AiChatLocationState = { integration_id: integration.id };
  return (
    <Button
      className={className}
      startIcon={<HeroChatBubbleLeftRightIcon />}
      onClick={() => navigate(`${linkPrefix}ai-chat`, { state })}
    >
      Open chat
    </Button>
  );
};
