import { useNavigate } from "react-router";

import { useConfig } from "../../common/context/ConfigContext";
import { useHasPermission } from "../../common/wrappers/PermissionWrapper";
import { HeroSparklesIcon } from "../../icons";
import { IconButton, Tooltip } from "../../ui";
import { useAiIntegrations } from "../hooks/useAiIntegrations";

/** Header shortcut to AI Assist, shown when it is on, the user may use it and an admin has set up an AI integration. */
export const AiAssistHeaderButton = () => {
  const { globalConfig, linkPrefix } = useConfig();
  const navigate = useNavigate();
  const allowed = useHasPermission("api:ai_assist", "read");
  const { integrations } = useAiIntegrations(
    !!globalConfig?.ai_assist && allowed,
  );

  if (!globalConfig?.ai_assist || !allowed || integrations.length === 0) {
    return null;
  }

  return (
    <Tooltip title="AI Assist">
      <IconButton
        className="border-0 bg-transparent hover:bg-transparent [&_svg]:size-4.5"
        size="small"
        aria-label="AI Assist"
        onClick={() => navigate(`${linkPrefix}ai-assist`)}
      >
        <HeroSparklesIcon />
      </IconButton>
    </Tooltip>
  );
};
