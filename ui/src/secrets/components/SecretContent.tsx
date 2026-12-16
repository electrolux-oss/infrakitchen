import { useMemo } from "react";

import { Audit } from "../../common/components/activity/Audit";
import { DangerZoneCard } from "../../common/components/cards/DangerZoneCard";
import { EntitySidebarLayout } from "../../common/components/cards/EntitySidebar";
import {
  TabbedContent,
  TabDefinition,
} from "../../common/components/cards/TabbedContent";
import { CountLabel } from "../../common/components/labels";
import { useEntityProvider } from "../../common/context/EntityContext";
import { EntityExecutors } from "../../executors/components/EntityExecutors";
import { EntityPoliciesTab } from "../../permissions/components/policies/EntityPoliciesTab";
import { EntityResources } from "../../resources/components/EntityResources";
import { Revision } from "../../revision/Revision";

import { SecretConfiguration } from "./SecretConfiguration";
import { SecretSidebar } from "./SecretSidebar";

export const SecretContent = () => {
  const { entity, userEntityPermissions } = useEntityProvider();

  const fixedFilters = useMemo(
    () => ({ secret_ids__any: [entity?.id] }),
    [entity?.id],
  );

  if (!entity) return null;

  const tabs: TabDefinition[] = [
    {
      label: "Configuration",
      content: <SecretConfiguration secret={entity} />,
    },
    {
      label: "Resources",
      tabLabel: (
        <CountLabel label="Resources" count={entity.resourcesCount ?? 0} />
      ),
      content: (
        <EntityResources
          fixedFilters={fixedFilters}
          filterStorageKey="filter_secret_resources"
        />
      ),
    },
    {
      label: "Executors",
      tabLabel: (
        <CountLabel label="Executors" count={entity.executorsCount ?? 0} />
      ),
      content: (
        <EntityExecutors
          fixedFilters={{ secret_ids__any: [entity.id] }}
          filterStorageKey="filter_secret_executors"
        />
      ),
    },
    {
      label: "Audit",
      content: <Audit entityId={entity.id} />,
    },
    {
      label: "Policies",
      content: (
        <EntityPoliciesTab
          entityId={entity.id}
          entityName={entity.entityName}
        />
      ),
    },
    {
      label: "Revisions",
      content: <Revision resourceId={entity.id} resourceRevision={0} />,
      requiredPermission: "api:secret",
      permissionAction: "write" as const,
    },
    {
      label: "Settings",
      content: <DangerZoneCard />,
      requiredPermission: "api:secret",
      permissionAction: "admin" as const,
    },
  ];

  return (
    <EntitySidebarLayout sidebar={<SecretSidebar secret={entity} />}>
      <TabbedContent
        tabs={tabs}
        userEntityPermissions={userEntityPermissions}
      />
    </EntitySidebarLayout>
  );
};
