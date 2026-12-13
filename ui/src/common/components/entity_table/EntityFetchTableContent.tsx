import {
  Dispatch,
  MouseEvent,
  MutableRefObject,
  ReactNode,
  SetStateAction,
  useEffect,
  useImperativeHandle,
  useMemo,
  useRef,
  Ref,
} from "react";

import { useConfig } from "../..";
import { IkEntity } from "../../../types";
import { ColumnVisibilityModel, PaginationModel, SortModel } from "../../../ui";
import {
  buildGraphqlFields,
  GraphqlFieldMap,
} from "../../graphql/buildGraphqlFields";
import { notifyError } from "../../hooks/useNotification";
import { useFilterContext } from "../filter_panel/FilterContext";
import { FilterPanel } from "../filter_panel/FilterPanel";

import { EntityFetchTableRef } from "./EntityFetchTable.types";
import { EntityTable, EntityTableColumn } from "./EntityTable";
import { EntityListView, ViewToggle } from "./ViewToggle";

interface EntityFetchTableContentProps {
  title: string;
  subtitle?: string;
  columns: EntityTableColumn[];
  entityName?: string;
  defaultFilter?: Record<string, any>;
  initialFilters?: Record<string, any>;
  entityFieldMap?: GraphqlFieldMap;
  transformFn?: (data: any) => any;
  rowClickable?: boolean;
  toolbarActions?: ReactNode;
  /** Content rendered between the filter panel and the grid (e.g. quick filter chips). */
  quickFilters?: ReactNode;
  onRowClick?: (row: any, event?: MouseEvent) => void;
  getRowHref?: (row: any) => string | undefined;
  isRowActive?: (row: any) => boolean;
  onDataChange?: (data: any[]) => void;
  view: EntityListView;
  /** Shows the Grid/Table toggle when set. */
  onViewChange?: (view: EntityListView) => void;
  buildApiFiltersRef: MutableRefObject<
    ((filterValues: Record<string, any>) => Record<string, any>) | undefined
  >;
  defaultFilterRef: MutableRefObject<Record<string, any> | undefined>;
  columnsRef: MutableRefObject<EntityTableColumn[]>;
  defaultSort?: { field: string; sort: "asc" | "desc" };
  loading: boolean;
  setLoading: Dispatch<SetStateAction<boolean>>;
  data: IkEntity[];
  setData: Dispatch<SetStateAction<IkEntity[]>>;
  totalRows: number;
  setTotalRows: Dispatch<SetStateAction<number>>;
  paginationModel: PaginationModel;
  sortModel: SortModel;
  columnVisibilityModel: ColumnVisibilityModel;
  requestedFields: string[];
  handleSortModelChange: (newSortModel: SortModel) => void;
  handlePaginationModelChange: (newPaginationModel: PaginationModel) => void;
  handleColumnVisibilityModelChange: (
    newColumnVisibilityModel: ColumnVisibilityModel,
  ) => void;
  fitColumns: boolean;
  handleFitColumnsChange: (fitColumns: boolean) => void;
}

