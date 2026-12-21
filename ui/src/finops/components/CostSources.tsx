import { useCallback, useEffect, useMemo, useState } from "react";

import { Link as RouterLink } from "react-router";

import { PermissionWrapper, useConfig } from "../../common";
import { EntityLogs } from "../../common/components/activity/EntityLogs";
import { deleteIconButtonClass } from "../../common/components/buttons/deleteIconButtonClass";
import { CommonDialog } from "../../common/components/dialogs";
import { EntityReference } from "../../common/components/fields/CommonField";
import { RelativeTime } from "../../common/components/fields/RelativeTime";
import { useEventProvider } from "../../common/context";
import { notify, notifyError } from "../../common/hooks/useNotification";
import {
  HeroArrowPathIcon,
  HeroCommandLineIcon,
  HeroPencilSquareIcon,
  HeroPlusCircleIcon,
  HeroTrashIcon,
} from "../../icons";
import {
  Alert,
  Button,
  Card,
  IconButton,
  Label,
  type LabelTone,
  DataTable,
  type DataTableColumn,
  type SortModel,
  Spinner,
  Tooltip,
} from "../../ui";
import {
  SYNC_STATUS_LABELS,
  COST_PROVIDERS,
  ProviderLabel,
  formatDateRange,
  providerName,
} from "../constants";
import {
  CLOUD_INTEGRATIONS_QUERY,
  COST_SOURCES_QUERY,
  CREATE_COST_SOURCE_MUTATION,
  DELETE_COST_SOURCE_MUTATION,
  SYNC_COST_SOURCE_MUTATION,
  UPDATE_COST_SOURCE_MUTATION,
} from "../graphql";
import { CloudIntegrationOption, CostSource, SyncStatus } from "../types";

import { CostSourceDialog, CostSourceFormValues } from "./CostSourceDialog";
import { SyncDialog, type SyncRequest } from "./SyncDialog";

const STATUS_TONES: Record<SyncStatus, LabelTone> = {
  never: "default",
  queued: "info",
  in_progress: "info",
  ok: "success",
  error: "error",
};

const POLL_INTERVAL_MS = 5000;

