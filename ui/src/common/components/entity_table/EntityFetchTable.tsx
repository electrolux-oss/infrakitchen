import {
  useEffect,
  useImperativeHandle,
  useState,
  useMemo,
  useRef,
  Ref,
} from "react";

import { useNavigate } from "react-router";

import { useLocalStorage } from "../..";
import { IkEntity } from "../../../types";
import { ColumnVisibilityModel, PaginationModel, SortModel } from "../../../ui";
import { isInOverlay } from "../../../ui/overlayStack";
import { useConfig } from "../../context/ConfigContext";
import { usePersistedPagination } from "../../hooks/usePersistedPagination";
import { entityPath, toEntityType } from "../entities/entityPath";
import { useOnEntityDeleted } from "../entity_preview/entityDeletedEvents";
import { useEntityPreviewPage } from "../entity_preview/EntityPreviewSlot";
import {
  useEntityPeek,
  useOpenEntityPeek,
} from "../entity_preview/useEntityPeek";
import { buildAdvancedApiFilters } from "../filter_panel/buildAdvancedApiFilters";
import { FilterProvider } from "../filter_panel/FilterContext";

import {
  EntityFetchTableProps,
  EntityFetchTableRef,
} from "./EntityFetchTable.types";
import { EntityFetchTableContent } from "./EntityFetchTableContent";
import { PAGE_SIZE_OPTIONS } from "./EntityTable";
import { EntityListView } from "./ViewToggle";

export type {
  EntityFetchTableProps,
  EntityFetchTableRef,
  EntityPreviewConfig,
} from "./EntityFetchTable.types";

const defaultGetPreviewId = (row: any): string | undefined => row?.id;

interface DataGridState {
  sortModel: SortModel;
  paginationModel: PaginationModel;
  columnVisibilityModel?: ColumnVisibilityModel;
  fitColumns?: boolean;
  view?: EntityListView;
}

