import { UserAvatar } from "../../common/components/entities/UserAvatar";
import { EntityTableColumn } from "../../common/components/entity_table/EntityTable";
import {
  descriptionColumn,
  entityNameColumn,
  labelsColumn,
  updatedWithCreatorFilterColumn,
} from "../../common/components/entity_table/tableColumns";
import { EntityReference } from "../../common/components/fields/CommonField";
import { serverSearchReference } from "../../common/components/filter_panel/referenceLoaders";
import { RenderCellParams } from "../../ui";

export const serviceTableColumns: EntityTableColumn[] = [
  entityNameColumn({ entityName: "service" }),
  descriptionColumn(),
  {
    field: "project",
    headerName: "Project",
    flex: 1,
    fetchFields: ["project"],
    sortField: "project.name",
    filter: {
      field: "project_id",
      label: "Project",
      operators: ["eq", "in"],
      valueType: "reference",
      defaultOperator: "eq",
      makeReferenceLoader: serverSearchReference({
        entityPlural: "projects",
        labelField: "name",
      }),
    },
    valueGetter: (value: any) => value?.name || "",
    renderCell: (params: RenderCellParams) =>
      params.row.project ? (
        <EntityReference {...params.row.project} entityName="project" />
      ) : null,
  },
  {
    field: "sourceCode",
    headerName: "Repository",
    flex: 1,
    sortable: false,
    fetchFields: [
      "sourceCode.id",
      "sourceCode.identifier",
      "sourceCode.sourceCodeProvider",
      "sourceCode.entityName",
    ],
    valueGetter: (value: any) => value?.identifier || "",
    renderCell: (params: RenderCellParams) =>
      params.row.sourceCode ? (
        <EntityReference
          id={params.row.sourceCode.id}
          entityName="source_code"
          identifier={params.row.sourceCode.identifier}
          provider={params.row.sourceCode.sourceCodeProvider}
          disableLink
        />
      ) : null,
  },
  {
    field: "registries",
    headerName: "Registries",
    flex: 1,
    sortable: false,
    fetchFields: [
      "registries.id",
      "registries.registryIntegration.id",
      "registries.registryIntegration.name",
      "registries.registryIntegration.integrationProvider",
    ],
    valueGetter: (_value: any, row: any) =>
      registryIntegrations(row)
        .map((integration) => integration.name)
        .join(", "),
    renderCell: (params: RenderCellParams) => {
      const integrations = registryIntegrations(params.row);
      if (integrations.length === 0) return null;
      return (
        <div className="flex min-w-0 flex-wrap items-center gap-1">
          {integrations.map((integration) => (
            <EntityReference
              key={integration.id}
              id={integration.id}
              entityName="integration"
              name={integration.name}
              provider={integration.integrationProvider}
            />
          ))}
        </div>
      );
    },
  },
  {
    field: "owners",
    headerName: "Owners",
    flex: 0.7,
    sortable: false,
    fetchFields: ["owners.id", "owners.identifier"],
    valueGetter: (value: any) =>
      (value || []).map((owner: any) => owner.identifier).join(", "),
    renderCell: (params: RenderCellParams) => {
      const owners = params.row.owners || [];
      if (owners.length === 0) return null;
      return (
        <div className="flex flex-wrap items-center gap-1">
          {owners.map((owner: any) => (
            <UserAvatar
              key={owner.id}
              id={owner.id}
              identifier={owner.identifier}
            />
          ))}
        </div>
      );
    },
  },
  updatedWithCreatorFilterColumn(),
  labelsColumn("service"),
];

type RegistryIntegration = {
  id: string;
  name: string;
  integrationProvider: string;
};

const registryIntegrations = (row: any): RegistryIntegration[] => {
  const byId = new Map<string, RegistryIntegration>();
  for (const registry of row.registries || []) {
    if (registry.registryIntegration) {
      byId.set(registry.registryIntegration.id, registry.registryIntegration);
    }
  }
  return [...byId.values()];
};
