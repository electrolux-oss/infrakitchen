import { Fragment, MouseEvent, ReactNode } from "react";

import { cn } from "../utils/cn";

import { getCellValue, renderCellContent } from "./cellContent";
import type {
  ColumnVisibilityModel,
  DataTableColumn,
  RowId,
} from "./DataTable.types";
import { LinearProgress, Skeleton } from "./Progress";

export interface DataCardListProps<R = any> {
  rows: readonly R[];
  columns: readonly DataTableColumn<R>[];
  getRowId?: (row: R) => RowId;
  columnVisibilityModel?: ColumnVisibilityModel;
  loading: boolean;
  skeletonCount: number;
  emptyLabel: ReactNode;
  onRowClick?: (row: R, event: MouseEvent<HTMLElement>) => void;
  onRowDoubleClick?: (row: R, event: MouseEvent<HTMLElement>) => void;
  /** Lays the cards out as separate tiles in a responsive grid. */
  grid?: boolean;
  /** Highlights the card whose details are shown elsewhere (e.g. a preview
   * panel). */
  isRowActive?: (row: R) => boolean;
}

type CardRole = NonNullable<DataTableColumn["card"]>;

// Every card has the same shape. Header: the title (first non-hideable
// column, i.e. Name), header-less columns (favorite star, action icons) next
// to it, the "description" column under it, and the "status"/"state" column
// below that. Content: every other column as a "Label: value" line. Footer:
// "footer" columns (create actions).
const resolveRoles = <R,>(columns: DataTableColumn<R>[]) => {
  const explicitTitle = columns.find((c) => c.card === "title");
  const title =
    explicitTitle ??
    columns.find((c) => c.hideable === false && !c.card) ??
    columns.find((c) => !c.card && c.headerName);

  return columns.map((column): [DataTableColumn<R>, CardRole] => {
    if (column === title) return [column, "title"];
    if (column.card) return [column, column.card];
    if (column.field === "description") return [column, "description"];
    if (column.field === "status" || column.field === "state")
      return [column, "status"];
    return [column, column.headerName ? "meta" : "badge"];
  });
};

const isEmptyValue = (value: unknown) =>
  value === null || value === undefined || value === "" || value === false;

const defaultGetRowId = (row: any): RowId => row?.id;

// 1 column on phones up to 6 on >=1920px monitors. `minmax(0, 1fr)` tracks
// clip a long unbreakable value inside its tile instead of widening the grid.
const GRID_CLASSES =
  "grid w-full gap-4 grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 min-[1920px]:grid-cols-6";
// `min-w-0` + `overflow-hidden`: a grid item otherwise refuses to shrink below
// its content, so one nowrap cell would widen its column past the page.
const TILE_CLASSES =
  "h-full min-w-0 overflow-hidden rounded-surface border border-divider bg-paper";
// A tile carries its own paper background, so the hover tint is mixed into
// paper rather than laid over the page canvas (as `bg-primary/8` would be).
const TILE_HOVER_CLASSES =
  "hover:bg-[color-mix(in_oklab,var(--color-primary)_8%,var(--color-paper))]";

/**
 * Table rows as cards: a stacked list (phones) or, with `grid`, separate
 * tiles in a grid.
 */
