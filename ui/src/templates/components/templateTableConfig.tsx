import { EntityTableColumn } from "../../common/components/entity_table/EntityTable";
import {
  createActionsColumn,
  descriptionColumn,
  entityNameColumn,
  labelsColumn,
  statusColumn,
  updatedWithCreatorFilterColumn,
} from "../../common/components/entity_table/tableColumns";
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
  statusColumn(),
  updatedWithCreatorFilterColumn(),
  labelsColumn("template"),
  createActionsColumn(["status"], templateCreateOptions),
];
