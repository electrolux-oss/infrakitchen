import { useNavigate } from "react-router";

import { useConfig } from "../../common/context/ConfigContext";
import { usePermissionProvider } from "../../common/context/PermissionContext";
import { HeroChatBubbleLeftRightIcon } from "../../icons";
import { providers } from "../../integrations/constants";
import { IntegrationType } from "../../integrations/types";
import { Button } from "../../ui";

const AI_PROVIDERS = providers.filter(
  (provider) => provider.type === IntegrationType.AI,
);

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
          {AI_PROVIDERS.map((provider, index) => (
            <Button
              key={provider.slug}
              variant={index === 0 ? "contained" : "outlined"}
              startIcon={<provider.icon />}
              onClick={() =>
                navigate(`${linkPrefix}integrations/${provider.slug}/setup`)
              }
            >
              Connect {provider.name}
            </Button>
          ))}
        </div>
      ) : (
        <p className="m-0 text-body2 text-fg-muted">
          Ask an administrator to share an AI integration with you.
        </p>
      )}
    </div>
  );
};
