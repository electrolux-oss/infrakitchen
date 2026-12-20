import { useNavigate } from "react-router";

import { useConfig } from "../../common/context/ConfigContext";
import { usePermissionProvider } from "../../common/context/PermissionContext";
import { HeroSparklesIcon } from "../../icons";
import { providers } from "../../integrations/constants";
import { IntegrationType } from "../../integrations/types";

const AI_PROVIDERS = providers
  .filter((provider) => provider.type === IntegrationType.AI)
  .sort((a, b) => a.name.localeCompare(b.name));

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
          ? "Connect a provider, then give users access so they can chat. Everyone's usage is billed to the connected account."
          : "An administrator needs to connect an AI model and give you access."}
      </p>
      {canCreate ? (
        <div className="mt-3 flex flex-wrap justify-center gap-2">
          {AI_PROVIDERS.map((provider) => (
            <button
              key={provider.slug}
              type="button"
              onClick={() =>
                navigate(`${linkPrefix}integrations/${provider.slug}/setup`)
              }
              className="flex cursor-pointer items-center gap-2.5 rounded-surface border border-solid border-divider bg-paper px-4 py-3 text-left text-fg transition-colors duration-100 hover:bg-hover focus-visible:bg-hover focus-visible:outline-2 focus-visible:outline-primary/35"
            >
              <provider.icon width="24" height="24" />
              <span className="truncate text-body2 font-medium">
                {provider.name}
              </span>
            </button>
          ))}
        </div>
      ) : null}
    </div>
  );
};
