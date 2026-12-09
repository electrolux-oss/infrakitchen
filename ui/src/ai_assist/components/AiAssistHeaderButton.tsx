import { useNavigate } from "react-router";

import { useConfig } from "../../common/context/ConfigContext";
import { PermissionWrapper } from "../../common/wrappers/PermissionWrapper";
import { HeroChatBubbleLeftRightIcon } from "../../icons";
import { IconButton, Tooltip } from "../../ui";

/** Header shortcut to AI assist, shown while the feature is on. */
export const AiAssistHeaderButton = () => {
  const { globalConfig, linkPrefix } = useConfig();
  const navigate = useNavigate();

  if (!globalConfig?.ai_assist) return null;

  return (
    <PermissionWrapper
      requiredPermission="api:ai_assist"
      permissionAction="read"
    >
      <Tooltip title="AI assist">
        <IconButton
          className="border-0 bg-transparent hover:bg-transparent [&_svg]:size-4.5"
          size="small"
          aria-label="AI assist"
          onClick={() => navigate(`${linkPrefix}ai-assist`)}
        >
          <HeroChatBubbleLeftRightIcon />
        </IconButton>
      </Tooltip>
    </PermissionWrapper>
  );
};
