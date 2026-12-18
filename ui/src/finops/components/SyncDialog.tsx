import { useState } from "react";

import { CommonDialog } from "../../common/components/dialogs";
import {
  Button,
  FormControlLabel,
  Radio,
  RadioGroup,
  TextField,
} from "../../ui";
import {
  DEFAULT_BACKFILL_MONTHS,
  FALLBACK_BACKFILL_MONTHS,
  providerName,
} from "../constants";
import { CostSource } from "../types";

const formatMonth = (date: Date) =>
  date.toLocaleDateString("en-US", { month: "long", year: "numeric" });

type SyncMode = "recent" | "full" | "custom";

const monthStart = (back: number) => {
  const now = new Date();
  return new Date(now.getFullYear(), now.getMonth() - back, 1);
};

// mirrors the server: a source never synced is always fetched in full
const syncedMonths = (source: CostSource, mode: SyncMode) =>
  mode === "full" || (mode === "recent" && !source.lastSuccessAt)
    ? (source.backfillMonths ??
      DEFAULT_BACKFILL_MONTHS[source.provider] ??
      FALLBACK_BACKFILL_MONTHS)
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

export interface SyncRequest {
  full: boolean;
  dateFrom: string | null;
  dateTo: string | null;
}

/** Asks which months to sync. Mount it for one source at a time: it starts from the defaults. */
export function SyncDialog({
  source,
  onClose,
  onSync,
}: {
  source: CostSource;
  onClose: () => void;
  onSync: (request: SyncRequest) => void;
}) {
  const [mode, setMode] = useState<SyncMode>("recent");
  const [monthFrom, setMonthFrom] = useState(() => toMonthValue(monthStart(1)));
  const [monthTo, setMonthTo] = useState(() => toMonthValue(new Date()));

  return (
    <CommonDialog
      open
      onClose={onClose}
      title={`Sync ${providerName(source.provider)} costs: ${source.integration?.name ?? ""}`}
      content={
        <div className="flex flex-col gap-3 pt-2 text-body2">
          <RadioGroup
            aria-label="sync-mode"
            name="sync-mode"
            value={mode}
            onChange={(_, value) => setMode(value as SyncMode)}
          >
            <FormControlLabel
              control={<Radio value="recent" />}
              label={`Recent: ${modeRange(source, "recent")}`}
            />
            <FormControlLabel
              control={<Radio value="full" />}
              label={`Backfill period: ${modeRange(source, "full")}`}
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
                inputProps={{ max: monthTo || undefined }}
              />
              <TextField
                label="To month"
                size="small"
                type="month"
                className="flex-1"
                value={monthTo}
                onChange={(event) => setMonthTo(event.target.value)}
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
                  Fetches <strong>{rangeLabel(monthFrom, monthTo)}</strong> and
                  replaces the stored costs for these months.
                </>
              ) : (
                "Choose a valid range of months."
              )
            ) : (
              "Replaces the stored costs for these months."
            )}
          </p>
          {mode === "recent" && !source.lastSuccessAt && (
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
      }
      actions={
        <Button
          variant="contained"
          disabled={
            mode === "custom" && (!monthFrom || !monthTo || monthFrom > monthTo)
          }
          onClick={() =>
            onSync({
              full: mode === "full",
              dateFrom: mode === "custom" ? `${monthFrom}-01` : null,
              dateTo: mode === "custom" ? `${monthTo}-01` : null,
            })
          }
        >
          Sync
        </Button>
      }
    />
  );
}
