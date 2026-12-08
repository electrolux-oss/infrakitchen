import { useMemo } from "react";

import { Audit } from "../../common/components/activity/Audit";
import { BaseCard } from "../../common/components/cards/BaseCard";
import { DangerZoneCard } from "../../common/components/cards/DangerZoneCard";
import { EntitySidebarLayout } from "../../common/components/cards/EntitySidebar";
import {
  TabbedContent,
  TabDefinition,
} from "../../common/components/cards/TabbedContent";
import { HclItemList } from "../../common/components/hcl/HclItemList";
import { CountLabel } from "../../common/components/labels";
import { useEntityProvider } from "../../common/context/EntityContext";
import { EntityResources } from "../../resources/components/EntityResources";
import { Revision } from "../../revision/Revision";
import { EntityTaskQueueStatus } from "../../workers/components";
import { GqlSourceCodeVersion } from "../graphql";

import { CodeSnapshotTab } from "./CodeSnapshotTab";
import { InputTab } from "./InputTab";
import { ConfigurationTabContent } from "./SourceCodeRefRow";
import { SourceCodeVersionSidebar } from "./SourceCodeVersionSidebar";

export const SourceCodeVersionContent = () => {
  const { entity } = useEntityProvider();
  const source_code_version = entity as GqlSourceCodeVersion;
  const fixedFilters = useMemo(
    () => ({ source_code_version_id: source_code_version?.id }),
    [source_code_version?.id],
  );
  if (!source_code_version) return null;

  const tabs: TabDefinition[] = [
    {
      // Inputs and outputs share one tab: the cards stack in a column and sit
      // side by side in equal columns once the tab is wide enough.
      label: "Variables",
      content: (
        <div className="grid [grid-auto-columns:minmax(0,_1fr)] [grid-auto-flow:row] grid-cols-[minmax(0,_1fr)] items-start gap-4 @min-[52rem]:[grid-auto-flow:column]">
          <BaseCard
            name={
              <CountLabel
                label="Input Variables"
                count={source_code_version.variables?.length ?? 0}
              />
            }
          >
            <div className="col-span-full">
              <InputTab source_code_version={source_code_version} />
            </div>
          </BaseCard>
          <BaseCard
            name={
              <CountLabel
                label="Output Values"
                count={source_code_version.outputs?.length ?? 0}
              />
            }
          >
            <div className="col-span-full">
              <HclItemList
                items={source_code_version.outputs ?? []}
                type="outputs"
                emptyMessage="No output values."
              />
            </div>
          </BaseCard>
        </div>
      ),
    },
    {
      label: "Configuration",
      content: <ConfigurationTabContent entity={source_code_version} />,
    },
    {
      label: "Code",
      content: (
        <CodeSnapshotTab
          codeSnapshot={source_code_version.codeSnapshot}
          defaultRef={
            source_code_version.sourceCodeVersion ||
            source_code_version.sourceCodeBranch ||
            "N/A"
          }
        />
      ),
    },
    {
      label: "Resources",
      tabLabel: (
        <CountLabel
          label="Resources"
          count={source_code_version.resourcesCount ?? 0}
        />
      ),
      content: (
        <EntityResources
          fixedFilters={fixedFilters}
          filterStorageKey="filter_sourcecodeversion_resources"
        />
      ),
    },
    {
      label: "Audit",
      content: <Audit entityId={source_code_version.id} />,
    },
    {
      label: "Revisions",
      content: (
        <Revision resourceId={source_code_version.id} resourceRevision={0} />
      ),
      requiredPermission: "api:source_code_version",
      permissionAction: "write" as const,
    },
    {
      label: "Settings",
      content: <DangerZoneCard />,
      requiredPermission: "api:source_code_version",
      permissionAction: "write" as const,
    },
  ];

  return (
    <EntitySidebarLayout
      sidebar={
        <SourceCodeVersionSidebar source_code_version={source_code_version} />
      }
    >
      <EntityTaskQueueStatus />
      <TabbedContent tabs={tabs} />
    </EntitySidebarLayout>
  );
};
