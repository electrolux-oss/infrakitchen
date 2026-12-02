import { HeroSquares2X2Icon, HeroTableCellsIcon } from "../../../icons";
import { Tab, Tabs } from "../../../ui";

export type EntityListView = "grid" | "table";

interface ViewToggleProps {
  value: EntityListView;
  onChange: (view: EntityListView) => void;
  ariaLabel: string;
}

/** Segmented Grid/Table switch at the right end of the filter row. Hidden on
 * phones, where table rows already render as cards. */
export const ViewToggle = ({ value, onChange, ariaLabel }: ViewToggleProps) => (
  <div className="shrink-0 max-sm:hidden">
    <Tabs
      appearance="segmented"
      value={value}
      onChange={(_, v) => onChange(v as EntityListView)}
      aria-label={ariaLabel}
    >
      <Tab
        value="grid"
        label={
          <span className="flex items-center gap-1">
            <HeroSquares2X2Icon fontSize="small" />
            Grid
          </span>
        }
      />
      <Tab
        value="table"
        label={
          <span className="flex items-center gap-1">
            <HeroTableCellsIcon fontSize="small" />
            Table
          </span>
        }
      />
    </Tabs>
  </div>
);
