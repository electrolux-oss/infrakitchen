import type { CreateMenuOption } from "../common/components/buttons/CreateMenuButton";
import { entityIcons } from "../common/components/entities/entityIcons";

import { IntegrationType } from "./types";

/**
 * Create shortcuts for entities that use this integration: resources,
 * executors and storages for cloud integrations, code repositories for git
 * integrations. `globalConfig` says which providers storages and repository
 * imports support.
 */
export const integrationCreateOptions = (
  integration: {
    id?: string;
    integrationType?: string | null;
    integrationProvider?: string | null;
  },
  globalConfig?: {
    storage_provider_registry?: string[];
    git_provider_registry?: string[];
  },
): CreateMenuOption[] => {
  if (!integration.id) return [];
  const provider = integration.integrationProvider ?? "";
  const options: CreateMenuOption[] = [];

  if (integration.integrationType === IntegrationType.CLOUD) {
    options.push({
      label: "Resource",
      icon: entityIcons.resource,
      path: "resources/create",
      state: { integration_ids: [integration.id] },
      permission: "api:resource",
    });
    options.push({
      label: "Executor",
      icon: entityIcons.executor,
      path: "executors/create",
      state: { integration_ids: [integration.id] },
      permission: "api:executor",
    });
    if (globalConfig?.storage_provider_registry?.includes(provider)) {
      options.push({
        label: "Storage",
        icon: entityIcons.storage,
        path: "storages/create",
        state: { integration_id: integration.id, storage_provider: provider },
        permission: "api:storage",
      });
    }
  } else if (integration.integrationType === IntegrationType.GIT) {
    // SSH integrations (e.g. "github_ssh") belong to the base repository
    // provider ("github") in the import form. A provider the form doesn't
    // offer is left for the user to pick.
    const baseProvider = provider.replace(/_ssh$/, "");
    const repoProvider = globalConfig?.git_provider_registry?.includes(
      baseProvider,
    )
      ? baseProvider
      : undefined;
    options.push({
      label: "Code Repository",
      buttonLabel: "Import Repository",
      icon: entityIcons.source_code,
      path: "source_codes/create",
      state: {
        integration_id: integration.id,
        source_code_provider: repoProvider,
      },
      permission: "api:source_code",
    });
  }

  return options;
};
