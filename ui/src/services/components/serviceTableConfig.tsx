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
  updatedWithCreatorFilterColumn(),
  labelsColumn("service"),
];
