import { useEffect, useState } from "react";

import { useConfig } from "../../common";
import { CommonDialog } from "../../common/components/dialogs";
import { notify, notifyError } from "../../common/hooks/useNotification";
import { Button, MenuItem, TextField } from "../../ui";
import { COST_PROVIDERS, ProviderLabel, providerName } from "../constants";
import { CREATE_BUDGET_MUTATION, UPDATE_BUDGET_MUTATION } from "../graphql";
import { Budget, BudgetScope, CostSource } from "../types";

interface BudgetForm {
  name: string;
  year: number;
  scopeType: BudgetScope;
  scopeValue: string;
  amount: string;
}

export function BudgetDialog({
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
                  <ProviderLabel slug={provider.slug} />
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
