import { useNavigate } from "react-router";

import { useConfig } from "../../common/context/ConfigContext";
import { PermissionWrapper } from "../../common/wrappers/PermissionWrapper";
import { HeroChatBubbleLeftRightIcon } from "../../icons";
import { IconButton, Tooltip } from "../../ui";

/** Header shortcut to AI chat, shown while the feature is on. */
export const AiChatHeaderButton = () => {
  const { globalConfig, linkPrefix } = useConfig();
  const navigate = useNavigate();

  if (!globalConfig?.ai_chat) return null;

  return (
    <PermissionWrapper requiredPermission="api:ai_chat" permissionAction="read">
      <Tooltip title="AI chat">
        <IconButton
          className="border-0 bg-transparent hover:bg-transparent [&_svg]:size-4.5"
          size="small"
          aria-label="AI chat"
          onClick={() => navigate(`${linkPrefix}ai-chat`)}
        >
          <HeroChatBubbleLeftRightIcon />
        </IconButton>
      </Tooltip>
    </PermissionWrapper>
  );
};
