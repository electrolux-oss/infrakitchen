import { useNavigate } from "react-router";

import { useConfig } from "../../common/context/ConfigContext";
import { usePermissionProvider } from "../../common/context/PermissionContext";
import { HeroSparklesIcon } from "../../icons";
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
    <div className="flex flex-col items-center gap-3 px-6 pt-24 pb-16 text-center">
      <HeroSparklesIcon className="size-10 text-fg-muted" />
      <h2 className="m-0 text-h6">
        {canCreate ? "Connect an AI provider" : "AI Assist isn't set up yet"}
      </h2>
      <p className="m-0 max-w-md text-body2 text-fg-muted">
        {canCreate
          ? "Pick a provider and add its API key, or point to your own llama.cpp server. Everyone with access to the integration can then chat here. The AI only sees and changes what each user is allowed to."
          : "An administrator needs to connect an AI model and give you access."}
      </p>
      {canCreate ? (
        <div className="flex flex-wrap justify-center gap-2">
          {AI_PROVIDERS.map((provider) => (
            <Button
              key={provider.slug}
              variant="outlined"
              startIcon={<provider.icon />}
              onClick={() =>
                navigate(`${linkPrefix}integrations/${provider.slug}/setup`)
              }
            >
              Connect {provider.name}
            </Button>
          ))}
        </div>
      ) : null}
    </div>
  );
};