export const EntityFetchTable = ({
  ref,
  ...props
}: EntityFetchTableProps & { ref?: Ref<EntityFetchTableRef> }) => {
  const {
    title,
    subtitle,
    columns,
    entityName,
    defaultColumnVisibilityModel,
    onFilterChange,
    defaultFilter,
    initialFilters,
    buildApiFilters,
    filterStorageKey,
    entityFieldMap,
    transformFn,
    syncFiltersToUrl,
    defaultSort: defaultSortProp,
    rowClickable,
    quickFilters,
    toolbarActions,
    onRowClick,
    preview = true,
    onDataChange,
    viewToggle = false,
    defaultView = "table",
  } = props;

  // The forwarded ref is re-exposed so deletions elsewhere (e.g. in the
  // preview panel) can refresh the list too.
  const contentRef = useRef<EntityFetchTableRef>(null);
  useImperativeHandle(
    ref,
    () => ({
      refresh: () => contentRef.current?.refresh() ?? Promise.resolve(),
    }),
    [],
  );
  const entityType = entityName ? toEntityType(entityName) : undefined;
  useOnEntityDeleted(entityType, () => void contentRef.current?.refresh());

  // Preview panel: a row click shows the entity's detail view beside the
  // list, the same panel entity links open (one `?peek` for both). Only for
  // types whose detail page the user may open.
  const { linkPrefix } = useConfig();
  const navigate = useNavigate();
  const openPeek = useOpenEntityPeek();
  const getPreviewPage = useEntityPreviewPage();
  const { peek } = useEntityPeek();
  const previewEnabled =
    preview !== false &&
    !!entityType &&
    !onRowClick &&
    !!openPeek &&
    getPreviewPage(entityType) !== null;
  const getPreviewId =
    (typeof preview === "object" ? preview.getId : undefined) ??
    defaultGetPreviewId;
  // The row of the entity in the panel is highlighted, whether a row or a
  // link opened it.
  const activeId = previewEnabled && peek?.type === entityType ? peek.id : null;

  // The table opens modified clicks' href in a new tab; plain ones select.
  const getPreviewRowHref = (row: any) => {
    const id = getPreviewId(row);
    return id && entityType
      ? entityPath(linkPrefix, entityType, id)
      : undefined;
  };
  const handlePreviewRowClick = (
    row: any,
    event?: { target: EventTarget | null },
  ) => {
    const id = getPreviewId(row);
    if (!id || !entityType) return;
    // In a dialog or popover the panel would open beneath it, out of sight.
    if (isInOverlay(event?.target)) {
      void navigate(entityPath(linkPrefix, entityType, id));
    } else {
      openPeek?.(entityType, id);
    }
  };

  // Callers usually pass `defaultSort` inline; key it by value so a parent
  // re-render doesn't hand the fetch a "new" sort and trigger a refetch.
  const defaultSortField = defaultSortProp?.field;
  const defaultSortOrder = defaultSortProp?.sort;
  const defaultSort = useMemo(
    () =>
      defaultSortField && defaultSortOrder
        ? { field: defaultSortField, sort: defaultSortOrder }
        : undefined,
    [defaultSortField, defaultSortOrder],
  );

  const { get, setKey } = useLocalStorage<Record<string, unknown>>();

  const [loading, setLoading] = useState(false);
  const [data, setData] = useState<IkEntity[]>([]);
  const [totalRows, setTotalRows] = useState(0);

  const resolvedFilterStorageKey =
    filterStorageKey ?? `filter_${title.toLowerCase().replace(/\s+/g, "_")}`;

  const buildApiFiltersRef = useRef(buildApiFilters);
  buildApiFiltersRef.current = buildApiFilters ?? buildAdvancedApiFilters;
  const defaultFilterRef = useRef(defaultFilter);
  defaultFilterRef.current = defaultFilter;
  const columnsRef = useRef(columns);
  columnsRef.current = columns;

  const storageKey = `entityTable_${title.toLowerCase().replace(/\s+/g, "_")}`;
  const savedState = get(storageKey) as DataGridState | undefined;

  const defaultSortModel = useMemo<SortModel>(() => {
    const effectiveDefault = defaultSort ?? {
      field: "updated_at",
      sort: "desc" as const,
    };
    const normalizedDefaultField = effectiveDefault.field.replaceAll("_", "");
    const column = columns.find(({ field, sortField, sortable }) =>
      sortable !== false || sortField !== undefined
        ? field === effectiveDefault.field ||
          sortField === effectiveDefault.field ||
          field.replaceAll("_", "").toLowerCase() ===
            normalizedDefaultField.toLowerCase()
        : false,
    );

    return column ? [{ field: column.field, sort: effectiveDefault.sort }] : [];
  }, [columns, defaultSort]);

  const [sortModel, setSortModel] = useState<SortModel>(() => {
    const sortableFields = new Set(
      columns
        .filter((column) => column.sortable !== false)
        .map((column) => column.field),
    );
    const savedSortModel = (savedState?.sortModel || []).filter(({ field }) =>
      sortableFields.has(field),
    );
    return savedSortModel.length > 0 ? savedSortModel : defaultSortModel;
  });

  const [paginationModel, setPaginationModel] = usePersistedPagination(
    `${storageKey}_pageSize`,
    10,
    PAGE_SIZE_OPTIONS,
  );

  const [columnVisibilityModel, setColumnVisibilityModel] =
    useState<ColumnVisibilityModel>(() => ({
      ...(defaultColumnVisibilityModel ?? {}),
      ...(savedState?.columnVisibilityModel ?? {}),
    }));

  const [fitColumns, setFitColumns] = useState(savedState?.fitColumns ?? false);

  const [view, setView] = useState<EntityListView>(() => {
    const saved = savedState?.view;
    return viewToggle && (saved === "grid" || saved === "table")
      ? saved
      : defaultView;
  });

  const handleSortModelChange = (newSortModel: SortModel) => {
    setPaginationModel((prev) => ({ ...prev, page: 0 }));
    setSortModel(newSortModel.length > 0 ? newSortModel : defaultSortModel);
  };

  const handlePaginationModelChange = (newPaginationModel: PaginationModel) => {
    setPaginationModel(newPaginationModel);
  };

  const handleColumnVisibilityModelChange = (
    newColumnVisibilityModel: ColumnVisibilityModel,
  ) => {
    setColumnVisibilityModel(newColumnVisibilityModel);
  };

  const requestedFields = useMemo(() => {
    const cols = columnsRef.current;
    const requested = new Set<string>(["id"]);

    cols.forEach((column) => {
      const isHidden = columnVisibilityModel[column.field] === false;
      const isNonFilterable = column.filterable === false;

      // If the column has explicit fetchFields, always include them — they are
      // required by the transform regardless of whether the column is visible.
      if (column.fetchFields !== undefined) {
        column.fetchFields.forEach((field) => {
          if (field) requested.add(field);
        });
        if (isHidden || isNonFilterable) return;
      } else {
        if (isHidden || isNonFilterable) return;
        requested.add(column.field);
      }
    });

    return Array.from(requested);
  }, [columnVisibilityModel]);

  useEffect(() => {
    setKey(storageKey, {
      sortModel,
      columnVisibilityModel,
      fitColumns,
      ...(viewToggle ? { view } : {}),
    });
  }, [
    sortModel,
    columnVisibilityModel,
    fitColumns,
    view,
    viewToggle,
    storageKey,
    setKey,
  ]);

  return (
    <FilterProvider
      columns={columns}
      storageKey={resolvedFilterStorageKey}
      onFilterChange={onFilterChange}
      syncToUrl={syncFiltersToUrl}
    >
      <EntityFetchTableContent
        ref={contentRef}
        title={title}
        subtitle={subtitle}
        columns={columns}
        entityName={entityName}
        defaultFilter={defaultFilter}
        initialFilters={initialFilters}
        entityFieldMap={entityFieldMap}
        transformFn={transformFn}
        buildApiFiltersRef={buildApiFiltersRef}
        defaultFilterRef={defaultFilterRef}
        columnsRef={columnsRef}
        defaultSort={defaultSort}
        rowClickable={rowClickable}
        quickFilters={quickFilters}
        toolbarActions={toolbarActions}
        onRowClick={previewEnabled ? handlePreviewRowClick : onRowClick}
        getRowHref={previewEnabled ? getPreviewRowHref : undefined}
        isRowActive={
          activeId ? (row) => getPreviewId(row) === activeId : undefined
        }
        onDataChange={onDataChange}
        view={view}
        onViewChange={viewToggle ? setView : undefined}
        loading={loading}
        setLoading={setLoading}
        data={data}
        setData={setData}
        totalRows={totalRows}
        setTotalRows={setTotalRows}
        paginationModel={paginationModel}
        sortModel={sortModel}
        columnVisibilityModel={columnVisibilityModel}
        requestedFields={requestedFields}
        handleSortModelChange={handleSortModelChange}
        handlePaginationModelChange={handlePaginationModelChange}
        handleColumnVisibilityModelChange={handleColumnVisibilityModelChange}
        fitColumns={fitColumns}
        handleFitColumnsChange={setFitColumns}
      />
    </FilterProvider>
  );
};

EntityFetchTable.displayName = "EntityFetchTable";
