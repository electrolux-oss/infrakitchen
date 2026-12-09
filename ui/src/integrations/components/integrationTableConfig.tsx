import { OpenAiAssistButton } from "../../ai_assist/components/OpenAiAssistButton";
import { EntityTableColumn } from "../../common/components/entity_table/EntityTable";
import {
  createActionsColumn,
  descriptionColumn,
  entityNameColumn,
  labelsColumn,
  providerColumn,
  statusColumn,
  updatedWithCreatorFilterColumn,
} from "../../common/components/entity_table/tableColumns";
import { Label } from "../../common/components/labels";
import { ProviderIcon } from "../../icons/Icons";
import { RenderCellParams } from "../../ui";
import { integrationTypeOptions, pickableProviders } from "../constants";
import { integrationCreateOptions } from "../createOptions";
import { integrationTypeChipColor } from "../types";

/** Create shortcuts, plus "Open chat" for AI integrations. */
const integrationActionsColumn = (): EntityTableColumn => {
  const column = createActionsColumn(
    ["integrationType", "integrationProvider", "status"],
    integrationCreateOptions,
  );
  return {
    ...column,
    renderCell: (params: RenderCellParams) => (
      <div className="flex h-full items-center justify-end gap-2">
        <OpenAiAssistButton integration={params.row} />
        {column.renderCell?.(params)}
      </div>
    ),
    renderCardCell: (params: RenderCellParams) => (
      <>
        <OpenAiAssistButton integration={params.row} className="w-full" />
        {column.renderCardCell?.(params)}
      </>
    ),
  };
};

const providerOptions = pickableProviders.map((provider) => ({
  label: provider.name,
  value: provider.slug,
}));

export const integrationTableColumns: EntityTableColumn[] = [
  entityNameColumn({ entityName: "integration" }),
  {
    field: "integrationType",
    headerName: "Type",
    width: 170,
    filter: {
      field: "integration_type",
      label: "Type",
      operators: ["eq", "in"],
      valueType: "select",
      defaultOperator: "eq",
      selectOptions: integrationTypeOptions,
    },
    renderCell: (params: RenderCellParams) =>
      params.value ? (
        <Label
          tone={integrationTypeChipColor(params.value)}
          label={params.value}
        />
      ) : null,
  },
  {
    ...providerColumn("integrationProvider"),
    renderCardCell: (params: RenderCellParams) =>
      params.value ? (
        <span className="flex size-10 items-center justify-center rounded-surface border border-solid border-divider bg-canvas">
          <ProviderIcon provider={params.value} size={24} />
        </span>
      ) : null,
    filter: {
      field: "integration_provider",
      label: "Provider",
      operators: ["eq", "in"],
      valueType: "select",
      defaultOperator: "eq",
      selectOptions: providerOptions,
    },
  },
  descriptionColumn({ filterable: true }),
  statusColumn(),
  updatedWithCreatorFilterColumn(),
  labelsColumn("integration"),
  integrationActionsColumn(),
];