export function DataCardList<R = any>({
  rows,
  columns,
  getRowId = defaultGetRowId,
  columnVisibilityModel,
  loading,
  skeletonCount,
  emptyLabel,
  onRowClick,
  onRowDoubleClick,
  grid: isGrid = false,
  isRowActive,
}: DataCardListProps<R>) {
  const gridClassName = isGrid ? GRID_CLASSES : undefined;
  const visibleColumns = columns.filter(
    (column) =>
      column.card !== "hidden" &&
      columnVisibilityModel?.[column.field] !== false,
  );
  const roles = resolveRoles(visibleColumns);

  if (loading && rows.length === 0) {
    return (
      <div className={gridClassName}>
        {Array.from({
          length: isGrid ? skeletonCount : Math.min(skeletonCount, 5),
        }).map((_, index) => (
          <div
            className={cn(
              isGrid
                ? TILE_CLASSES
                : [index === 0 ? "border-t-0" : "border-t", "border-t-divider"],
              "px-4 py-3",
            )}
            // eslint-disable-next-line @eslint-react/no-array-index-key -- placeholder skeleton rows
            key={index}
          >
            <Skeleton variant="text" width="60%" height={24} />
            <Skeleton variant="text" width="40%" />
            <Skeleton variant="text" width="50%" />
          </div>
        ))}
      </div>
    );
  }

  if (rows.length === 0) {
    return (
      <div className="py-12 text-center">
        <p className="m-0 text-body2 text-fg-muted">{emptyLabel}</p>
      </div>
    );
  }

  return (
    <div className="relative">
      {loading && (
        <LinearProgress className="absolute top-0 right-0 left-0 h-0.5" />
      )}
      <div role="list" className={gridClassName}>
        {rows.map((row, index) => {
          const id = getRowId(row);
          let title: ReactNode = null;
          let icon: ReactNode = null;
          let description: ReactNode = null;
          let descriptionText: string | undefined;
          const badges: ReactNode[] = [];
          const statuses: ReactNode[] = [];
          const meta: { column: DataTableColumn<R>; value: ReactNode }[] = [];
          const footer: ReactNode[] = [];

          roles.forEach(([column, role]) => {
            const rendered = renderCellContent(column, row, id, true);
            const value = rendered === "" ? null : rendered;
            if (isEmptyValue(value)) return;
            if (role === "title") title = value;
            else if (role === "icon") icon = value;
            else if (role === "description") {
              description = value;
              const raw = getCellValue(column, row);
              if (typeof raw === "string") descriptionText = raw;
            } else if (role === "status")
              statuses.push(<Fragment key={column.field}>{value}</Fragment>);
            else if (role === "badge")
              badges.push(<Fragment key={column.field}>{value}</Fragment>);
            else if (role === "footer")
              footer.push(<Fragment key={column.field}>{value}</Fragment>);
            else meta.push({ column, value });
          });

          const active = isRowActive?.(row) ?? false;

          return (
            <div
              // eslint-disable-next-line @eslint-react/no-array-index-key -- fallback when the row has no id
              key={id ?? index}
              role="listitem"
              aria-current={active || undefined}
              onClick={
                onRowClick ? (event) => onRowClick(row, event) : undefined
              }
              // Middle click, so callers can open the row in a new tab.
              onAuxClick={
                onRowClick
                  ? (event) => event.button === 1 && onRowClick(row, event)
                  : undefined
              }
              onDoubleClick={
                onRowDoubleClick
                  ? (event) => onRowDoubleClick(row, event)
                  : undefined
              }
              className={cn(
                "group/row px-4 py-3 text-(length:--text-body2)",
                // Grid tiles stretch to the row height; flex-col lets the
                // footer sit at the bottom so footers line up across a row.
                isGrid
                  ? [TILE_CLASSES, "flex flex-col"]
                  : index > 0 && "border-t border-divider",
                onRowClick && [
                  "cursor-pointer",
                  isGrid ? TILE_HOVER_CLASSES : "hover:bg-primary/8",
                ],
                active &&
                  (isGrid
                    ? "border-primary shadow-[inset_0_0_0_1px_var(--color-primary)]"
                    : "bg-primary/8 shadow-[inset_3px_0_0_var(--color-primary)]"),
              )}
            >
              <div className="flex items-center gap-3">
                {icon && (
                  <div className="flex shrink-0 items-center">{icon}</div>
                )}
                <div
                  className={cn(
                    "min-w-0 flex-1 font-semibold wrap-anywhere",
                    // Grid tiles title like CardHeader (h6), as the old
                    // entity cards did.
                    isGrid && "text-(length:--text-h6) leading-[1.334]",
                  )}
                >
                  {title}
                </div>
                {badges.length > 0 && (
                  <div className="flex shrink-0 items-center gap-1">
                    {badges}
                  </div>
                )}
              </div>
              {description && (
                <div
                  className="mt-1.5 line-clamp-2 wrap-anywhere text-fg-muted"
                  title={descriptionText}
                >
                  {description}
                </div>
              )}
              {statuses.length > 0 && (
                <div className="mt-2 flex flex-wrap items-center gap-1">
                  {statuses}
                </div>
              )}
              {meta.length > 0 && (
                <dl
                  className={cn(
                    "m-0 grid grid-cols-[auto_minmax(0,_1fr)] items-center gap-x-3 gap-y-1.5",
                    // Grid tiles split the header (name, description, status) from
                    // the content (the other fields).
                    isGrid ? "mt-3 border-t border-divider pt-3" : "mt-2",
                  )}
                >
                  {meta.map(({ column, value }) => (
                    <Fragment key={column.field}>
                      <dt className="m-0 text-caption text-fg-muted">
                        {column.headerName}
                      </dt>
                      <dd className="m-0 min-w-0 wrap-anywhere">{value}</dd>
                    </Fragment>
                  ))}
                </dl>
              )}
              {footer.length > 0 && (
                <div
                  // Empty when the user can't create anything; menu clicks
                  // (portaled, but bubbling through React) mustn't open the row.
                  className="mt-auto flex flex-wrap items-center gap-2 pt-3 empty:hidden"
                  onClick={(event) => event.stopPropagation()}
                >
                  {footer}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
