import { type ReactNode } from "react";

import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { PermissionWrapper } from "../../common";
import { deleteIconButtonClass } from "../../common/components/buttons/deleteIconButtonClass";
import {
  HeroCheckCircleIcon,
  HeroExclamationCircleIcon,
  HeroExclamationTriangleIcon,
  HeroPencilSquareIcon,
  HeroTrashIcon,
} from "../../icons";
import { Card, CardHeader, IconButton, Tooltip as UiTooltip } from "../../ui";
import { cn } from "../../utils/cn";
import { formatCurrency, formatPeriod, providerName } from "../constants";
import { Budget, BudgetHealth, CostSource } from "../types";

const HEALTH: Record<
  BudgetHealth,
  { label: string; className: string; icon: ReactNode }
> = {
  healthy: {
    label: "On track",
    className: "text-success",
    icon: <HeroCheckCircleIcon />,
  },
  warning: {
    label: "At risk",
    className: "text-warning",
    icon: <HeroExclamationTriangleIcon />,
  },
  critical: {
    label: "Over budget pace",
    className: "text-error",
    icon: <HeroExclamationCircleIcon />,
  },
};

const AXIS_TICK = { fill: "var(--ik-fg-muted)", fontSize: 12 };

export function scopeLabel(budget: Budget, sources: CostSource[]): string {
  switch (budget.scopeType) {
    case "provider":
      return providerName(budget.scopeValue);
    case "cost_source":
      return (
        sources.find((s) => s.id === budget.scopeValue)?.integration?.name ??
        "Cost source"
      );
    default:
      return "All costs";
  }
}

export function BudgetCard({
  budget,
  sources,
  onEdit,
  onDelete,
}: {
  budget: Budget;
  sources: CostSource[];
  onEdit: () => void;
  onDelete: () => void;
}) {
  const analytics = budget.analytics;
  if (!analytics) return null;
  const health = HEALTH[analytics.health];
  const currency = budget.currency;

  return (
    <Card className="flex min-w-0 flex-col gap-3">
      <CardHeader
        title={budget.name}
        subheader={`${scopeLabel(budget, sources)} · ${formatCurrency(budget.amount, currency)} in ${budget.year}`}
        action={
          <PermissionWrapper
            requiredPermission="api:cost"
            permissionAction="write"
          >
            <div className="flex gap-1">
              <UiTooltip title="Edit">
                <IconButton size="small" aria-label="Edit" onClick={onEdit}>
                  <HeroPencilSquareIcon fontSize="small" />
                </IconButton>
              </UiTooltip>
              <UiTooltip title="Delete">
                <IconButton
                  size="small"
                  className={deleteIconButtonClass}
                  aria-label="Delete"
                  onClick={onDelete}
                >
                  <HeroTrashIcon fontSize="small" />
                </IconButton>
              </UiTooltip>
            </div>
          </PermissionWrapper>
        }
      />
      <div
        className={cn("flex items-center gap-1.5 text-body2", health.className)}
      >
        <span className="inline-flex text-[1.1em]">{health.icon}</span>
        <span className="font-semibold">{health.label}</span>
        <span className="text-fg-muted">
          · {analytics.utilization.toFixed(1)}% spent,{" "}
          {analytics.expectedUtilization.toFixed(1)}% of the year elapsed
        </span>
      </div>
      <div
        className="relative h-2 w-full overflow-hidden rounded-full bg-hover"
        role="meter"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={analytics.utilization}
        aria-label="Budget spent"
      >
        <div
          className={cn(
            "h-full rounded-full",
            analytics.health === "healthy"
              ? "bg-success"
              : analytics.health === "warning"
                ? "bg-warning"
                : "bg-error",
          )}
          style={{ width: `${Math.min(analytics.utilization, 100)}%` }}
        />
        <div
          className="absolute top-0 h-full w-0.5 bg-fg"
          style={{ left: `${Math.min(analytics.expectedUtilization, 100)}%` }}
          title="Expected by today"
        />
      </div>
      <dl className="m-0 grid grid-cols-2 gap-x-4 gap-y-2 text-body2 sm:grid-cols-4">
        {[
          ["Spent", analytics.yearToDate],
          ["Remaining", analytics.remaining],
          ["Monthly run rate", analytics.monthlyRunRate],
          ["Projected for the year", analytics.projectedAnnual],
        ].map(([label, value]) => (
          <div key={label as string} className="flex flex-col">
            <dt className="text-caption text-fg-muted">{label}</dt>
            <dd className="m-0 font-semibold tabular-nums">
              {formatCurrency(value as number, currency)}
            </dd>
          </div>
        ))}
      </dl>
      <div className="h-48 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart
            data={analytics.monthly}
            margin={{ top: 8, right: 8, left: 8, bottom: 0 }}
          >
            <CartesianGrid
              vertical={false}
              stroke="var(--ik-divider)"
              strokeDasharray="2 4"
            />
            <XAxis
              dataKey="month"
              tickFormatter={(value: string) => formatPeriod(value, true)}
              tick={AXIS_TICK}
              tickLine={false}
              axisLine={{ stroke: "var(--ik-divider)" }}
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
              content={({ active, payload, label }) => {
                if (!active || !payload?.length) return null;
                const row = payload[0].payload as {
                  actual: number;
                  budget: number;
                };
                return (
                  <div className="rounded-surface border border-divider bg-paper p-2 text-caption shadow-md">
                    <div className="font-semibold text-fg">
                      {formatPeriod(String(label), true)}
                    </div>
                    <div className="text-fg-muted">
                      Actual: {formatCurrency(row.actual, currency)}
                    </div>
                    <div className="text-fg-muted">
                      Monthly budget: {formatCurrency(row.budget, currency)}
                    </div>
                  </div>
                );
              }}
            />
            <Bar
              dataKey="actual"
              name="Actual"
              fill="var(--ik-chart-1)"
              maxBarSize={32}
              isAnimationActive={false}
            />
            <Line
              dataKey="budget"
              name="Monthly budget"
              stroke="var(--ik-fg-muted)"
              strokeWidth={2}
              strokeDasharray="4 4"
              dot={false}
              isAnimationActive={false}
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </Card>
  );
}
