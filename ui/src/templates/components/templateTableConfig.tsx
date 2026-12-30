import { EntityTableColumn } from "../../common/components/entity_table/EntityTable";
import {
  createActionsColumn,
  descriptionColumn,
  entityNameColumn,
  labelsColumn,
  statusColumn,
  updatedWithCreatorFilterColumn,
} from "../../common/components/entity_table/tableColumns";
import { StatusLabel } from "../../common/components/labels";
import { RenderCellParams } from "../../ui";
import { Label } from "../../ui/Label";
import { templateCreateOptions } from "../createOptions";

export const templateTableColumns: EntityTableColumn[] = [
  entityNameColumn({
    entityName: "template",
    fetchFields: ["abstract"],
    adornment: (row) =>
      row.abstract ? <Label tone="info" label="ABSTRACT" /> : null,
  }),
  descriptionColumn(),
  {
    ...statusColumn(),
    width: 165,
    fetchFields: ["status", "policyRestricted"],
    renderCell: (params: RenderCellParams) => (
      <div className="flex flex-col items-start gap-1">
        {params.value ? <StatusLabel status={params.value} /> : null}
        {params.row.policyRestricted && (
          <Label tone="warning" label="POLICY RESTRICTED" />
        )}
      </div>
    ),
  },
  updatedWithCreatorFilterColumn(),
  labelsColumn("template"),
  createActionsColumn(["status", "canCreateResource"], templateCreateOptions),
];