export function CostSources() {
  const { ikApi, webSocketEnabled, globalConfig } = useConfig();
  const { event, resyncVersion } = useEventProvider();
  const [sources, setSources] = useState<CostSource[]>([]);
  const [loading, setLoading] = useState(true);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [editing, setEditing] = useState<CostSource | null>(null);
  const [enabling, setEnabling] = useState<CloudIntegrationOption | null>(null);
  const [integrations, setIntegrations] = useState<CloudIntegrationOption[]>(
    [],
  );
  const [deleting, setDeleting] = useState<CostSource | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [logsSource, setLogsSource] = useState<CostSource | null>(null);
  const [sortModel, setSortModel] = useState<SortModel>([
    { field: "integration", sort: "asc" },
  ]);
  const [syncTarget, setSyncTarget] = useState<CostSource | null>(null);
  const [availableSortModel, setAvailableSortModel] = useState<SortModel>([
    { field: "name", sort: "asc" },
  ]);

  const fetchSources = useCallback(async () => {
    try {
      const response = await ikApi.graphqlRequest<{
        costSources: CostSource[];
      }>(COST_SOURCES_QUERY);
      setSources(response.costSources);
    } catch (error) {
      notifyError(error);
    } finally {
      setLoading(false);
    }
  }, [ikApi]);

  useEffect(() => {
    fetchSources();
  }, [fetchSources]);

  useEffect(() => {
    ikApi
      .graphqlRequest<{ integrations: CloudIntegrationOption[] }>(
        CLOUD_INTEGRATIONS_QUERY,
        {
          filter: {
            integration_type: "cloud",
            integration_provider: COST_PROVIDERS.map((p) => p.slug),
          },
        },
      )
      .then((response) => setIntegrations(response.integrations))
      .catch(notifyError);
  }, [ikApi]);

  // integrations whose costs are not tracked yet
  const available = useMemo(() => {
    const covered = new Set(sources.map((source) => source.integrationId));
    return integrations.filter((integration) => !covered.has(integration.id));
  }, [sources, integrations]);

  // sync status changes are published as events; reload when some may have been lost
  useEffect(() => {
    if (event?._entity_name === "finops_cost_source") fetchSources();
  }, [event, fetchSources]);

  useEffect(() => {
    if (resyncVersion > 0) fetchSources();
  }, [resyncVersion, fetchSources]);

  const syncing = sources.some(
    (source) =>
      source.syncStatus === "queued" || source.syncStatus === "in_progress",
  );
  // without the event stream the status is only known by polling
  const eventsAvailable = !!webSocketEnabled && !!globalConfig?.websocket;
  useEffect(() => {
    if (!syncing || eventsAvailable) return;
    const timer = setInterval(fetchSources, POLL_INTERVAL_MS);
    return () => clearInterval(timer);
  }, [syncing, eventsAvailable, fetchSources]);

  // an organization-wide AWS source also reports the member accounts other AWS sources sync
  const duplicateAccounts = useMemo(() => {
    const aws = sources.filter((source) => source.provider === "aws");
    return (
      aws.length > 1 &&
      aws.some((source) => source.settings?.scope === "organization")
    );
  }, [sources]);

  const sync = async ({ full, dateFrom, dateTo }: SyncRequest) => {
    if (!syncTarget) return;
    setBusyId(syncTarget.id);
    try {
      await ikApi.graphqlRequest(SYNC_COST_SOURCE_MUTATION, {
        id: syncTarget.id,
        full,
        dateFrom,
        dateTo,
      });
      notify("Sync queued", "success");
      setSyncTarget(null);
      await fetchSources();
    } catch (error) {
      notifyError(error);
    } finally {
      setBusyId(null);
    }
  };

  const submit = async (values: CostSourceFormValues) => {
    if (editing) {
      await ikApi.graphqlRequest(UPDATE_COST_SOURCE_MUTATION, {
        id: editing.id,
        input: {
          enabled: values.enabled,
          settings: values.settings,
          accountInclude: values.accountInclude,
          accountExclude: values.accountExclude,
          backfillMonths: values.backfillMonths,
        },
      });
      notify("Cost source updated", "success");
    } else {
      await ikApi.graphqlRequest(CREATE_COST_SOURCE_MUTATION, {
        input: values,
      });
      notify("Cost source added, the first sync is queued", "success");
    }
    setDialogOpen(false);
    setEditing(null);
    setEnabling(null);
    await fetchSources();
  };

  const remove = async () => {
    if (!deleting) return;
    try {
      await ikApi.graphqlRequest(DELETE_COST_SOURCE_MUTATION, {
        id: deleting.id,
      });
      notify("Cost source deleted", "success");
      setDeleting(null);
      await fetchSources();
    } catch (error) {
      notifyError(error);
    }
  };

  const columns = useMemo<DataTableColumn<CostSource>[]>(() => {
    const byText = (a: string, b: string) =>
      a.localeCompare(b, undefined, { sensitivity: "base" });
    return [
      {
        field: "integration",
        headerName: "Integration",
        flex: 1.5,
        valueGetter: (_, row) => row.integration?.name ?? row.integrationId,
        sortComparator: byText,
        renderCell: ({ row: source }) => (
          <>
            <EntityReference
              id={source.integrationId}
              entityName="integration"
              name={source.integration?.name ?? source.integrationId}
              provider={source.provider}
            />
          </>
        ),
      },
      {
        field: "provider",
        headerName: "Provider",
        flex: 1,
        valueGetter: (_, row) => providerName(row.provider),
        sortComparator: byText,
        renderCell: ({ row }) => <ProviderLabel slug={row.provider} />,
      },
      {
        field: "status",
        headerName: "Status",
        flex: 1.5,
        valueGetter: (_, row) =>
          row.enabled
            ? (SYNC_STATUS_LABELS[row.syncStatus] ?? row.syncStatus)
            : "Paused",
        sortComparator: byText,
        renderCell: ({ row: source }) => (
          <>
            {source.enabled ? (
              <Label
                size="small"
                tone={STATUS_TONES[source.syncStatus]}
                label={
                  SYNC_STATUS_LABELS[source.syncStatus] ?? source.syncStatus
                }
              />
            ) : (
              <Label size="small" tone="warning" label="Paused" />
            )}
            {source.lastError && source.syncStatus === "error" ? (
              <Tooltip title={source.lastError}>
                <p className="m-0 max-w-72 truncate text-caption text-fg-muted">
                  {source.lastError}
                </p>
              </Tooltip>
            ) : null}
          </>
        ),
      },
      {
        field: "lastSyncedAt",
        headerName: "Last sync",
        flex: 1,
        valueGetter: (_, row) => row.lastSyncedAt ?? "",
        renderCell: ({ row: source }) =>
          source.lastSyncedAt ? (
            <RelativeTime date={source.lastSyncedAt} />
          ) : (
            "—"
          ),
      },
      {
        field: "nextSyncAt",
        headerName: "Next sync",
        flex: 1,
        valueGetter: (_, row) => row.nextSyncAt ?? "",
        renderCell: ({ row: source }) => {
          if (!source.enabled) return "—";
          // checked by the scheduler every 30 minutes, so it may be a little late
          if (!source.nextSyncAt || new Date(source.nextSyncAt) <= new Date()) {
            return <span className="text-fg-muted">Soon</span>;
          }
          return <RelativeTime date={source.nextSyncAt} />;
        },
      },
      {
        field: "dataRange",
        headerName: "Data range",
        flex: 1.5,
        valueGetter: (_, row) => row.dataFrom ?? "",
        renderCell: ({ row: source }) =>
          source.dataFrom && source.dataTo
            ? formatDateRange(source.dataFrom, source.dataTo)
            : "—",
      },
      {
        field: "actions",
        headerName: "",
        width: 210,
        align: "right",
        sortable: false,
        hideable: false,
        renderCell: ({ row: source }) => (
          <PermissionWrapper
            requiredPermission="api:cost"
            permissionAction="admin"
          >
            <div className="flex flex-nowrap justify-end gap-1">
              <Tooltip title="Sync">
                <span>
                  <IconButton
                    size="small"
                    aria-label="Sync"
                    disabled={!source.enabled || busyId === source.id}
                    onClick={() => setSyncTarget(source)}
                  >
                    <HeroArrowPathIcon fontSize="small" />
                  </IconButton>
                </span>
              </Tooltip>
              <Tooltip title="Sync logs">
                <IconButton
                  size="small"
                  aria-label="Sync logs"
                  onClick={() => setLogsSource(source)}
                >
                  <HeroCommandLineIcon fontSize="small" />
                </IconButton>
              </Tooltip>
              <Tooltip title="Edit">
                <IconButton
                  size="small"
                  aria-label="Edit"
                  onClick={() => {
                    setEditing(source);
                    setDialogOpen(true);
                  }}
                >
                  <HeroPencilSquareIcon fontSize="small" />
                </IconButton>
              </Tooltip>
              <Tooltip title="Delete">
                <IconButton
                  size="small"
                  className={deleteIconButtonClass}
                  aria-label="Delete"
                  onClick={() => setDeleting(source)}
                >
                  <HeroTrashIcon fontSize="small" />
                </IconButton>
              </Tooltip>
            </div>
          </PermissionWrapper>
        ),
      },
    ];
  }, [busyId]);

  const availableColumns = useMemo<DataTableColumn<CloudIntegrationOption>[]>(
    () => [
      {
        field: "name",
        headerName: "Integration",
        flex: 1.5,
        sortComparator: (a: string, b: string) =>
          a.localeCompare(b, undefined, { sensitivity: "base" }),
        renderCell: ({ row }) => (
          <EntityReference
            id={row.id}
            entityName="integration"
            name={row.name}
            provider={row.integrationProvider}
          />
        ),
      },
      {
        field: "provider",
        headerName: "Provider",
        flex: 1,
        valueGetter: (_, row) => providerName(row.integrationProvider),
        renderCell: ({ row }) => (
          <ProviderLabel slug={row.integrationProvider} />
        ),
      },
      {
        field: "status",
        headerName: "Status",
        flex: 1.5,
        sortable: false,
        renderCell: () => (
          <Label size="small" tone="default" label="Not enabled" />
        ),
      },
      {
        field: "actions",
        headerName: "",
        width: 80,
        sortable: false,
        resizable: false,
        hideable: false,
        align: "right",
        renderCell: ({ row }) => (
          <PermissionWrapper
            requiredPermission="api:cost"
            permissionAction="admin"
          >
            <Tooltip title="Enable cost tracking">
              <IconButton
                size="small"
                aria-label="Enable cost tracking"
                onClick={() => setEnabling(row)}
              >
                <HeroPlusCircleIcon fontSize="small" />
              </IconButton>
            </Tooltip>
          </PermissionWrapper>
        ),
      },
    ],
    [],
  );

  return (
    <div className="flex w-full flex-col gap-4">
      <p className="m-0 text-body2 text-fg-muted">
        Costs are synced from your cloud integrations. The first sync fetches
        the history. Enable cost tracking for the others below.
      </p>

      {duplicateAccounts ? (
        <Alert severity="warning">
          An AWS source reports the whole organization while other AWS sources
          report member accounts: those accounts are counted twice. Exclude them
          in one of the sources.
        </Alert>
      ) : null}

      {loading ? (
        <Card className="min-w-0">
          <div className="flex justify-center p-4">
            <Spinner size={24} />
          </div>
        </Card>
      ) : (
        <>
          {sources.length === 0 ? (
            <Card className="min-w-0">
              <p className="m-0 text-body2 text-fg-muted">
                No costs are tracked yet.
                {available.length > 0
                  ? " Enable costs for one of the integrations below."
                  : null}
              </p>
            </Card>
          ) : (
            <div className="flex flex-col gap-2">
              <h3 className="m-0 text-body2 font-semibold">
                Integrations with cost tracking
              </h3>
              <div className="min-w-0 overflow-hidden rounded-surface border border-divider bg-paper">
                <DataTable
                  rows={sources}
                  columns={columns}
                  hideFooter
                  density="compact"
                  sortModel={sortModel}
                  onSortModelChange={setSortModel}
                  aria-label="Integrations with cost tracking"
                />
              </div>
            </div>
          )}

          {available.length > 0 ? (
            <div className="flex flex-col gap-2">
              <h3 className="m-0 text-body2 font-semibold">
                Integrations without cost tracking
              </h3>
              <div className="max-w-4xl min-w-0 overflow-hidden rounded-surface border border-divider bg-paper">
                <DataTable
                  rows={available}
                  columns={availableColumns}
                  hideFooter
                  density="compact"
                  sortModel={availableSortModel}
                  onSortModelChange={setAvailableSortModel}
                  aria-label="Integrations without cost tracking"
                />
              </div>
            </div>
          ) : sources.length === 0 ? (
            <p className="m-0 text-body2 text-fg-muted">
              Add an AWS, Azure, Google Cloud, MongoDB Atlas or Datadog{" "}
              <RouterLink to="/integrations">integration</RouterLink> to track
              its costs.
            </p>
          ) : null}
        </>
      )}

      <CostSourceDialog
        open={dialogOpen || !!enabling}
        source={editing}
        integration={enabling}
        onClose={() => {
          setDialogOpen(false);
          setEditing(null);
          setEnabling(null);
        }}
        onSubmit={submit}
      />

      {syncTarget ? (
        <SyncDialog
          key={syncTarget.id}
          source={syncTarget}
          onClose={() => setSyncTarget(null)}
          onSync={sync}
        />
      ) : null}

      <CommonDialog
        open={!!logsSource}
        onClose={() => setLogsSource(null)}
        title={`Sync logs: ${logsSource?.integration?.name ?? ""}`}
        maxWidth="md"
        hasFooterActions={false}
        content={logsSource && <EntityLogs entityId={logsSource.id} />}
      />

      <CommonDialog
        open={!!deleting}
        onClose={() => setDeleting(null)}
        title="Delete cost source?"
        content={
          <div className="flex flex-col gap-2 text-body2">
            <p className="m-0">
              This stops cost tracking for{" "}
              <strong>{deleting?.integration?.name}</strong> and permanently
              deletes all of its synced cost data and any budgets that use this
              cost source.
            </p>
            <p className="m-0 text-fg-muted">
              The integration itself is not affected. You can add it as a cost
              source again later to fetch the history again.
            </p>
          </div>
        }
        actions={
          <Button variant="contained" color="error" onClick={remove}>
            Delete
          </Button>
        }
      />
    </div>
  );
}
