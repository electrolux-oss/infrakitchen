import { ReactNode } from "react";

import { ProviderIcon } from "../../../icons/Icons";
import { RenderCellParams, Tooltip } from "../../../ui";
import { ENTITY_STATUS } from "../../../utils/constants";
import { useConfig } from "../../context/ConfigContext";
import { getProviderDisplayName } from "../../utils";
import {
  CreateMenuButton,
  CreateMenuOption,
} from "../buttons/CreateMenuButton";
import { Entity } from "../entities/Entity";
import { EntityLink } from "../entities/EntityLink";
import { UserAvatar } from "../entities/UserAvatar";
import { getProviderValue } from "../fields/CommonField";
import { RelativeTime } from "../fields/RelativeTime";
import { ColumnFilterSpec } from "../filter_panel/FilterConfig";
import { serverSearchReference } from "../filter_panel/referenceLoaders";
import { StatusLabel } from "../labels";
import { Labels } from "../labels/Labels";

import { EntityTableColumn } from "./EntityTable";

/** Options for {@link entityNameColumn}. */
export interface EntityNameColumnOptions {
  /** Entity type in snake_case, e.g. "integration". */
  entityName: string;
  /** Prefix a status dot and add the Status filter. */
  withStatus?: boolean;
  /** Extra row fields the cell reads (e.g. for the adornment). */
  fetchFields?: string[];
  /** Shown after the name, e.g. the ABSTRACT chip. */
  adornment?: (row: any) => ReactNode;
}

/**
 * Name column: a plain link to the entity (no pill, no inline provider
 * icon), which the card title styles bold. Optionally led by a status dot
 * and followed by an adornment.
 */
export const entityNameColumn = ({
  entityName,
  withStatus = false,
  fetchFields = [],
  adornment,
}: EntityNameColumnOptions): EntityTableColumn => ({
  field: "name",
  headerName: "Name",
  fetchFields: [
    "name",
    "id",
    "entityName",
    ...(withStatus ? ["status"] : []),
    ...fetchFields,
  ],
  flex: 1,
  hideable: false,
  filter: withStatus ? [NAME_FILTER, STATUS_FILTER] : NAME_FILTER,
  renderCell: ({ row }: RenderCellParams) => (
    <div className="flex min-w-0 items-center gap-2">
      {withStatus && row.status && <StatusLabel status={row.status} compact />}
      {row.id && (
        <EntityLink
          id={row.id}
          entityName={entityName}
          name={row.name}
          identifier={row.identifier}
        />
      )}
      {adornment?.(row)}
    </div>
  ),
});

/**
 * Provider logo + name. Cards lead with a large logo instead (name in its
 * tooltip). Spread it to add a filter or sort field.
 */
export const providerColumn = (field: string): EntityTableColumn => ({
  field,
  headerName: "Provider",
  flex: 1,
  card: "icon",
  renderCell: (params: RenderCellParams) =>
    params.value ? (
      <div className="flex h-full items-center">
        {getProviderValue(params.value, 18)}
      </div>
    ) : null,
  renderCardCell: (params: RenderCellParams) =>
    params.value ? (
      <Tooltip title={getProviderDisplayName(params.value)}>
        <span className="flex">
          <ProviderIcon provider={params.value} size={32} />
        </span>
      </Tooltip>
    ) : null,
});

/** Enabled/Disabled pill with the Status filter; cards show it in the header. */
export const statusColumn = (): EntityTableColumn => ({
  field: "status",
  headerName: "Status",
  width: 130,
  filter: STATUS_FILTER,
  renderCell: (params: RenderCellParams) =>
    params.value ? <StatusLabel status={params.value} /> : null,
});

/** Description column; cards show it under the name. */
export const descriptionColumn = (
  options: { filterable?: boolean } = {},
): EntityTableColumn => ({
  field: "description",
  headerName: "Description",
  flex: 2,
  sortable: false,
  ...(options.filterable
    ? {
        filter: {
          field: "description",
          operators: ["like", "not_like", "eq"],
          valueType: "text",
          defaultOperator: "like",
        },
      }
    : {}),
});

type CreateOptionsBuilder = (
  row: any,
  globalConfig: Record<string, any> | undefined,
) => CreateMenuOption[];

function CreateActions({
  row,
  buildOptions,
  className,
}: {
  row: any;
  buildOptions: CreateOptionsBuilder;
  className?: string;
}) {
  const { globalConfig } = useConfig();
  return (
    <CreateMenuButton
      className={className}
      options={buildOptions(row, globalConfig)}
      registerPrefill={false}
    />
  );
}

