import { useMemo } from "react";

import {
  Bar,
  type BarShapeProps,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  Pie,
  PieChart,
  Rectangle,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import {
  formatCurrency,
  formatPeriod,
  isOpenPeriod,
  seriesColor,
} from "../constants";
import { CostGroupBy, CostReport } from "../types";

const AXIS_TICK = { fill: "var(--ik-fg-muted)", fontSize: 12 };

interface ColoredSeries {
  key: string;
  label: string;
  color: string;
  total: number;
}

export function useColoredSeries(report: CostReport | null): ColoredSeries[] {
  return useMemo(
    () =>
      (report?.series ?? []).map((series, index) => ({
        key: series.key,
        label: series.label,
        total: series.total,
        color: seriesColor(series.key, index, report?.groupBy as CostGroupBy),
      })),
    [report],
  );
}

function ChartLegend({ series }: { series: ColoredSeries[] }) {
  return (
    <ul className="m-0 flex list-none flex-wrap gap-x-4 gap-y-1 p-0 text-caption text-fg-muted">
      {series.map((item) => (
        <li key={item.key} className="flex min-w-0 items-center gap-1.5">
          <span
            aria-hidden
            className="inline-block size-2.5 shrink-0 rounded-full"
            style={{ backgroundColor: item.color }}
          />
          <span className="max-w-56 truncate" title={item.label}>
            {item.label}
          </span>
        </li>
      ))}
    </ul>
  );
}

interface TooltipEntry {
  dataKey?: string | number;
  value?: number;
  color?: string;
}

function CostTooltip({
  active,
  payload,
  label,
  series,
  currency,
  monthly,
}: {
  active?: boolean;
  payload?: TooltipEntry[];
  label?: string;
  series: ColoredSeries[];
  currency: string;
  monthly: boolean;
}) {
  if (!active || !payload?.length || !label) return null;
  const labels = new Map(series.map((s) => [s.key, s]));
  const entries = payload
    .filter((entry) => (entry.value ?? 0) !== 0)
    .sort((a, b) => (b.value ?? 0) - (a.value ?? 0));
  const total = entries.reduce((sum, entry) => sum + (entry.value ?? 0), 0);

  return (
    <div className="min-w-48 rounded-surface border border-divider bg-paper p-2 text-caption shadow-md">
      <div className="mb-1 flex justify-between gap-4 font-semibold text-fg">
        <span>{formatPeriod(label, monthly, true)}</span>
        <span>{formatCurrency(total, currency)}</span>
      </div>
      {isOpenPeriod(label, monthly) && (
        <div className="mb-1 text-fg-muted">
          {monthly ? "Month in progress" : "Day in progress"}, not final
        </div>
      )}
      {entries.slice(0, 12).map((entry) => {
        const item = labels.get(String(entry.dataKey));
        return (
          <div
            key={String(entry.dataKey)}
            className="flex items-center justify-between gap-4 text-fg-muted"
          >
            <span className="flex min-w-0 items-center gap-1.5">
              <span
                aria-hidden
                className="inline-block size-2 shrink-0 rounded-sm"
                style={{ backgroundColor: item?.color }}
              />
              <span className="max-w-48 truncate">{item?.label}</span>
            </span>
            <span className="text-fg tabular-nums">
              {formatCurrency(entry.value ?? 0, currency)}
            </span>
          </div>
        );
      })}
    </div>
  );
}

export function CostStackedBarChart({
  report,
  height = 320,
}: {
  report: CostReport;
  height?: number;
}) {
  const series = useColoredSeries(report);
  const currency = report.currencies[0] ?? "USD";
  const monthly = report.granularity === "MONTHLY";

  const data = useMemo(
    () =>
      report.periods.map((period, index) => {
        const row: Record<string, number | string> = { period };
        for (const item of report.series) {
          row[item.key] = item.points[index]?.amount ?? 0;
        }
        return row;
      }),
    [report],
  );

  return (
    <div className="flex flex-col gap-3">
      <div style={{ height }} className="w-full">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={data}
            margin={{ top: 8, right: 8, left: 8, bottom: 0 }}
          >
            <CartesianGrid
              vertical={false}
              stroke="var(--ik-divider)"
              strokeDasharray="2 4"
            />
            <XAxis
              dataKey="period"
              tickFormatter={(value: string) => formatPeriod(value, monthly)}
              tick={AXIS_TICK}
              tickLine={false}
              axisLine={{ stroke: "var(--ik-divider)" }}
              minTickGap={16}
            />
            <YAxis
              tickFormatter={(value: number) =>
                formatCurrency(value, currency, true)
              }
              tick={AXIS_TICK}
              tickLine={false}
              axisLine={false}
              width={64}
            />
            <Tooltip
              cursor={{ fill: "var(--ik-hover)" }}
              content={
                <CostTooltip
                  series={series}
                  currency={currency}
                  monthly={monthly}
                />
              }
            />
            {series.map((item) => (
              <Bar
                key={item.key}
                dataKey={item.key}
                name={item.label}
                stackId="cost"
                fill={item.color}
                maxBarSize={48}
                isAnimationActive={false}
                shape={(props: BarShapeProps) => (
                  <Rectangle
                    {...props}
                    fillOpacity={
                      isOpenPeriod(String(props.payload?.period), monthly)
                        ? 0.45
                        : 1
                    }
                  />
                )}
              />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </div>
      <ChartLegend series={series} />
    </div>
  );
}

export function CostDonutChart({
  report,
  height = 240,
}: {
  report: CostReport;
  height?: number;
}) {
  const series = useColoredSeries(report).filter((item) => item.total > 0);
  const currency = report.currencies[0] ?? "USD";
  const total = series.reduce((sum, item) => sum + item.total, 0);

  return (
    <div className="flex flex-col gap-3">
      <div style={{ height }} className="relative w-full">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={series}
              dataKey="total"
              nameKey="label"
              innerRadius="62%"
              outerRadius="92%"
              stroke="var(--ik-paper)"
              strokeWidth={2}
              isAnimationActive={false}
            >
              {series.map((item) => (
                <Cell key={item.key} fill={item.color} />
              ))}
            </Pie>
            <Tooltip
              content={({ active, payload }) => {
                const entry = payload?.[0]?.payload as
                  ColoredSeries | undefined;
                if (!active || !entry) return null;
                const share = total ? (entry.total / total) * 100 : 0;
                return (
                  <div className="rounded-surface border border-divider bg-paper p-2 text-caption shadow-md">
                    <div className="font-semibold text-fg">{entry.label}</div>
                    <div className="text-fg-muted">
                      {formatCurrency(entry.total, currency)} ·{" "}
                      {share.toFixed(1)}%
                    </div>
                  </div>
                );
              }}
            />
          </PieChart>
        </ResponsiveContainer>
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-caption text-fg-muted">Total</span>
          <span className="text-body1 font-semibold text-fg tabular-nums">
            {formatCurrency(total, currency, true)}
          </span>
        </div>
      </div>
    </div>
  );
}

export function Sparkline({
  values,
  color,
  width = 120,
  height = 28,
}: {
  values: number[];
  color: string;
  width?: number;
  height?: number;
}) {
  const data = values.map((value, index) => ({ index, value }));
  return (
    <LineChart width={width} height={height} data={data}>
      <YAxis hide domain={["dataMin", "dataMax"]} />
      <Line
        type="monotone"
        dataKey="value"
        stroke={color}
        strokeWidth={2}
        dot={false}
        isAnimationActive={false}
      />
    </LineChart>
  );
}
