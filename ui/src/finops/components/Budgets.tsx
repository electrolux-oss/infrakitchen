import { type ReactNode, useCallback, useEffect, useState } from "react";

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

import { PermissionWrapper, useConfig } from "../../common";
import { CommonDialog } from "../../common/components/dialogs";
import { notify, notifyError } from "../../common/hooks/useNotification";
import {
  HeroCheckCircleIcon,
  HeroExclamationCircleIcon,
  HeroExclamationTriangleIcon,
  HeroPlusCircleIcon,
} from "../../icons";
import {
  Button,
  Card,
  CardHeader,
  MenuItem,
  Select,
  Spinner,
  TextField,
} from "../../ui";
import { cn } from "../../utils/cn";
import {
  COST_PROVIDERS,
  formatCurrency,
  formatPeriod,
  providerName,
} from "../constants";
import {
  COST_BUDGETS_QUERY,
  COST_SOURCES_QUERY,
  CREATE_BUDGET_MUTATION,
  DELETE_BUDGET_MUTATION,
  UPDATE_BUDGET_MUTATION,
} from "../graphql";
import { Budget, BudgetHealth, BudgetScope, CostSource } from "../types";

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

function scopeLabel(budget: Budget, sources: CostSource[]): string {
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

function BudgetCard({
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
              <Button size="small" variant="text" onClick={onEdit}>
                Edit
              </Button>
              <Button size="small" variant="text" onClick={onDelete}>
                Delete
              </Button>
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
              radius={[4, 4, 0, 0]}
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
      <ul className="m-0 flex list-none gap-4 p-0 text-caption text-fg-muted">
        <li className="flex items-center gap-1.5">
          <span
            aria-hidden
            className="inline-block size-2.5 rounded-sm"
            style={{ backgroundColor: "var(--ik-chart-1)" }}
          />
          Actual
        </li>
        <li className="flex items-center gap-1.5">
          <span
            aria-hidden
            className="inline-block w-3 border-t-2 border-dashed border-fg-muted"
          />
          Monthly budget
        </li>
      </ul>
    </Card>
  );
}

interface BudgetForm {
  name: string;
  year: number;
  scopeType: BudgetScope;
  scopeValue: string;
  amount: string;
}

function BudgetDialog({
  open,
  budget,
  year,
  sources,
  onClose,
  onSaved,
}: {
  open: boolean;
  budget: Budget | null;
  year: number;
  sources: CostSource[];
  onClose: () => void;
  onSaved: () => void;
}) {
  const { ikApi } = useConfig();
  const [form, setForm] = useState<BudgetForm>({
    name: "",
    year,
    scopeType: "all",
    scopeValue: "",
    amount: "",
  });
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!open) return;
    setForm({
      name: budget?.name ?? "",
      year: budget?.year ?? year,
      scopeType: budget?.scopeType ?? "all",
      scopeValue: budget?.scopeValue ?? "",
      amount: budget ? String(budget.amount) : "",
    });
  }, [open, budget, year]);

  const set = (patch: Partial<BudgetForm>) =>
    setForm((current) => ({ ...current, ...patch }));

  const save = async () => {
    setSaving(true);
    try {
      const input = {
        name: form.name,
        year: Number(form.year),
        scopeType: form.scopeType,
        scopeValue: form.scopeType === "all" ? "" : form.scopeValue,
        amount: Number(form.amount),
      };
      if (budget) {
        await ikApi.graphqlRequest(UPDATE_BUDGET_MUTATION, {
          id: budget.id,
          input,
        });
      } else {
        await ikApi.graphqlRequest(CREATE_BUDGET_MUTATION, { input });
      }
      notify(budget ? "Budget updated" : "Budget created", "success");
      onSaved();
    } catch (error) {
      notifyError(error);
    } finally {
      setSaving(false);
    }
  };

  const valid =
    form.name.trim() !== "" &&
    Number(form.amount) > 0 &&
    (form.scopeType === "all" || form.scopeValue !== "");

  return (
    <CommonDialog
      open={open}
      onClose={onClose}
      title={budget ? "Edit budget" : "New budget"}
      content={
        <div className="flex flex-col gap-4 pt-2">
          <TextField
            label="Name"
            size="small"
            required
            value={form.name}
            onChange={(event) => set({ name: event.target.value })}
          />
          <div className="flex gap-4">
            <TextField
              label="Year"
              size="small"
              type="number"
              className="w-32"
              value={form.year}
              onChange={(event) => set({ year: Number(event.target.value) })}
            />
            <TextField
              label="Annual amount (USD)"
              size="small"
              type="number"
              required
              className="flex-1"
              value={form.amount}
              onChange={(event) => set({ amount: event.target.value })}
              inputProps={{ min: 0, step: "0.01" }}
            />
          </div>
          <TextField
            select
            label="Applies to"
            size="small"
            value={form.scopeType}
            onChange={(event) =>
              set({
                scopeType: event.target.value as BudgetScope,
                scopeValue: "",
              })
            }
          >
            <MenuItem value="all">All costs</MenuItem>
            <MenuItem value="provider">One provider</MenuItem>
            <MenuItem value="cost_source">One cost source</MenuItem>
          </TextField>
          {form.scopeType === "provider" ? (
            <TextField
              select
              label="Provider"
              size="small"
              required
              value={form.scopeValue}
              onChange={(event) => set({ scopeValue: event.target.value })}
            >
              {COST_PROVIDERS.map((provider) => (
                <MenuItem key={provider.slug} value={provider.slug}>
                  {provider.name}
                </MenuItem>
              ))}
            </TextField>
          ) : null}
          {form.scopeType === "cost_source" ? (
            <TextField
              select
              label="Cost source"
              size="small"
              required
              value={form.scopeValue}
              onChange={(event) => set({ scopeValue: event.target.value })}
            >
              {sources.map((source) => (
                <MenuItem key={source.id} value={source.id}>
                  {source.integration?.name ?? source.integrationId} (
                  {providerName(source.provider)})
                </MenuItem>
              ))}
            </TextField>
          ) : null}
        </div>
      }
      actions={
        <>
          <Button onClick={onClose}>Cancel</Button>
          <Button
            variant="contained"
            onClick={save}
            loading={saving}
            disabled={!valid}
          >
            {budget ? "Save" : "Create"}
          </Button>
        </>
      }
    />
  );
}

