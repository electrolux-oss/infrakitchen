import { useCallback, useEffect, useMemo, useState } from "react";

import { Link as RouterLink } from "react-router";

import { PermissionWrapper, useConfig } from "../../common";
import { CommonDialog } from "../../common/components/dialogs";
import { useEventProvider } from "../../common/context";
import { notify, notifyError } from "../../common/hooks/useNotification";
import { HeroArrowPathIcon, HeroPlusCircleIcon } from "../../icons";
import {
  Alert,
  Button,
  Card,
  Spinner,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Tooltip,
} from "../../ui";
import { cn } from "../../utils/cn";
import { SYNC_STATUS_LABELS, providerName } from "../constants";
import {
  COST_SOURCES_QUERY,
  CREATE_COST_SOURCE_MUTATION,
  DELETE_COST_SOURCE_MUTATION,
  SYNC_COST_SOURCE_MUTATION,
  UPDATE_COST_SOURCE_MUTATION,
} from "../graphql";
import { CostSource, SyncStatus } from "../types";

import { CostSourceDialog, CostSourceFormValues } from "./CostSourceDialog";

const STATUS_CLASSES: Record<SyncStatus, string> = {
  never: "text-fg-muted",
  queued: "text-info",
  in_progress: "text-info",
  ok: "text-success",
  error: "text-error",
};

const POLL_INTERVAL_MS = 5000;

function formatDateTime(value: string | null): string {
  return value ? new Date(value).toLocaleString() : "—";
}

export function CostSources() {
  const { ikApi } = useConfig();
  const { event } = useEventProvider();
  const [sources, setSources] = useState<CostSource[]>([]);
  const [loading, setLoading] = useState(true);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [editing, setEditing] = useState<CostSource | null>(null);
  const [deleting, setDeleting] = useState<CostSource | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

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

  // sync status changes are published as events; poll as well while a sync runs
  useEffect(() => {
    if (event?._entity_name === "finops_cost_source") fetchSources();
  }, [event, fetchSources]);

  const syncing = sources.some(
    (source) =>
      source.syncStatus === "queued" || source.syncStatus === "in_progress",
  );
  useEffect(() => {
    if (!syncing) return;
    const timer = setInterval(fetchSources, POLL_INTERVAL_MS);
    return () => clearInterval(timer);
  }, [syncing, fetchSources]);

  // an organization-wide AWS source also reports the member accounts other AWS sources sync
  const duplicateAccounts = useMemo(() => {
    const aws = sources.filter((source) => source.provider === "aws");
    return (
      aws.length > 1 &&
      aws.some((source) => source.settings?.scope === "organization")
    );
  }, [sources]);

  const sync = async (source: CostSource, full: boolean) => {
    setBusyId(source.id);
    try {
      await ikApi.graphqlRequest(SYNC_COST_SOURCE_MUTATION, {
        id: source.id,
        full,
      });
      notify(full ? "Full resync queued" : "Sync queued", "success");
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

  return (
    <div className="flex w-full flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="m-0 text-body2 text-fg-muted">
          Cloud integrations whose costs are synced into InfraKitchen. Costs are
          refreshed every few hours; the first sync fetches the history.
        </p>
        <PermissionWrapper
          requiredPermission="api:cost"
          permissionAction="admin"
        >
          <Button
            variant="contained"
            startIcon={<HeroPlusCircleIcon />}
            onClick={() => {
              setEditing(null);
              setDialogOpen(true);
            }}
          >
            Add cost source
          </Button>
        </PermissionWrapper>
      </div>

      {duplicateAccounts ? (
        <Alert severity="warning">
          An AWS source reports the whole organization while other AWS sources
          report member accounts: those accounts are counted twice. Exclude them
          in one of the sources.
        </Alert>
      ) : null}

      <Card className="min-w-0">
        {loading ? (
          <div className="flex justify-center p-4">
            <Spinner size={24} />
          </div>
        ) : sources.length === 0 ? (
          <p className="m-0 text-body2 text-fg-muted">
            No cost sources yet. Add a cloud{" "}
            <RouterLink to="/integrations">integration</RouterLink> as a cost
            source to start syncing its costs.
          </p>
        ) : (
          <TableContainer>
            <Table size="small">
              <TableHead>
                <TableRow>
                  <TableCell>Integration</TableCell>
                  <TableCell>Provider</TableCell>
                  <TableCell>Status</TableCell>
                  <TableCell>Last sync</TableCell>
                  <TableCell>Data</TableCell>
                  <TableCell align="right">Actions</TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {sources.map((source) => (
                  <TableRow key={source.id} hover>
                    <TableCell>
                      {source.integration ? (
                        <RouterLink
                          to={`/integrations/${source.integrationId}`}
                        >
                          {source.integration.name}
                        </RouterLink>
                      ) : (
                        source.integrationId
                      )}
                      {!source.enabled ? (
                        <span className="ml-2 text-caption text-fg-muted">
                          (paused)
                        </span>
                      ) : null}
                    </TableCell>
                    <TableCell>{providerName(source.provider)}</TableCell>
                    <TableCell>
                      <span className={cn(STATUS_CLASSES[source.syncStatus])}>
                        {SYNC_STATUS_LABELS[source.syncStatus] ??
                          source.syncStatus}
                      </span>
                      {source.lastError && source.syncStatus === "error" ? (
                        <Tooltip title={source.lastError}>
                          <p className="m-0 max-w-72 truncate text-caption text-fg-muted">
                            {source.lastError}
                          </p>
                        </Tooltip>
                      ) : null}
                    </TableCell>
                    <TableCell>{formatDateTime(source.lastSyncedAt)}</TableCell>
                    <TableCell>
                      {source.dataFrom && source.dataTo
                        ? `${source.dataFrom} – ${source.dataTo}`
                        : "—"}
                    </TableCell>
                    <TableCell align="right">
                      <PermissionWrapper
                        requiredPermission="api:cost"
                        permissionAction="admin"
                      >
                        <div className="flex flex-wrap justify-end gap-1">
                          <Button
                            size="small"
                            startIcon={<HeroArrowPathIcon />}
                            disabled={!source.enabled || busyId === source.id}
                            onClick={() => sync(source, false)}
                          >
                            Sync now
                          </Button>
                          <Button
                            size="small"
                            variant="text"
                            disabled={!source.enabled || busyId === source.id}
                            onClick={() => sync(source, true)}
                          >
                            Full resync
                          </Button>
                          <Button
                            size="small"
                            variant="text"
                            onClick={() => {
                              setEditing(source);
                              setDialogOpen(true);
                            }}
                          >
                            Edit
                          </Button>
                          <Button
                            size="small"
                            variant="text"
                            onClick={() => setDeleting(source)}
                          >
                            Delete
                          </Button>
                        </div>
                      </PermissionWrapper>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </TableContainer>
        )}
      </Card>

      <CostSourceDialog
        open={dialogOpen}
        source={editing}
        existingIntegrationIds={sources.map((source) => source.integrationId)}
        onClose={() => {
          setDialogOpen(false);
          setEditing(null);
        }}
        onSubmit={submit}
      />

      <CommonDialog
        open={!!deleting}
        onClose={() => setDeleting(null)}
        title="Delete cost source?"
        content={
          <p className="m-0 text-body2">
            The synced costs of <strong>{deleting?.integration?.name}</strong>{" "}
            are deleted as well. The integration itself is kept.
          </p>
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
