import {
  type ReactNode,
  useCallback,
  useEffect,
  useMemo,
  useState,
} from "react";

import { useSearchParams } from "react-router";

import { useConfig } from "../../common";
import { notifyError } from "../../common/hooks/useNotification";
import { ProviderIcon } from "../../icons/Icons";
import {
  Alert,
  Button,
  Card,
  CardHeader,
  Checkbox,
  MenuItem,
  Select,
  Spinner,
  Switch,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TablePagination,
  TableRow,
} from "../../ui";
import {
  DEFAULT_TOP_N,
  GROUP_BY_OPTIONS,
  OTHERS_COLOR,
  OTHERS_KEY,
  formatCurrency,
  providerName,
} from "../constants";
import { COST_FILTER_OPTIONS_QUERY, COST_REPORT_QUERY } from "../graphql";
import { CostFilterOptions, CostGranularity, CostReport } from "../types";

import {
  CostDonutChart,
  CostStackedBarChart,
  Sparkline,
  useColoredSeries,
} from "./charts";

const TABLE_PAGE_SIZES = [10, 25, 50];

type RangePreset = "mtd" | "3m" | "6m" | "12m" | "ytd";

const RANGE_OPTIONS: { value: RangePreset; label: string }[] = [
  { value: "mtd", label: "This month" },
  { value: "3m", label: "Last 3 months" },
  { value: "6m", label: "Last 6 months" },
  { value: "12m", label: "Last 12 months" },
  { value: "ytd", label: "Year to date" },
];

function isoDate(date: Date): string {
  const offset = date.getTimezoneOffset() * 60000;
  return new Date(date.getTime() - offset).toISOString().slice(0, 10);
}

function oneOf<T extends string>(
  value: string | null,
  allowed: readonly T[],
  fallback: T,
): T {
  return allowed.includes(value as T) ? (value as T) : fallback;
}

/** Inclusive date range of a preset; month presets include the current month. */
export function rangeFor(
  preset: RangePreset,
  today = new Date(),
): [string, string] {
  const end = isoDate(today);
  const monthsBack: Record<RangePreset, number> = {
    mtd: 0,
    "3m": 2,
    "6m": 5,
    "12m": 11,
    ytd: today.getMonth(),
  };
  const start = new Date(
    today.getFullYear(),
    today.getMonth() - monthsBack[preset],
    1,
  );
  return [isoDate(start), end];
}

const FILTER_PARAMS = [
  "providers",
  "costSourceIds",
  "accountIds",
  "services",
] as const;
type FilterParam = (typeof FILTER_PARAMS)[number];

function MultiFilter({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string[];
  options: { value: string; label: string }[];
  onChange: (value: string[]) => void;
}) {
  if (!options.length) return null;
  // no selection means no filter, which the list shows as everything ticked
  const allValues = options.map((option) => option.value);
  const isAll = value.length === 0 || value.length === options.length;
  const ticked = isAll ? allValues : value;
  const emit = (next: string[]) =>
    onChange(next.length === options.length ? [] : next);
  return (
    <Select<string[]>
      multiple
      size="small"
      className="w-44"
      aria-label={label}
      menuClassName="w-72"
      displayEmpty
      value={ticked}
      onChange={(event) => emit(event.target.value as string[])}
      renderValue={(selected) =>
        isAll
          ? `All ${label.toLowerCase()}`
          : selected.length === 1
            ? (options.find((o) => o.value === selected[0])?.label ??
              selected[0])
            : `${label}: ${selected.length}`
      }
    >
      <li
        role="none"
        className="sticky top-0 z-10 border-b border-divider bg-paper px-2 pb-1"
      >
        <label
          className="flex cursor-pointer items-center gap-1"
          title={`Select all ${label.toLowerCase()}`}
        >
          <span className="text-caption font-medium text-fg-muted uppercase">
            {label}
          </span>
          <span className="min-w-0 flex-1 pl-1.5 text-caption text-fg-muted">
            {ticked.length}/{options.length}
          </span>
          <span className="shrink-0 text-caption text-fg-muted">All</span>
          <Switch
            size="small"
            checked={isAll}
            disabled={isAll}
            onChange={(_, checked) => {
              if (checked) onChange([]);
            }}
          />
        </label>
      </li>
      {options.map((option) => (
        <MenuItem
          key={option.value}
          value={option.value}
          className="group gap-0 bg-transparent px-0 hover:bg-hover"
        >
          <Checkbox
            size="small"
            checked={ticked.includes(option.value)}
            readOnly
            tabIndex={-1}
            className="pointer-events-none"
          />
          <span className="w-0 flex-1 truncate">{option.label}</span>
          <Button
            variant="text"
            size="small"
            className="mr-2 hidden h-5 min-h-0 px-1.5 text-caption! group-hover:inline-flex"
            title={`Show only ${option.label}`}
            onClick={(event) => {
              event.stopPropagation();
              onChange([option.value]);
            }}
          >
            Only
          </Button>
        </MenuItem>
      ))}
    </Select>
  );
}