export const EntityFetchTableContent = ({
  ref,
  ...props
}: EntityFetchTableContentProps & { ref?: Ref<EntityFetchTableRef> }) => {
  const {
    title,
    subtitle,
    columns,
    entityName,
    defaultFilter,
    initialFilters,
    entityFieldMap,
    transformFn,
    rowClickable,
    quickFilters,
    toolbarActions,
    onRowClick,
    getRowHref,
    isRowActive,
    onDataChange,
    view,
    onViewChange,
    buildApiFiltersRef,
    defaultFilterRef,
    columnsRef,
    defaultSort,
    loading,
    setLoading,
    data,
    setData,
    totalRows,
    setTotalRows,
    paginationModel,
    sortModel,
    columnVisibilityModel,
    requestedFields,
    handleSortModelChange,
    handlePaginationModelChange,
    handleColumnVisibilityModelChange,
    fitColumns,
    handleFitColumnsChange,
  } = props;

  const { ikApi } = useConfig();
  const { filters, filterValues, setFilterValues, hasFilters } =
    useFilterContext();

  const appliedInitialFiltersRef = useRef<string | null>(null);
  // Id of the newest request; responses of older ones are dropped so a slow
  // earlier fetch can't overwrite the rows of a later filter, sort or page.
  const latestRequestRef = useRef(0);
  const onDataChangeRef = useRef(onDataChange);
  onDataChangeRef.current = onDataChange;

  useEffect(() => {
    if (!initialFilters || Object.keys(initialFilters).length === 0) {
      return;
    }

    const serializedInitialFilters = JSON.stringify(initialFilters);
    if (appliedInitialFiltersRef.current === serializedInitialFilters) {
      return;
    }

    appliedInitialFiltersRef.current = serializedInitialFilters;
    setFilterValues(initialFilters);
  }, [initialFilters, setFilterValues]);

  const paginationPage = paginationModel.page;
  const paginationPageSize = paginationModel.pageSize;

  const fetchFilteredData = useMemo(() => {
    return async () => {
      const page = paginationPage;
      const pageSize = paginationPageSize;

      let apiFilters: Record<string, any> = {};

      if (filters.length > 0) {
        if (buildApiFiltersRef.current) {
          apiFilters = buildApiFiltersRef.current(filterValues);
        }
      } else if (defaultFilterRef.current ?? defaultFilter) {
        apiFilters = { ...(defaultFilterRef.current ?? defaultFilter) };
      }

      let sort: NonNullable<SortModel[number]>;
      if (sortModel.length === 0) {
        sort = defaultSort ?? { field: "updated_at", sort: "desc" };
      } else {
        sort = sortModel[0] as NonNullable<SortModel[number]>;
      }

      const sortFieldMap = new Map(
        columnsRef.current
          .filter((column: EntityTableColumn) => column.sortField)
          .map((column: EntityTableColumn) => [
            column.field!,
            column.sortField!,
          ]),
      );
      const apiSort = {
        field: sortFieldMap.get(sort.field) ?? sort.field,
        order: (sort.sort ?? "desc").toUpperCase() as "ASC" | "DESC",
      };

      const requestId = ++latestRequestRef.current;
      const isLatest = () => requestId === latestRequestRef.current;
      setLoading(true);

      try {
        const fetchParams = {
          filter: apiFilters,
          pagination: { page: page + 1, perPage: pageSize },
          sort: apiSort,
          fields: requestedFields,
        };

        await ikApi
          .graphqlRequest(
            `query Query($filter: JSON, $sort: [String!], $range: [Int!]) {
                            ${entityName}s(filter: $filter, sort: $sort, range: $range) {
                            ${buildGraphqlFields(
                              fetchParams.fields,
                              entityFieldMap || {},
                            )}
                            }
                            ${entityName}sCount(filter: $filter)
                    }`,
            {
              filter: fetchParams.filter,
              sort: [fetchParams.sort.field, fetchParams.sort.order],
              range: [
                (fetchParams.pagination.page - 1) *
                  fetchParams.pagination.perPage,
                fetchParams.pagination.page * fetchParams.pagination.perPage,
              ],
            },
          )
          .then((response: any) => {
            if (!isLatest()) return;
            const listData = response?.[`${entityName}s`] || [];
            const nextTotalRows = response?.[`${entityName}sCount`] || 0;
            const transformedData = transformFn
              ? listData.map(transformFn)
              : listData;

            setData(transformedData);
            onDataChangeRef.current?.(transformedData);
            setTotalRows(nextTotalRows);
          });
      } catch (e) {
        notifyError(e);
      } finally {
        if (isLatest()) setLoading(false);
      }
    };
  }, [
    ikApi,
    requestedFields,
    entityName,
    paginationPage,
    paginationPageSize,
    sortModel,
    filterValues,
    filters,
    transformFn,
    entityFieldMap,
    buildApiFiltersRef,
    defaultFilterRef,
    defaultFilter,
    defaultSort,
    columnsRef,
    setLoading,
    setData,
    setTotalRows,
  ]);

  useImperativeHandle(
    ref,
    () => ({
      refresh: fetchFilteredData,
    }),
    [fetchFilteredData],
  );

  // A filter change must start from the first page: a later page of the old
  // result set is usually empty for the new filters.
  const filterKey = JSON.stringify(filterValues);
  const lastFilterKeyRef = useRef(filterKey);
  const handlePaginationModelChangeRef = useRef(handlePaginationModelChange);
  handlePaginationModelChangeRef.current = handlePaginationModelChange;

  useEffect(() => {
    const filtersChanged = lastFilterKeyRef.current !== filterKey;
    lastFilterKeyRef.current = filterKey;
    if (filtersChanged && paginationPage !== 0) {
      // The page change re-runs this effect, which then fetches page 0.
      handlePaginationModelChangeRef.current({
        page: 0,
        pageSize: paginationPageSize,
      });
      return;
    }
    fetchFilteredData();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- fetchFilteredData already changes with filters and pagination
  }, [fetchFilteredData]);

  const filterRowActions = onViewChange ? (
    <>
      {toolbarActions}
      <ViewToggle
        value={view}
        onChange={onViewChange}
        ariaLabel={`${title} view`}
      />
    </>
  ) : (
    toolbarActions
  );

  return (
    <div className="w-full max-w-full self-center">
      {(hasFilters || filterRowActions) && (
        <FilterPanel actions={filterRowActions} />
      )}
      <EntityTable
        entityName={title}
        subtitle={subtitle}
        columns={columns}
        totalRows={totalRows}
        entities={data}
        loading={loading}
        paginationModel={paginationModel}
        sortModel={sortModel}
        handleSortModelChange={handleSortModelChange}
        handlePaginationModelChange={handlePaginationModelChange}
        columnVisibilityModel={columnVisibilityModel}
        handleColumnVisibilityModelChange={handleColumnVisibilityModelChange}
        fitColumns={fitColumns}
        handleFitColumnsChange={handleFitColumnsChange}
        onRefresh={fetchFilteredData}
        rowClickable={rowClickable}
        quickFilters={quickFilters}
        onRowClick={onRowClick}
        getRowHref={getRowHref}
        isRowActive={isRowActive}
        view={view}
      />
    </div>
  );
};

EntityFetchTableContent.displayName = "EntityFetchTableContent";
