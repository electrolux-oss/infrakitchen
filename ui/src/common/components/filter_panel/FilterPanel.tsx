import { memo } from "react";

import { HeroCheckIcon } from "../../../icons";
import { Button, Label, Tooltip } from "../../../ui";
import { cn } from "../../../utils/cn";
import { notify } from "../../hooks/useNotification";

import { FilterPanelProps } from "./FilterConfig";
import { useFilterContext } from "./FilterContext";
import { FilterRenderer } from "./FilterRenderer";

/**
 * Saved view controls (URL-synced pages only), shown next to "Clear all". A
 * saved view is the set of filters the page opens with when the URL has none.
 */
const SavedViewActions = () => {
  const {
    hasActiveFilters,
    hasUnsavedFilters,
    hasSavedFilters,
    isSavedView,
    saveFilters,
    applySavedFilters,
  } = useFilterContext();

  if (!saveFilters) return null;

  // Deleting the saved view is "Clear all", then "Save view".
  if (isSavedView) {
    return (
      <Label
        size="small"
        tone="primary"
        icon={<HeroCheckIcon />}
        label="Saved view"
      />
    );
  }

  return (
    <>
      {hasSavedFilters && (
        <Tooltip title="Go back to the filters this page opens with">
          <Button variant="text" color="inherit" onClick={applySavedFilters}>
            Restore saved view
          </Button>
        </Tooltip>
      )}
      {hasUnsavedFilters && (
        <Tooltip
          title={
            hasActiveFilters
              ? "Open this page with these filters by default"
              : "Open this page without filters by default"
          }
        >
          <Button
            variant="contained"
            onClick={() => {
              saveFilters();
              notify(
                hasActiveFilters ? "View saved" : "Saved view removed",
                "success",
              );
            }}
          >
            Save view
          </Button>
        </Tooltip>
      )}
    </>
  );
};

export const FilterPanel = memo((props: FilterPanelProps) => {
  const { className, actions } = props;
  const { filters, filterValues, setFilterValue } = useFilterContext();

  if (filters.length === 0) {
    return actions ? (
      <div className={cn("flex w-full justify-end gap-1 pb-1", className)}>
        {actions}
      </div>
    ) : null;
  }

  return (
    <div className={cn("flex w-full flex-col gap-2 pb-1", className)}>
      {filters.map((config, index) => (
        <FilterRenderer
          key={config.id}
          config={config}
          filterValues={filterValues}
          onChange={setFilterValue}
          viewActions={
            index === filters.length - 1 ? <SavedViewActions /> : null
          }
          trailing={index === filters.length - 1 ? actions : null}
        />
      ))}
    </div>
  );
});

FilterPanel.displayName = "FilterPanel";
