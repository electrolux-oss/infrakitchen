import { useNavigate } from "react-router";

import { useConfig } from "../../common/context/ConfigContext";
import { usePermissionProvider } from "../../common/context/PermissionContext";
import { HeroChatBubbleLeftRightIcon } from "../../icons";
import { IntegrationType } from "../../integrations/types";
import { Button } from "../../ui";
import { ENTITY_STATUS } from "../../utils/constants";

/** Navigation state the AI assist page reads to preselect an integration. */
export interface AiAssistLocationState {
  integration_id?: string;
}

interface OpenAiAssistButtonProps {
  integration: {
    id?: string;
    integrationType?: string | null;
    status?: string | null;
  };
  /** Forwarded to the button, e.g. `w-full` in a card footer. */
  className?: string;
}

/**
 * "Open chat" for an enabled AI integration: starts a new AI assist with it.
 * Hidden for other integrations, when AI assist is off or not permitted.
 */
export const OpenAiAssistButton = ({
  integration,
  className,
}: OpenAiAssistButtonProps) => {
  const { globalConfig, linkPrefix } = useConfig();
  const { checkActionPermission } = usePermissionProvider();
  const navigate = useNavigate();

  if (
    !integration.id ||
    integration.integrationType !== IntegrationType.AI ||
    integration.status !== ENTITY_STATUS.ENABLED ||
    !globalConfig?.ai_assist ||
    !checkActionPermission("api:ai_assist", "read")
  )
    return null;

  const state: AiAssistLocationState = { integration_id: integration.id };
  return (
    <Button
      className={className}
      startIcon={<HeroChatBubbleLeftRightIcon />}
      onClick={() => navigate(`${linkPrefix}ai-assist`, { state })}
    >
      Open chat
    </Button>
  );
};
