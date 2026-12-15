import { MouseEvent, ReactNode, useCallback, useMemo, useState } from "react";

import { useNavigate } from "react-router";

import {
  HeroArrowDownIcon,
  HeroArrowPathIcon,
  HeroArrowUpIcon,
  HeroArrowsRightLeftIcon,
  HeroViewColumnsIcon,
} from "../../../icons";
import {
  ColumnVisibilityMenu,
  ColumnVisibilityModel,
  DataCardList,
  DataTable,
  DataTableColumn,
  IconButton,
  MenuItem,
  PaginationModel,
  Pagination,
  Select,
  SortModel,
  Tooltip,
  useMediaQuery,
} from "../../../ui";
import { useControllable } from "../../../ui/useControllable";
import { isPlainClick } from "../../../utils/clicks";
import { cn } from "../../../utils/cn";
import { useConfig } from "../../context/ConfigContext";
import { entityPath } from "../entities/entityPath";
import { ColumnFilterSpec } from "../filter_panel/FilterConfig";

import { EntityListView } from "./ViewToggle";

const EMPTY_LABEL = "No Results Found";
export const PAGE_SIZE_OPTIONS = [10, 25, 50, 100];

export type EntityTableColumn = DataTableColumn<any> & {
  fetchFields?: string[];
  sortField?: string;
  filter?: ColumnFilterSpec | ColumnFilterSpec[];
};

export interface ResourceTableProps {
  entityName: string;
  subtitle?: string;
  columns: EntityTableColumn[];
  entities: any[];
  loading: boolean;
  totalRows: number;
  paginationModel?: PaginationModel;
  sortModel?: SortModel;
  columnVisibilityModel?: ColumnVisibilityModel;
  handleSortModelChange?: (model: SortModel) => void;
  handlePaginationModelChange?: (model: PaginationModel) => void;
  handleColumnVisibilityModelChange?: (model: ColumnVisibilityModel) => void;
  /** Columns sized to their content instead of an even split. */
  fitColumns?: boolean;
  handleFitColumnsChange?: (fitColumns: boolean) => void;
  onRefresh?: () => void;
  /** Set false to remove the row hover affordance (e.g. no detail page). */
  rowClickable?: boolean;
  /** Content rendered between the filter panel and the grid (e.g. quick filter chips). */
  quickFilters?: ReactNode;
  /**
   * Replaces the default navigation to the row's detail page. With
   * `getRowHref`, it only gets plain clicks: modified and middle clicks open
   * that href in a new tab. Without it, it gets those clicks too (rows and
   * cards report middle clicks) and should check `isPlainClick` itself.
   */
  onRowClick?: (row: any, event?: MouseEvent) => void;
  /**
   * Detail page of a row, opened in a new tab by modified and middle clicks
   * while `onRowClick` handles plain ones (e.g. opening the preview panel).
   * Without it, rows link to `entityName`s/`id`.
   */
  getRowHref?: (row: any) => string | undefined;
  /** "grid" renders rows as cards in a responsive grid (phones keep the list). */
  view?: EntityListView;
  /** Highlights the row/card shown in the preview panel. */
  isRowActive?: (row: any) => boolean;
}

