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
import {
  Alert,
  Button,
  Card,
  CardHeader,
  MenuItem,
  Select,
  Spinner,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
} from "../../ui";
import {
  DEFAULT_TOP_N,
  GROUP_BY_OPTIONS,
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
  "categories",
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
  return (
    <Select<string[]>
      multiple
      size="small"
      className="w-44"
      aria-label={label}
      displayEmpty
      value={value}
      onChange={(event) => onChange(event.target.value as string[])}
      renderValue={(selected) =>
        selected.length === 0
          ? `All ${label.toLowerCase()}`
          : selected.length === 1
            ? (options.find((o) => o.value === selected[0])?.label ??
              selected[0])
            : `${label}: ${selected.length}`
      }
    >
      {options.map((option) => (
        <MenuItem key={option.value} value={option.value}>
          {option.label}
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
  const series = useColoredSeries(report);
  const currency = report.currencies[0] ?? "USD";
  const showProvider =
    report.groupBy === "SERVICE" || report.groupBy === "ACCOUNT";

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
          {report.series.map((item, index) => (
            <TableRow key={item.key} hover>
              <TableCell>
                <span className="flex min-w-0 items-center gap-2">
                  <span
                    aria-hidden
                    className="inline-block size-2.5 shrink-0 rounded-sm"
                    style={{ backgroundColor: series[index]?.color }}
                  />
                  <span className="truncate">{item.label}</span>
                </span>
              </TableCell>
              {showProvider ? (
                <TableCell>{providerName(item.provider)}</TableCell>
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
          ))}
        </TableBody>
      </Table>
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
    ikApi
      .graphqlRequest<{ costReport: CostReport }>(COST_REPORT_QUERY, {
        filter: { dateFrom, dateTo, ...filters },
        groupBy,
        granularity,
        topN: DEFAULT_TOP_N,
      })
      .then((response) => {
        if (!cancelled) setReport(response.costReport);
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
          label="Categories"
          value={filters.categories}
          options={(options?.categories ?? []).map((c) => ({
            value: c,
            label: c,
          }))}
          onChange={(value) => updateParam("categories", value)}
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
                change === null
                  ? `No data for ${report.previousFrom} – ${report.previousTo}`
                  : `${change > 0 ? "▲" : change < 0 ? "▼" : ""} ${Math.abs(change).toFixed(1)}% vs ${report.previousFrom} – ${report.previousTo}`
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
                  <CardHeader title="Breakdown" />
                  <CostDonutChart report={report} />
                </Card>
              </div>
              <Card className="min-w-0">
                <CardHeader title="Costs" />
                <CostTable report={report} />
              </Card>
            </>
          )}
        </>
      ) : null}
    </div>
  );
}
