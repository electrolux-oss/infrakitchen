import { memo } from "react";

import { cn } from "../../../utils/cn";

import { FilterPanelProps } from "./FilterConfig";
import { useFilterContext } from "./FilterContext";
import { FilterRenderer } from "./FilterRenderer";
import { SavedViewToggle } from "./SavedViewToggle";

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
    clearSavedFilters,
  } = useFilterContext();

  if (!saveFilters) return null;

  return (
    <SavedViewToggle
      hasSaved={hasSavedFilters}
      isSaved={isSavedView}
      hasUnsaved={hasUnsavedFilters}
      saveTitle={
        hasActiveFilters
          ? "Save as default view"
          : "Save as default view (no filters)"
      }
      onSave={saveFilters}
      onUnsave={() => clearSavedFilters?.()}
      onRestore={() => applySavedFilters?.()}
    />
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