export const EntityTable = ({
  entities,
  columns,
  loading,
  totalRows,
  paginationModel,
  sortModel,
  columnVisibilityModel,
  handleSortModelChange,
  handlePaginationModelChange,
  handleColumnVisibilityModelChange,
  fitColumns: fitColumnsProp,
  handleFitColumnsChange,
  onRefresh,
  rowClickable = true,
  quickFilters,
  onRowClick,
  getRowHref,
  view = "table",
  isRowActive,
}: ResourceTableProps) => {
  const [fitColumns, setFitColumns] = useControllable(
    fitColumnsProp,
    false,
    handleFitColumnsChange,
  );
  const [columnMenuAnchor, setColumnMenuAnchor] = useState<HTMLElement | null>(
    null,
  );
  const { linkPrefix } = useConfig();
  const navigate = useNavigate();

  // Rows with an `entityName` + `id` navigate to their detail page, mirroring
  // `EntityLink` URLs (see `entityPath`).
  const navigateToRow = useCallback(
    (row: { entityName?: string; id?: string }, event?: MouseEvent) => {
      // Links inside cells (e.g. Entity links to related entities) and
      // buttons (e.g. favorite) handle their own clicks; don't also navigate
      // the row to its detail page.
      if ((event?.target as Element | undefined)?.closest("a, button")) return;

      const href = getRowHref
        ? getRowHref(row)
        : !onRowClick && row.entityName && row.id
          ? entityPath(linkPrefix, row.entityName, row.id)
          : undefined;

      // Modified and middle clicks open the detail page in a new tab.
      if (href && event && !isPlainClick(event)) {
        window.open(href, "_blank");
        return;
      }
      if (onRowClick) onRowClick(row, event);
      else if (href) void navigate(href);
    },
    [getRowHref, linkPrefix, navigate, onRowClick],
  );

  // When a plain click opens the preview panel (`getRowHref` is set), a
  // double click opens the detail page instead.
  const openRowFullPage = useCallback(
    (row: any, event: MouseEvent) => {
      if ((event.target as Element).closest("a, button")) return;
      if (!isPlainClick(event)) return;
      const href = getRowHref?.(row);
      if (href) void navigate(href);
    },
    [getRowHref, navigate],
  );
  const onRowDoubleClick =
    rowClickable && getRowHref ? openRowFullPage : undefined;

  // Below `sm` the table is swapped for a stacked card list: a multi-column
  // table can't fit a phone, and neither can a grid (the view toggle is
  // hidden there too).
  const isMobile = useMediaQuery("(max-width: 599.95px)");
  const isGrid = view === "grid" && !isMobile;
  const showCards = isMobile || isGrid;

  // Headers are gone in card mode, so sorting moves to a select.
  const sortableColumns = useMemo(
    () =>
      columns.filter(
        (column) =>
          column.sortable !== false &&
          column.headerName &&
          column.card !== "hidden",
      ),
    [columns],
  );
  const currentSort = sortModel?.[0];
  const handleCardSortFieldChange = (field: string) => {
    handleSortModelChange?.(
      field ? [{ field, sort: currentSort?.sort ?? "asc" }] : [],
    );
  };
  const toggleCardSortDirection = () => {
    if (!currentSort) return;
    handleSortModelChange?.([
      {
        field: currentSort.field,
        sort: currentSort.sort === "asc" ? "desc" : "asc",
      },
    ]);
  };

  const pageSize = paginationModel?.pageSize ?? 10;
  const page = paginationModel?.page ?? 0;
  const pageCount = Math.max(1, Math.ceil(totalRows / pageSize));
  const firstRow = totalRows === 0 ? 0 : page * pageSize + 1;
  const lastRow = Math.min(totalRows, (page + 1) * pageSize);

  const effectiveColumnVisibilityModel = useMemo(() => {
    if (!columnVisibilityModel) {
      return columnVisibilityModel;
    }

    const model: ColumnVisibilityModel = { ...columnVisibilityModel };

    columns.forEach((column) => {
      // `hideable: false` columns must stay visible even if a persisted
      // visibility model (e.g. stale localStorage) tries to hide them —
      // otherwise the column can never be shown again (its panel checkbox
      // is disabled) and the grid degrades to "No columns".
      if (column.hideable === false && column.field) {
        model[column.field] = true;
      }
    });

    return model;
  }, [columnVisibilityModel, columns]);

  return (
    <div className="w-full max-w-full">
      {quickFilters && (
        <div className="mt-2 mb-1 flex w-full justify-center">
          {quickFilters}
        </div>
      )}
      <div
        className={cn(
          quickFilters ? "mt-1" : "mt-2",
          "mb-1",
          "flex items-center justify-end gap-0.5",
        )}
      >
        {showCards && sortableColumns.length > 0 && (
          <div className="mr-auto flex min-w-0 items-center gap-0.5">
            <Select
              className="text-(length:--text-body2) text-fg-muted"
              size="small"
              variant="standard"
              displayEmpty
              value={currentSort?.field ?? ""}
              onChange={(event) =>
                handleCardSortFieldChange(event.target.value)
              }
              inputProps={{ "aria-label": "Sort by" }}
              renderValue={(field) => {
                const column = sortableColumns.find((c) => c.field === field);
                return `Sort: ${column?.headerName ?? "Default"}`;
              }}
            >
              <MenuItem value="">Default</MenuItem>
              {sortableColumns.map((column) => (
                <MenuItem key={column.field} value={column.field}>
                  {column.headerName}
                </MenuItem>
              ))}
            </Select>
            {currentSort && (
              <Tooltip
                title={currentSort.sort === "asc" ? "Ascending" : "Descending"}
              >
                <IconButton
                  className="p-1"
                  size="small"
                  aria-label="Toggle sort direction"
                  onClick={toggleCardSortDirection}
                >
                  {currentSort.sort === "asc" ? (
                    <HeroArrowUpIcon fontSize="small" />
                  ) : (
                    <HeroArrowDownIcon fontSize="small" />
                  )}
                </IconButton>
              </Tooltip>
            )}
          </div>
        )}
        <Tooltip title="Refresh">
          <IconButton
            className="p-1"
            size="small"
            aria-label="Refresh"
            onClick={onRefresh}
            disabled={!onRefresh}
          >
            <HeroArrowPathIcon fontSize="small" />
          </IconButton>
        </Tooltip>
        {!showCards && (
          <Tooltip
            title={
              fitColumns ? "Reset column widths" : "Fit columns to content"
            }
          >
            <IconButton
              className={cn("p-1", fitColumns && "bg-selected text-primary")}
              size="small"
              aria-label="Fit columns to content"
              aria-pressed={fitColumns}
              onClick={() => setFitColumns(!fitColumns)}
            >
              <HeroArrowsRightLeftIcon fontSize="small" />
            </IconButton>
          </Tooltip>
        )}
        {!isMobile && (
          <Tooltip title="Show or hide columns">
            <span>
              <IconButton
                className="p-1"
                size="small"
                aria-label="Toggle column visibility"
                aria-haspopup="true"
                aria-expanded={Boolean(columnMenuAnchor)}
                onClick={(event) => setColumnMenuAnchor(event.currentTarget)}
              >
                <HeroViewColumnsIcon fontSize="small" />
              </IconButton>
            </span>
          </Tooltip>
        )}
        <ColumnVisibilityMenu
          open={Boolean(columnMenuAnchor)}
          anchorEl={columnMenuAnchor}
          onClose={() => setColumnMenuAnchor(null)}
          columns={columns}
          model={effectiveColumnVisibilityModel ?? {}}
          onChange={(model) => handleColumnVisibilityModelChange?.(model)}
        />
      </div>
      <div
        className={
          isGrid
            ? undefined
            : "overflow-hidden rounded-surface border border-divider bg-paper"
        }
      >
        {showCards ? (
          <>
            <DataCardList
              rows={entities}
              columns={columns}
              columnVisibilityModel={effectiveColumnVisibilityModel}
              loading={loading}
              skeletonCount={pageSize}
              emptyLabel={EMPTY_LABEL}
              onRowClick={rowClickable ? navigateToRow : undefined}
              onRowDoubleClick={onRowDoubleClick}
              grid={isGrid}
              isRowActive={isRowActive}
            />
            {totalRows > 0 && (
              <div
                className={cn(
                  "flex flex-col items-center gap-1 py-2",
                  isGrid ? "mt-2" : "border-t border-t-divider",
                )}
              >
                {pageCount > 1 && (
                  <Pagination
                    size="small"
                    siblingCount={0}
                    count={pageCount}
                    page={page + 1}
                    onChange={(_event, nextPage) =>
                      handlePaginationModelChange?.({
                        page: nextPage - 1,
                        pageSize,
                      })
                    }
                  />
                )}
                <div className="flex items-center gap-3">
                  {isGrid && (
                    <Select
                      className="text-(length:--text-body2) text-fg-muted"
                      size="small"
                      variant="standard"
                      value={pageSize}
                      onChange={(event) =>
                        handlePaginationModelChange?.({
                          page: 0,
                          pageSize: Number(event.target.value),
                        })
                      }
                      inputProps={{ "aria-label": "Rows per page" }}
                      renderValue={(size) => `${size} per page`}
                    >
                      {PAGE_SIZE_OPTIONS.map((size) => (
                        <MenuItem key={size} value={size}>
                          {size}
                        </MenuItem>
                      ))}
                    </Select>
                  )}
                  <span className="text-caption text-fg-muted">
                    {firstRow}–{lastRow} of {totalRows}
                  </span>
                </div>
              </div>
            )}
          </>
        ) : (
          <DataTable
            className="md:min-h-[380px]"
            fitColumns={fitColumns}
            rows={entities}
            columns={columns}
            loading={loading}
            emptyLabel={EMPTY_LABEL}
            rowCount={totalRows}
            paginationMode="server"
            sortingMode="server"
            sortModel={sortModel}
            onSortModelChange={handleSortModelChange}
            paginationModel={paginationModel}
            onPaginationModelChange={handlePaginationModelChange}
            pageSizeOptions={PAGE_SIZE_OPTIONS}
            columnVisibilityModel={effectiveColumnVisibilityModel}
            onRowClick={rowClickable ? navigateToRow : undefined}
            onRowDoubleClick={onRowDoubleClick}
            isRowActive={isRowActive}
          />
        )}
      </div>
    </div>
  );
};
