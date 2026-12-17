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
  FormControlLabel,
  IconButton,
  Radio,
  RadioGroup,
  Spinner,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  TextField,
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

const DEFAULT_BACKFILL_MONTHS: Record<string, number> = { azure: 11 };

const formatMonth = (date: Date) =>
  date.toLocaleDateString("en", { month: "long", year: "numeric" });

type SyncMode = "recent" | "full" | "custom";

const monthStart = (back: number) => {
  const now = new Date();
  return new Date(now.getFullYear(), now.getMonth() - back, 1);
};

// mirrors the server: a source never synced is always fetched in full
const syncedMonths = (source: CostSource, mode: SyncMode) =>
  mode === "full" || (mode === "recent" && !source.lastSuccessAt)
    ? (source.backfillMonths ?? DEFAULT_BACKFILL_MONTHS[source.provider] ?? 12)
    : 1;

const rangeLabel = (from: string, to: string) => {
  const label = (value: string) =>
    formatMonth(
      new Date(Number(value.slice(0, 4)), Number(value.slice(5)) - 1),
    );
  return from === to ? label(from) : `${label(from)} to ${label(to)}`;
};

const modeRange = (source: CostSource, mode: SyncMode) => {
  const months = syncedMonths(source, mode) + 1;
  const range = rangeLabel(
    toMonthValue(monthStart(months - 1)),
    toMonthValue(new Date()),
  );
  return `${range} (${months} months)`;
};

const toMonthValue = (date: Date) =>
  `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}`;

export function CostSources() {
  const { ikApi } = useConfig();
  const { event } = useEventProvider();
  const [sources, setSources] = useState<CostSource[]>([]);
  const [loading, setLoading] = useState(true);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [editing, setEditing] = useState<CostSource | null>(null);
  const [deleting, setDeleting] = useState<CostSource | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [logsSource, setLogsSource] = useState<CostSource | null>(null);
  const [syncTarget, setSyncTarget] = useState<CostSource | null>(null);
  const [mode, setMode] = useState<SyncMode>("recent");
  const [monthFrom, setMonthFrom] = useState("");
  const [monthTo, setMonthTo] = useState("");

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

  const openSyncDialog = (source: CostSource) => {
    setMode("recent");
    setMonthFrom(toMonthValue(monthStart(1)));
    setMonthTo(toMonthValue(new Date()));
    setSyncTarget(source);
  };

  const sync = async () => {
    if (!syncTarget) return;
    setBusyId(syncTarget.id);
    try {
      await ikApi.graphqlRequest(SYNC_COST_SOURCE_MUTATION, {
        id: syncTarget.id,
        full: mode === "full",
        dateFrom: mode === "custom" ? `${monthFrom}-01` : null,
        dateTo: mode === "custom" ? `${monthTo}-01` : null,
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
                  <TableCell>Data range</TableCell>
                  <TableCell align="right" aria-label="Actions" />
                </TableRow>
              </TableHead>
              <TableBody>
                {sources.map((source) => (
                  <TableRow key={source.id} hover>
                    <TableCell>
                      {source.integration ? (
                        <EntityReference
                          id={source.integrationId}
                          entityName="integration"
                          name={source.integration.name}
                          provider={source.integration.integrationProvider}
                        />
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
                    <TableCell>
                      {source.lastSyncedAt ? (
                        <RelativeTime date={source.lastSyncedAt} />
                      ) : (
                        "—"
                      )}
                    </TableCell>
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
                          <Tooltip title="Sync">
                            <span>
                              <IconButton
                                size="small"
                                aria-label="Sync"
                                disabled={
                                  !source.enabled || busyId === source.id
                                }
                                onClick={() => openSyncDialog(source)}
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
        open={!!syncTarget}
        onClose={() => setSyncTarget(null)}
        title={`Sync ${syncTarget ? providerName(syncTarget.provider) : ""} costs: ${syncTarget?.integration?.name ?? ""}`}
        content={
          syncTarget && (
            <div className="flex flex-col gap-3 pt-2 text-body2">
              <RadioGroup
                aria-label="sync-mode"
                name="sync-mode"
                value={mode}
                onChange={(_, value) => setMode(value as SyncMode)}
              >
                <FormControlLabel
                  control={<Radio value="recent" />}
                  label={`Recent: ${modeRange(syncTarget, "recent")}`}
                />
                <FormControlLabel
                  control={<Radio value="full" />}
                  label={`Full history: ${modeRange(syncTarget, "full")}`}
                />
                <FormControlLabel
                  control={<Radio value="custom" />}
                  label="Custom: choose the months"
                />
              </RadioGroup>
              {mode === "custom" && (
                <div className="flex gap-4">
                  <TextField
                    label="From month"
                    size="small"
                    type="month"
                    className="flex-1"
                    value={monthFrom}
                    onChange={(event) => setMonthFrom(event.target.value)}
                    InputLabelProps={{ shrink: true }}
                    inputProps={{ max: monthTo || undefined }}
                  />
                  <TextField
                    label="To month"
                    size="small"
                    type="month"
                    className="flex-1"
                    value={monthTo}
                    onChange={(event) => setMonthTo(event.target.value)}
                    InputLabelProps={{ shrink: true }}
                    inputProps={{
                      min: monthFrom || undefined,
                      max: toMonthValue(new Date()),
                    }}
                  />
                </div>
              )}
              <p className="m-0">
                {mode === "custom" ? (
                  monthFrom && monthTo && monthFrom <= monthTo ? (
                    <>
                      Fetches <strong>{rangeLabel(monthFrom, monthTo)}</strong>{" "}
                      and replaces the stored costs for these months.
                    </>
                  ) : (
                    "Choose a valid range of months."
                  )
                ) : (
                  "Replaces the stored costs for these months."
                )}
              </p>
              {mode === "recent" && !syncTarget.lastSuccessAt && (
                <p className="m-0 text-fg-muted">
                  This source has never been synced, so the whole history is
                  fetched.
                </p>
              )}
              {mode !== "full" && (
                <p className="m-0 text-fg-muted">
                  Other months are kept as they are.
                </p>
              )}
            </div>
          )
        }
        actions={
          <Button
            variant="contained"
            disabled={
              mode === "custom" &&
              (!monthFrom || !monthTo || monthFrom > monthTo)
            }
            onClick={sync}
          >
            Sync
          </Button>
        }
      />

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
