import { MouseEvent, ReactNode } from "react";

import { ColumnVisibilityModel } from "../../../ui";
import { GraphqlFieldMap } from "../../graphql/buildGraphqlFields";

import { EntityTableColumn } from "./EntityTable";
import { EntityListView } from "./ViewToggle";

export interface EntityFetchTableProps {
  title: string;
  subtitle?: string;
  columns: EntityTableColumn[];
  entityName?: string;
  defaultColumnVisibilityModel?: ColumnVisibilityModel;
  onFilterChange?: (filterValues: Record<string, any>) => void;
  defaultFilter?: Record<string, any>;
  initialFilters?: Record<string, any>;
  buildApiFilters?: (filterValues: Record<string, any>) => Record<string, any>;
  filterStorageKey?: string;
  entityFieldMap?: GraphqlFieldMap;
  transformFn?: (data: any) => any;
  syncFiltersToUrl?: boolean;
  defaultSort?: { field: string; sort: "asc" | "desc" };
  /** Set to false for tables whose rows shouldn't offer a click affordance. */
  rowClickable?: boolean;
  /** Buttons shown at the right end of the filter row. */
  toolbarActions?: ReactNode;
  /** Content rendered between the filter panel and the grid (e.g. quick filter chips). */
  quickFilters?: ReactNode;
  /** Replaces the default navigation to the row's detail page. */
  onRowClick?: (row: any, event?: MouseEvent) => void;
  /**
   * Opens the clicked row's detail page (the route of `entityName`) in the
   * preview panel instead of navigating to it. On by default for entity
   * types with a detail page the user may open; `false` turns it off.
   * Ignored when `onRowClick` is set.
   */
  preview?: boolean | EntityPreviewConfig;
  /** Called with the rows of every fetched page. */
  onDataChange?: (data: any[]) => void;
  /**
   * Shows a Grid/Table toggle in the filter row. The choice is remembered
   * with the rest of the table state (sort, visible columns).
   */
  viewToggle?: boolean;
  /**
   * View shown until the user picks one. Defaults to "table". Grid cards are
   * built from `columns`, so the column picker chooses their fields too.
   */
  defaultView?: EntityListView;
}

export interface EntityPreviewConfig {
  /**
   * Id the detail view and its page URL take. Defaults to `row.id`; used
   * when a page is keyed by something else (e.g. roles by name).
   */
  getId?: (row: any) => string | undefined;
}

export interface EntityFetchTableRef {
  refresh: () => Promise<void>;
}
