import { useMemo } from "react";

import { useConfig } from "../../common";
import { Audit } from "../../common/components/activity/Audit";
import { DangerZoneCard } from "../../common/components/cards/DangerZoneCard";
import { EntitySidebarLayout } from "../../common/components/cards/EntitySidebar";
import {
  TabbedContent,
  TabDefinition,
} from "../../common/components/cards/TabbedContent";
import { CountLabel } from "../../common/components/labels";
import { useEntityProvider } from "../../common/context/EntityContext";
import { usePermissionProvider } from "../../common/context/PermissionContext";
import { EntityExecutors } from "../../executors/components/EntityExecutors";
import { IntegrationCosts } from "../../finops/components/IntegrationCosts";
import { isCostProvider } from "../../finops/constants";
import { EntityResources } from "../../resources/components/EntityResources";
import { Revision } from "../../revision/Revision";
import { EntityStorages } from "../../storages/components/EntityStorages";

import { IntegrationConfiguration } from "./IntegrationConfiguration";
import { IntegrationPermissions } from "./IntegrationPermissions";
import { IntegrationSidebar } from "./IntegrationSidebar";
import { IntegrationSourceCodeDependencies } from "./IntegrationSourceCodeDependencies";
import { IntegrationWorkspaceDependencies } from "./IntegrationWorkspaceDependencies";

export const IntegrationContent = () => {
  const { entity, userEntityPermissions } = useEntityProvider();
  const { globalConfig } = useConfig();
  const { checkActionPermission } = usePermissionProvider();
  const fixedFilters = useMemo(
    () => ({ integration_ids__any: [entity?.id] }),
    [entity?.id],
  );
  if (!entity) return null;

  const isGit = entity.integrationType === "git";
  const isCloud = entity.integrationType === "cloud";
  const isContainerRegistry = entity.integrationType === "container_registry";
  // Gated here, not by the tab's requiredPermission: TabbedContent lets
  // userEntityPermissions on the integration override it, but the cost
  // queries check the global api:cost permission.
  const hasCosts =
    isCloud &&
    !!globalConfig?.finops &&
    isCostProvider(entity.integrationProvider) &&
    checkActionPermission("api:cost", "read");
  // AI integrations are only used by AI assist, never by executors or storages
  const isAi = entity.integrationType === "ai";

  const tabs: TabDefinition[] = [
    {
      label: "Configuration",
      content: <IntegrationConfiguration integration={entity} />,
    },
    ...(isGit
      ? [
          {
            label: "Code Repositories",
            tabLabel: (
              <CountLabel
                label="Code Repositories"
                count={entity.sourceCodeCount ?? 0}
              />
            ),
            content: (
              <IntegrationSourceCodeDependencies integration_id={entity.id} />
            ),
          },
          {
            label: "Workspaces",
            tabLabel: (
              <CountLabel
                label="Workspaces"
                count={entity.workspaceCount ?? 0}
              />
            ),
            content: (
              <IntegrationWorkspaceDependencies integration_id={entity.id} />
            ),
          },
        ]
      : []),
    ...(isCloud
      ? [
          {
            label: "Resources",
            tabLabel: (
              <CountLabel label="Resources" count={entity.resourceCount ?? 0} />
            ),
            content: (
              <EntityResources
                fixedFilters={fixedFilters}
                filterStorageKey="filter_integration_resources"
              />
            ),
          },
        ]
      : []),
    ...(hasCosts
      ? [
          {
            label: "Costs",
            content: <IntegrationCosts integrationId={entity.id} />,
          },
        ]
      : []),
    ...(!isContainerRegistry && !isAi
      ? [
          {
            label: "Executors",
            tabLabel: (
              <CountLabel label="Executors" count={entity.executorCount ?? 0} />
            ),
            content: (
              <EntityExecutors
                fixedFilters={{ integration_ids__any: [entity.id] }}
                filterStorageKey="filter_integration_executors"
              />
            ),
          },
          {
            label: "Storages",
            tabLabel: (
              <CountLabel label="Storages" count={entity.storageCount ?? 0} />
            ),
            content: (
              <EntityStorages
                fixedFilters={{ integration_id: entity.id }}
                filterStorageKey="filter_integration_storages"
              />
            ),
          },
        ]
      : []),
    {
      label: "Audit",
      content: <Audit entityId={entity.id} showRevisionColumn />,
    },
    {
      label: "Policies",
      content: <IntegrationPermissions integration={entity} />,
    },
    {
      label: "Revisions",
      content: <Revision resourceId={entity.id} resourceRevision={0} />,
      requiredPermission: "api:integration",
      permissionAction: "write" as const,
    },
    {
      label: "Settings",
      content: <DangerZoneCard />,
      requiredPermission: "api:integration",
      permissionAction: "admin" as const,
    },
  ];

  return (
    <EntitySidebarLayout sidebar={<IntegrationSidebar integration={entity} />}>
      <TabbedContent
        tabs={tabs}
        userEntityPermissions={userEntityPermissions}
      />
    </EntitySidebarLayout>
  );
};