/**
 * The create shortcuts of the entity's page header, per row: revealed on row
 * hover in the table (always visible on touch devices), a full-width card
 * footer in cards. `fetchFields` are the row fields `buildOptions` reads.
 */
export const createActionsColumn = (
  fetchFields: string[],
  buildOptions: CreateOptionsBuilder,
): EntityTableColumn => ({
  field: "createActions",
  headerName: "",
  width: 170,
  align: "right",
  card: "footer",
  sortable: false,
  filterable: false,
  hideable: false,
  fetchFields: ["id", ...fetchFields],
  renderCell: (params: RenderCellParams) => (
    <div className="flex h-full items-center justify-end transition-opacity group-focus-within/row:opacity-100 group-hover/row:opacity-100 [@media(hover:hover)]:opacity-0">
      <CreateActions row={params.row} buildOptions={buildOptions} />
    </div>
  ),
  renderCardCell: (params: RenderCellParams) => (
    <CreateActions
      row={params.row}
      buildOptions={buildOptions}
      className="w-full"
    />
  ),
});

/**
 * Shared fixed width for every relative-time column (Created, Updated, Time,
 * …). 112px fits the largest short value ("12mo ago") plus the column
 * header's text + sort icon + resize handle.
 */
export const RELATIVE_TIME_COLUMN_WIDTH = 112;

/** Options for a relative-time column (renderer = RelativeTime, size small). */
export interface RelativeTimeColumnOptions {
  /** API sort field, when it differs from the column `field`. */
  sortField?: string;
  /**
   * Date accessor, for entities whose API field name differs from the row
   * property (e.g. field "created_at" but `row.createdAt`). Defaults to
   * `params.value`, which matches when the field and row property agree.
   */
  value?: (params: RenderCellParams) => string | Date | null | undefined;
  /** Fixed column width; defaults to {@link RELATIVE_TIME_COLUMN_WIDTH}. */
  width?: number;
}

/** Options for the Created + Last Updated column pair. */
export interface CreatedUpdatedColumnOptions {
  createdField?: string;
  updatedField?: string;
  createdSortField?: string;
  updatedSortField?: string;
  createdValue?: (params: RenderCellParams) => string | Date | null | undefined;
  updatedValue?: (params: RenderCellParams) => string | Date | null | undefined;
  /**
   * Fold the creator avatar into the Created cell (time + avatar) instead of
   * a separate Creator column; the creator reference filter is kept.
   */
  withCreator?: boolean;
}

/** A single "relative time" column (e.g. Created, Last Updated, Time). */
export const relativeTimeColumn = (
  field: string,
  headerName: string,
  options: RelativeTimeColumnOptions = {},
): EntityTableColumn => ({
  field,
  headerName,
  width: options.width ?? RELATIVE_TIME_COLUMN_WIDTH,
  align: "right",
  headerAlign: "right",
  ...(options.sortField ? { sortField: options.sortField } : {}),
  renderCell: (params: RenderCellParams) => {
    const date = options.value
      ? options.value(params)
      : (params.value as string | Date | null | undefined);
    return date ? <RelativeTime date={date} compact /> : null;
  },
});

/** Text filter on `name`, preselected in the filter bar. */
export const NAME_FILTER: ColumnFilterSpec = {
  field: "name",
  operators: ["like", "not_like", "eq"],
  valueType: "text",
  defaultOperator: "like",
  defaultSelected: true,
};

/** Enabled / Disabled filter on `status`. */
export const STATUS_FILTER: ColumnFilterSpec = {
  field: "status",
  label: "Status",
  operators: ["eq", "in"],
  valueType: "select",
  defaultOperator: "eq",
  selectOptions: [
    { label: "Enabled", value: ENTITY_STATUS.ENABLED },
    { label: "Disabled", value: ENTITY_STATUS.DISABLED },
  ],
};

/** User reference filter on `created_by`. */
export const CREATOR_FILTER: ColumnFilterSpec = {
  field: "created_by",
  label: "Creator",
  operators: ["eq", "in"],
  valueType: "reference",
  defaultOperator: "eq",
  makeReferenceLoader: serverSearchReference({
    entityPlural: "users",
    labelField: "identifier",
  }),
};

/**
 * "Updated" column that also carries the Creator filter, for tables that
 * don't show a Created column.
 */
export const updatedWithCreatorFilterColumn = (): EntityTableColumn => ({
  ...relativeTimeColumn("updatedAt", "Updated"),
  filter: CREATOR_FILTER,
});