function StatTile({
  label,
  value,
  detail,
}: {
  label: string;
  value: string;
  detail?: ReactNode;
}) {
  return (
    <Card className="flex min-w-0 flex-1 flex-col gap-1">
      <span className="text-caption text-fg-muted">{label}</span>
      <span className="truncate text-h6 font-semibold text-fg tabular-nums">
        {value}
      </span>
      {detail ? (
        <span className="text-caption text-fg-muted">{detail}</span>
      ) : null}
    </Card>
  );
}

function CostTable({ report }: { report: CostReport }) {
  // the charts show the top groups, the rest is grey like their "Others"
  const series = useColoredSeries(report).map((item, index) =>
    index >= DEFAULT_TOP_N ? { ...item, color: OTHERS_COLOR } : item,
  );
  const currency = report.currencies[0] ?? "USD";
  const showProvider =
    report.groupBy === "SERVICE" || report.groupBy === "ACCOUNT";
  const [page, setPage] = useState(0);
  const [rowsPerPage, setRowsPerPage] = useState(TABLE_PAGE_SIZES[0]);
  // a new report may have fewer pages than the one shown before
  const lastPage = Math.max(
    0,
    Math.ceil(report.series.length / rowsPerPage) - 1,
  );
  const currentPage = Math.min(page, lastPage);
  const firstIndex = currentPage * rowsPerPage;

  return (
    <TableContainer>
      <Table size="small">
        <TableHead>
          <TableRow>
            <TableCell>Name</TableCell>
            {showProvider ? <TableCell>Provider</TableCell> : null}
            <TableCell>Trend</TableCell>
            <TableCell align="right">Share</TableCell>
            <TableCell align="right">Total</TableCell>
          </TableRow>
        </TableHead>
        <TableBody>
          {report.series
            .slice(firstIndex, firstIndex + rowsPerPage)
            .map((item, pageIndex) => {
              const index = firstIndex + pageIndex;
              return (
                <TableRow key={item.key} hover>
                  <TableCell>
                    <span className="flex min-w-0 items-center gap-2">
                      <span
                        aria-hidden
                        className="inline-block size-2.5 shrink-0 rounded-full"
                        style={{ backgroundColor: series[index]?.color }}
                      />
                      <span className="truncate">{item.label}</span>
                    </span>
                  </TableCell>
                  {showProvider ? (
                    <TableCell>
                      <span className="flex items-center gap-2">
                        <ProviderIcon provider={item.provider ?? undefined} />
                        {providerName(item.provider)}
                      </span>
                    </TableCell>
                  ) : null}
                  <TableCell>
                    <Sparkline
                      values={item.points.map((point) => point.amount)}
                      color={series[index]?.color ?? "var(--ik-chart-1)"}
                    />
                  </TableCell>
                  <TableCell align="right" className="tabular-nums">
                    {report.total
                      ? `${((item.total / report.total) * 100).toFixed(1)}%`
                      : "—"}
                  </TableCell>
                  <TableCell align="right" className="tabular-nums">
                    {formatCurrency(item.total, currency)}
                  </TableCell>
                </TableRow>
              );
            })}
        </TableBody>
      </Table>
      {report.series.length > TABLE_PAGE_SIZES[0] ? (
        <TablePagination
          className="border-t border-divider"
          count={report.series.length}
          page={currentPage}
          onPageChange={(_, newPage) => setPage(newPage)}
          rowsPerPage={rowsPerPage}
          onRowsPerPageChange={(event) => {
            setRowsPerPage(parseInt(event.target.value, 10));
            setPage(0);
          }}
          rowsPerPageOptions={TABLE_PAGE_SIZES}
        />
      ) : null}
    </TableContainer>
  );
}