export function Budgets() {
  const { ikApi } = useConfig();
  const currentYear = new Date().getFullYear();
  const [year, setYear] = useState(currentYear);
  const [budgets, setBudgets] = useState<Budget[]>([]);
  const [sources, setSources] = useState<CostSource[]>([]);
  const [loading, setLoading] = useState(true);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [editing, setEditing] = useState<Budget | null>(null);
  const [deleting, setDeleting] = useState<Budget | null>(null);

  const fetchBudgets = useCallback(async () => {
    setLoading(true);
    try {
      const response = await ikApi.graphqlRequest<{ costBudgets: Budget[] }>(
        COST_BUDGETS_QUERY,
        { year },
      );
      setBudgets(response.costBudgets);
    } catch (error) {
      notifyError(error);
    } finally {
      setLoading(false);
    }
  }, [ikApi, year]);

  useEffect(() => {
    fetchBudgets();
  }, [fetchBudgets]);

  useEffect(() => {
    ikApi
      .graphqlRequest<{ costSources: CostSource[] }>(COST_SOURCES_QUERY)
      .then((response) => setSources(response.costSources))
      .catch(notifyError);
  }, [ikApi]);

  const remove = async () => {
    if (!deleting) return;
    try {
      await ikApi.graphqlRequest(DELETE_BUDGET_MUTATION, { id: deleting.id });
      notify("Budget deleted", "success");
      setDeleting(null);
      await fetchBudgets();
    } catch (error) {
      notifyError(error);
    }
  };

  return (
    <div className="flex w-full flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Select<number>
            size="small"
            className="w-28"
            aria-label="Year"
            value={year}
            onChange={(event) => setYear(Number(event.target.value))}
          >
            {[
              currentYear + 1,
              currentYear,
              currentYear - 1,
              currentYear - 2,
            ].map((option) => (
              <MenuItem key={option} value={option}>
                {option}
              </MenuItem>
            ))}
          </Select>
          {loading ? <Spinner size={20} /> : null}
        </div>
        <PermissionWrapper
          requiredPermission="api:cost"
          permissionAction="write"
        >
          <Button
            variant="contained"
            startIcon={<HeroPlusCircleIcon />}
            onClick={() => {
              setEditing(null);
              setDialogOpen(true);
            }}
          >
            New budget
          </Button>
        </PermissionWrapper>
      </div>

      {!loading && budgets.length === 0 ? (
        <Card>
          <p className="m-0 text-body2 text-fg-muted">
            No budgets for {year}. A budget tracks spending against an annual
            amount and projects the cost for the rest of the year.
          </p>
        </Card>
      ) : null}

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        {budgets.map((budget) => (
          <BudgetCard
            key={budget.id}
            budget={budget}
            sources={sources}
            onEdit={() => {
              setEditing(budget);
              setDialogOpen(true);
            }}
            onDelete={() => setDeleting(budget)}
          />
        ))}
      </div>

      <BudgetDialog
        open={dialogOpen}
        budget={editing}
        year={year}
        sources={sources}
        onClose={() => setDialogOpen(false)}
        onSaved={() => {
          setDialogOpen(false);
          fetchBudgets();
        }}
      />

      <CommonDialog
        open={!!deleting}
        onClose={() => setDeleting(null)}
        title="Delete budget?"
        content={
          <p className="m-0 text-body2">
            The budget <strong>{deleting?.name}</strong> is deleted. Costs are
            not affected.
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