/** Created time plus creator avatar in one cell; filters by creator. */
export const createdByColumn = (
  options: CreatedUpdatedColumnOptions,
): EntityTableColumn => {
  const field = options.createdField ?? "createdAt";
  const time = relativeTimeColumn(field, "Created", {
    sortField: options.createdSortField,
    value: options.createdValue,
    width: RELATIVE_TIME_COLUMN_WIDTH,
  });
  return {
    ...time,
    fetchFields: ["creator", field],
    filter: CREATOR_FILTER,
    renderCell: (params: RenderCellParams) => {
      const date = options.createdValue
        ? options.createdValue(params)
        : (params.value as string | Date | null | undefined);
      const user = params.row.creator;
      return (
        <div className="inline-flex min-w-0 items-center gap-1.5">
          {date ? <RelativeTime date={date} compact /> : null}
          {user?.id && <UserAvatar id={user.id} identifier={user.identifier} />}
        </div>
      );
    },
  };
};

/** The recurring Created / Last Updated column pair. */
export const createdUpdatedColumns = (
  options: CreatedUpdatedColumnOptions = {},
): EntityTableColumn[] => [
  options.withCreator
    ? createdByColumn(options)
    : relativeTimeColumn(options.createdField ?? "createdAt", "Created", {
        sortField: options.createdSortField,
        value: options.createdValue,
      }),
  relativeTimeColumn(options.updatedField ?? "updatedAt", "Updated", {
    sortField: options.updatedSortField,
    value: options.updatedValue,
  }),
];

/**
 * The recurring Labels column (compact chips + contains_all filter). The only
 * per-entity difference is the labelsEntity used to load filter options.
 */
export const labelsColumn = (labelsEntity: string): EntityTableColumn => ({
  field: "labels",
  headerName: "Labels",
  flex: 1,
  sortable: false,
  filter: {
    field: "labels",
    operators: ["contains_all"],
    valueType: "autocomplete-multiple",
    defaultOperator: "contains_all",
    labelsEntity,
  },
  valueGetter: (_value: any, row: any) => (row.labels || []).join(", "),
  renderCell: (params: RenderCellParams) => (
    <Labels labels={params.row.labels || []} />
  ),
});

/** Shared width for avatar-only user columns: just the avatar plus padding. */
export const USER_AVATAR_COLUMN_WIDTH = 80;

/** Options for the shared creator/user column. */
export interface UserColumnOptions {
  /** Column field; defaults to "creator". */
  field?: string;
  /** Header label; defaults to "Creator". */
  headerName?: string;
  /** Row accessor for the user object; defaults to `row.creator`. */
  value?: (row: any) => any;
  /** API sort field; pass null to omit (tables whose API can't sort by user). */
  sortField?: string | null;
  /** Filter field on the API; defaults to "created_by". */
  filterField?: string;
  /** Disable client/server sorting entirely. */
  sortable?: boolean;
  /** Omit the reference filter (for tables that can't filter by created_by). */
  disableFilter?: boolean;
}

/**
 * The recurring Creator / User column, rendered as an avatar only — it already
 * links to the user and shows the identifier in a tooltip, so the name would
 * just repeat it. Sorting and filtering still use the full identifier.
 */
export const userColumn = (
  options: UserColumnOptions = {},
): EntityTableColumn => {
  const field = options.field ?? "creator";
  const getUser = options.value ?? ((row: any) => row?.creator);
  const sortField =
    options.sortField === undefined ? `${field}.identifier` : options.sortField;

  return {
    field,
    headerName: options.headerName ?? "Creator",
    width: USER_AVATAR_COLUMN_WIDTH,
    ...(options.sortable === false ? { sortable: false } : {}),
    ...(sortField ? { sortField } : {}),
    ...(options.disableFilter
      ? {}
      : {
          filter: {
            field: options.filterField ?? "created_by",
            operators: ["eq", "in"],
            valueType: "reference",
            defaultOperator: "eq",
            makeReferenceLoader: serverSearchReference({
              entityPlural: "users",
              labelField: "identifier",
            }),
          },
        }),
    valueGetter: (_value: any, row: any) => getUser(row)?.identifier || "",
    renderCell: (params: RenderCellParams) => {
      const user = getUser(params.row);
      if (!user?.id) return null;
      return <Entity entity={{ ...user, entityType: "user" }} hideName />;
    },
  };
};

/**
 * Right alignment for columns whose value is a number, following the usual
 * convention that digits line up by place value. Spread into a column def.
 */
export const NUMERIC_COLUMN_ALIGN = {
  align: "right",
  headerAlign: "right",
} as const;
