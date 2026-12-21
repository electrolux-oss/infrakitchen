import { useEffect, useMemo, useRef, useState } from "react";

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
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import {
  formatCurrency,
  formatPeriod,
  isOpenPeriod,
  ProviderIcon,
  seriesColor,
} from "../constants";
import { CostAnnotation, CostGroupBy, CostReport } from "../types";

// distinct from the series palette, readable on light and dark themes
const ANNOTATION_COLOR = "#c026d3";

const AXIS_TICK = { fill: "var(--ik-fg-muted)", fontSize: 12 };

interface ColoredSeries {
  key: string;
  label: string;
  color: string;
  total: number;
  provider: string | null;
}

export function useColoredSeries(report: CostReport | null): ColoredSeries[] {
  return useMemo(
    () =>
      (report?.series ?? []).map((series, index) => ({
        key: series.key,
        label: series.label,
        total: series.total,
        provider: series.provider,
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
          <ProviderIcon slug={item.provider} />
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
              <ProviderIcon slug={item?.provider} />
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
  annotations = [],
  height = 320,
}: {
  report: CostReport;
  /** Shown as markers on the periods they fall in. */
  annotations?: CostAnnotation[];
  height?: number;
}) {
  const series = useColoredSeries(report);
  const chartRef = useRef<HTMLDivElement>(null);
  const [hovered, setHovered] = useState<{
    period: string;
    x: number;
    y: number;
  } | null>(null);
  const currency = report.currencies[0] ?? "USD";
  const monthly = report.granularity === "MONTHLY";

  const annotationsByPeriod = useMemo(() => {
    const periods = new Set(report.periods);
    const grouped = new Map<string, CostAnnotation[]>();
    for (const note of annotations) {
      const period = monthly
        ? `${note.annotationDate.slice(0, 7)}-01`
        : note.annotationDate;
      if (!periods.has(period)) continue;
      grouped.set(period, [...(grouped.get(period) ?? []), note]);
    }
    return grouped;
  }, [annotations, report.periods, monthly]);
  // closing is delayed so the pointer can move onto the card to select text
  const closeTimerRef = useRef<number | undefined>(undefined);
  const cancelClose = () => window.clearTimeout(closeTimerRef.current);
  const scheduleClose = () => {
    cancelClose();
    closeTimerRef.current = window.setTimeout(() => setHovered(null), 200);
  };
  useEffect(() => cancelClose, []);
  const hoveredNotes = hovered ? annotationsByPeriod.get(hovered.period) : null;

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
      <div ref={chartRef} style={{ height }} className="relative w-full">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={data}
            margin={{
              top: annotationsByPeriod.size > 0 ? 24 : 8,
              right: 8,
              left: 8,
              bottom: 0,
            }}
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
            {[...annotationsByPeriod.entries()].map(([period, notes]) => (
              <ReferenceLine
                key={period}
                x={period}
                stroke={ANNOTATION_COLOR}
                strokeDasharray="4 3"
                ifOverflow="extendDomain"
                label={({
                  viewBox,
                }: {
                  viewBox?: { x?: number; y?: number };
                }) => (
                  <g
                    className="cursor-help"
                    onMouseEnter={(event) => {
                      cancelClose();
                      const box = event.currentTarget.getBoundingClientRect();
                      const container =
                        chartRef.current?.getBoundingClientRect();
                      if (!container) return;
                      setHovered({
                        period,
                        x: box.left + box.width / 2 - container.left,
                        y: box.bottom - container.top,
                      });
                    }}
                    onMouseLeave={scheduleClose}
                  >
                    <circle
                      cx={viewBox?.x ?? 0}
                      cy={(viewBox?.y ?? 0) - 10}
                      r={12}
                      fill="transparent"
                    />
                    <circle
                      cx={viewBox?.x ?? 0}
                      cy={(viewBox?.y ?? 0) - 10}
                      r={notes.length > 1 ? 8 : 5}
                      fill={ANNOTATION_COLOR}
                      stroke="var(--ik-paper)"
                      strokeWidth={2}
                    />
                    {notes.length > 1 && (
                      <text
                        x={viewBox?.x ?? 0}
                        y={(viewBox?.y ?? 0) - 10}
                        textAnchor="middle"
                        dominantBaseline="central"
                        fontSize={10}
                        fill="#ffffff"
                      >
                        {notes.length}
                      </text>
                    )}
                  </g>
                )}
              />
            ))}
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
        {hoveredNotes && hovered ? (
          <div
            className="absolute z-10 max-w-72 min-w-48 -translate-x-1/2 cursor-text rounded-surface border border-divider bg-paper p-2 text-caption shadow-md select-text"
            style={{ left: hovered.x, top: hovered.y + 4 }}
            onMouseEnter={cancelClose}
            onMouseLeave={scheduleClose}
          >
            {hoveredNotes.map((note) => (
              <div key={note.id} className="[&:not(:first-child)]:mt-2">
                <div className="flex justify-between gap-4 font-semibold text-fg">
                  <span>{note.title}</span>
                  <span className="shrink-0 font-normal text-fg-muted">
                    {formatPeriod(note.annotationDate, false, true)}
                  </span>
                </div>
                {note.description ? (
                  <div className="whitespace-pre-wrap text-fg-muted">
                    {note.description}
                  </div>
                ) : null}
              </div>
            ))}
          </div>
        ) : null}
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
                    <div className="flex items-center gap-1.5 font-semibold text-fg">
                      <ProviderIcon slug={entry.provider} />
                      {entry.label}
                    </div>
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
  maxWidth = 240,
  height = 28,
}: {
  values: number[];
  color: string;
  maxWidth?: number;
  height?: number;
}) {
  const data = values.map((value, index) => ({ index, value }));
  return (
    <div style={{ height, maxWidth, minWidth: 80 }} className="w-full">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data}>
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
      </ResponsiveContainer>
    </div>
  );
}
