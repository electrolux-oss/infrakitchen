import { EntityTableColumn } from "../../common/components/entity_table/EntityTable";
import {
  createActionsColumn,
  descriptionColumn,
  entityNameColumn,
  labelsColumn,
  NUMERIC_COLUMN_ALIGN,
  updatedWithCreatorFilterColumn,
} from "../../common/components/entity_table/tableColumns";
import { EntityReference } from "../../common/components/fields/CommonField";
import { serverSearchReference } from "../../common/components/filter_panel/referenceLoaders";
import { Label } from "../../common/components/labels";
import { getScoreChipColor } from "../../golden_state/GoldenStateWidget";
import { RenderCellParams } from "../../ui";
import { projectCreateOptions } from "../createOptions";

export const projectTableColumns: EntityTableColumn[] = [
  entityNameColumn({ entityName: "project", withStatus: true }),
  descriptionColumn(),
  {
    field: "workspace",
    headerName: "Workspace",
    flex: 1,
    sortField: "workspace.name",
    filter: {
      field: "workspace_id",
      label: "Workspace",
      operators: ["eq", "in"],
      valueType: "reference",
      defaultOperator: "eq",
      makeReferenceLoader: serverSearchReference({
        entityPlural: "workspaces",
        labelField: "name",
      }),
    },
    valueGetter: (value: any) => value?.name || "",
    renderCell: (params: RenderCellParams) =>
      params.row.workspace ? (
        <EntityReference
          {...params.row.workspace}
          entityName="workspace"
          provider={params.row.workspace.workspaceProvider}
        />
      ) : null,
  },
  {
    field: "resourcesCount",
    headerName: "Resources",
    width: 110,
    sortable: false,
    ...NUMERIC_COLUMN_ALIGN,
  },
  {
    field: "servicesCount",
    headerName: "Services",
    width: 100,
    sortable: false,
    ...NUMERIC_COLUMN_ALIGN,
  },
  {
    field: "goldenState",
    headerName: "Golden State",
    width: 130,
    sortable: false,
    valueGetter: (value: any) => value?.score ?? "",
    renderCell: (params: RenderCellParams) => {
      const score = params.row.goldenState?.score;
      return typeof score === "number" ? (
        <Label tone={getScoreChipColor(score)} label={`${score}%`} />
      ) : null;
    },
  },
  updatedWithCreatorFilterColumn(),
  labelsColumn("project"),
  createActionsColumn([], projectCreateOptions),
];
