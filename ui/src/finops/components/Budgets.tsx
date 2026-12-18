import { useCallback, useEffect, useState } from "react";

import { PermissionWrapper, useConfig } from "../../common";
import { CommonDialog } from "../../common/components/dialogs";
import { notify, notifyError } from "../../common/hooks/useNotification";
import { HeroPlusCircleIcon } from "../../icons";
import { Button, Card, MenuItem, Select, Spinner } from "../../ui";
import {
  COST_BUDGET_YEARS_QUERY,
  COST_BUDGETS_QUERY,
  COST_SOURCES_QUERY,
  DELETE_BUDGET_MUTATION,
} from "../graphql";
import { Budget, CostSource } from "../types";

import { BudgetCard } from "./BudgetCard";
import { BudgetDialog } from "./BudgetDialog";

export function Budgets() {
  const { ikApi } = useConfig();
  const currentYear = new Date().getFullYear();
  const [year, setYear] = useState(currentYear);
  const [budgets, setBudgets] = useState<Budget[]>([]);
  const [budgetYears, setBudgetYears] = useState<number[]>([]);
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
      const years = await ikApi.graphqlRequest<{ costBudgetYears: number[] }>(
        COST_BUDGET_YEARS_QUERY,
      );
      setBudgetYears(years.costBudgetYears);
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
            {[...new Set([currentYear + 1, currentYear, year, ...budgetYears])]
              .sort((a, b) => b - a)
              .map((option) => (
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
            This permanently deletes the budget{" "}
            <strong>{deleting?.name}</strong>. Your cost data is not affected.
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