export function CostOverview() {
  const { ikApi } = useConfig();
  const [searchParams, setSearchParams] = useSearchParams();

  // the URL can be edited by hand: unknown values fall back to the defaults
  const preset = oneOf(
    searchParams.get("range"),
    RANGE_OPTIONS.map((option) => option.value),
    "3m",
  );
  const groupBy = oneOf(
    searchParams.get("groupBy"),
    GROUP_BY_OPTIONS.map((option) => option.value),
    "SERVICE",
  );
  const granularity = oneOf<CostGranularity>(
    searchParams.get("granularity"),
    ["MONTHLY", "DAILY"],
    "MONTHLY",
  );
  const filters = useMemo(
    () =>
      Object.fromEntries(
        FILTER_PARAMS.map((param) => [param, searchParams.getAll(param)]),
      ) as Record<FilterParam, string[]>,
    [searchParams],
  );
  const [dateFrom, dateTo] = useMemo(() => rangeFor(preset), [preset]);

  const [report, setReport] = useState<CostReport | null>(null);
  // every group, for the table
  const [fullReport, setFullReport] = useState<CostReport | null>(null);
  const [options, setOptions] = useState<CostFilterOptions | null>(null);
  const [loading, setLoading] = useState(true);

  const updateParam = useCallback(
    (name: string, value: string | string[]) => {
      setSearchParams(
        (params) => {
          const next = new URLSearchParams(params);
          next.delete(name);
          for (const item of Array.isArray(value) ? value : [value]) {
            next.append(name, item);
          }
          return next;
        },
        { replace: true },
      );
    },
    [setSearchParams],
  );

  const clearFilters = useCallback(() => {
    setSearchParams(
      (params) => {
        const next = new URLSearchParams(params);
        FILTER_PARAMS.forEach((param) => next.delete(param));
        return next;
      },
      { replace: true },
    );
  }, [setSearchParams]);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    const request = (topN: number | null) =>
      ikApi
        .graphqlRequest<{ costReport: CostReport }>(COST_REPORT_QUERY, {
          filter: { dateFrom, dateTo, ...filters },
          groupBy,
          granularity,
          topN,
        })
        .then((response) => response.costReport);
    Promise.all([request(DEFAULT_TOP_N), request(null)])
      .then(([top, full]) => {
        if (cancelled) return;
        setReport(top);
        setFullReport(full);
      })
      .catch((error) => {
        if (!cancelled) notifyError(error);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [ikApi, dateFrom, dateTo, filters, groupBy, granularity]);

  useEffect(() => {
    ikApi
      .graphqlRequest<{ costFilterOptions: CostFilterOptions }>(
        COST_FILTER_OPTIONS_QUERY,
        { dateFrom, dateTo },
      )
      .then((response) => setOptions(response.costFilterOptions))
      .catch(notifyError);
  }, [ikApi, dateFrom, dateTo]);

  const currency = report?.currencies[0] ?? "USD";
  const change =
    report && report.previousTotal
      ? ((report.total - report.previousTotal) / report.previousTotal) * 100
      : null;
  const hasFilters = FILTER_PARAMS.some((param) => filters[param].length > 0);
  const topSeries = report?.series.find((item) => item.key !== OTHERS_KEY);

  return (
    <div className="flex w-full flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2">
        <Select<string>
          size="small"
          className="w-40"
          aria-label="Period"
          value={preset}
          onChange={(event) => updateParam("range", event.target.value)}
        >
          {RANGE_OPTIONS.map((option) => (
            <MenuItem key={option.value} value={option.value}>
              {option.label}
            </MenuItem>
          ))}
        </Select>
        <Select<string>
          size="small"
          className="w-32"
          aria-label="Granularity"
          value={granularity}
          onChange={(event) => updateParam("granularity", event.target.value)}
        >
          <MenuItem value="MONTHLY">Monthly</MenuItem>
          <MenuItem value="DAILY">Daily</MenuItem>
        </Select>
        <Select<string>
          size="small"
          className="w-44"
          aria-label="Group by"
          value={groupBy}
          renderValue={(value) =>
            `By ${GROUP_BY_OPTIONS.find((o) => o.value === value)?.label.toLowerCase()}`
          }
          onChange={(event) => updateParam("groupBy", event.target.value)}
        >
          {GROUP_BY_OPTIONS.map((option) => (
            <MenuItem key={option.value} value={option.value}>
              {option.label}
            </MenuItem>
          ))}
        </Select>
        <MultiFilter
          label="Providers"
          value={filters.providers}
          options={(options?.providers ?? []).map((p) => ({
            value: p,
            label: providerName(p),
          }))}
          onChange={(value) => updateParam("providers", value)}
        />
        <MultiFilter
          label="Sources"
          value={filters.costSourceIds}
          options={(options?.costSources ?? []).map((s) => ({
            value: s.id,
            label: s.name,
          }))}
          onChange={(value) => updateParam("costSourceIds", value)}
        />
        <MultiFilter
          label="Accounts"
          value={filters.accountIds}
          options={(options?.accounts ?? []).map((a) => ({
            value: a.id,
            label: a.name === a.id ? a.id : `${a.name} (${a.id})`,
          }))}
          onChange={(value) => updateParam("accountIds", value)}
        />
        <MultiFilter
          label="Services"
          value={filters.services}
          options={(options?.services ?? []).map((s) => ({
            value: s,
            label: s,
          }))}
          onChange={(value) => updateParam("services", value)}
        />
        {hasFilters ? (
          <Button variant="text" size="small" onClick={clearFilters}>
            Clear filters
          </Button>
        ) : null}
        {loading ? <Spinner size={20} /> : null}
      </div>

      {report && report.currencies.length > 1 ? (
        <Alert severity="warning">
          Costs are reported in several currencies (
          {report.currencies.join(", ")}) and are summed without conversion.
        </Alert>
      ) : null}

      {report ? (
        <>
          <div className="flex flex-col gap-4 sm:flex-row">
            <StatTile
              label="Total cost"
              value={formatCurrency(report.total, currency)}
              detail={`${dateFrom} – ${dateTo}`}
            />
            <StatTile
              label="Previous period"
              value={formatCurrency(report.previousTotal, currency)}
              detail={
                change === null ? (
                  `No data for ${report.previousFrom} – ${report.previousTo}`
                ) : (
                  <>
                    <span
                      className={
                        change > 0
                          ? "text-error"
                          : change < 0
                            ? "text-success"
                            : undefined
                      }
                    >
                      {change > 0 ? "▲" : change < 0 ? "▼" : ""}{" "}
                      {Math.abs(change).toFixed(1)}%
                    </span>{" "}
                    vs {report.previousFrom} – {report.previousTo}
                  </>
                )
              }
            />
            <StatTile
              label={`Top ${GROUP_BY_OPTIONS.find((o) => o.value === groupBy)?.label.toLowerCase()}`}
              value={topSeries?.label ?? "—"}
              detail={
                topSeries
                  ? formatCurrency(topSeries.total, currency)
                  : undefined
              }
            />
          </div>

          {report.series.length === 0 ? (
            <Card>
              <p className="m-0 text-body2 text-fg-muted">
                No costs for this period. Add a cost source on the Sources tab
                and wait for its first sync.
              </p>
            </Card>
          ) : (
            <>
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
                <Card className="min-w-0 lg:col-span-2">
                  <CardHeader title="Cost over time" />
                  <CostStackedBarChart report={report} />
                </Card>
                <Card className="min-w-0">
                  <CardHeader title="Cost distribution" />
                  <CostDonutChart report={report} />
                </Card>
              </div>
              <Card className="min-w-0">
                <CardHeader
                  title={`Cost by ${GROUP_BY_OPTIONS.find((o) => o.value === groupBy)?.label.toLowerCase()}`}
                />
                <CostTable report={fullReport ?? report} />
              </Card>
            </>
          )}
        </>
      ) : null}
    </div>
  );
}
