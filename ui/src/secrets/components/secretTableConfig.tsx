import { Entity } from "../../common/components/entities/Entity";
import { EntityTableColumn } from "../../common/components/entity_table/EntityTable";
import {
  STATUS_FILTER,
  createdUpdatedColumns,
  descriptionColumn,
  labelsColumn,
  providerColumn,
} from "../../common/components/entity_table/tableColumns";
import { serverSearchReference } from "../../common/components/filter_panel/referenceLoaders";
import { StatusLabel } from "../../common/components/labels";
import { ColumnVisibilityModel, RenderCellParams } from "../../ui";

export const secretColumns: EntityTableColumn[] = [
  {
    field: "name",
    headerName: "Name",
    fetchFields: ["id", "name", "entityName"],
    flex: 1,
    hideable: false,
    filter: {
      field: "name",
      operators: ["like", "not_like", "eq"],
      valueType: "text",
      defaultOperator: "like",
      defaultSelected: true,
    },
    renderCell: (params: RenderCellParams) => {
      return <Entity entity={params.row} />;
    },
  },
  descriptionColumn({ filterable: true }),
  {
    field: "secretType",
    headerName: "Type",
    flex: 1,
  },
  providerColumn("secretProvider"),
  {
    field: "state",
    fetchFields: ["state", "status"],
    headerName: "State",
    flex: 1,
    filter: STATUS_FILTER,
    valueGetter: (_value: any, row: any) => `${row.state}-${row.status}`,
    renderCell: (params: RenderCellParams) => (
      <StatusLabel
        status={String(params.row.status).toLowerCase()}
        state={String(params.row.state).toLowerCase()}
      />
    ),
  },
  ...createdUpdatedColumns({ withCreator: true }),
  {
    field: "integration",
    headerName: "Integration",
    flex: 1,
    sortField: "integration.name",
    filter: {
      field: "integration_id",
      operators: ["eq", "in"],
      valueType: "reference",
      defaultOperator: "eq",
      makeReferenceLoader: serverSearchReference({
        entityPlural: "integrations",
        labelField: "name",
      }),
    },
    valueGetter: (_value: any, row: any) => row.integration?.name || "",
    renderCell: (params: RenderCellParams) =>
      params.row.integration ? (
        <Entity entity={params.row.integration} />
      ) : null,
  },
  labelsColumn("secret"),
];

export const secretDefaultColumnVisibilityModel: ColumnVisibilityModel = {
  description: false,
  updatedAt: false,
  integration: false,
  labels: false,
};
