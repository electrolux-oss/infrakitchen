import { type ReactNode } from "react";

import {
  Button,
  MenuItem,
  Select,
  Spinner,
  Switch,
  TextField,
  Tooltip,
  Checkbox,
  FormControlLabel,
} from "../../ui";
import { GROUP_BY_OPTIONS, providerName } from "../constants";
import {
  type CostFiltersState,
  MONTH_PATTERN,
  RANGE_OPTIONS,
  monthValue,
} from "../hooks/useCostFilters";
import { CostFilterOptions } from "../types";

function FilterField({
  label,
  children,
}: {
  label: string;
  children: ReactNode;
}) {
  return (
    <div className="flex flex-col gap-1">
      <span className="text-caption text-fg-muted">{label}</span>
      {children}
    </div>
  );
}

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
      className={isAll ? "w-44" : "w-44 rounded-md ring-1 ring-primary"}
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

export function CostFilterBar({
  state,
  options,
  loading,
}: {
  state: CostFiltersState;
  options: CostFilterOptions | null;
  loading: boolean;
}) {
  const {
    preset,
    groupBy,
    granularity,
    filters,
    hasFilters,
    dateFrom,
    rangeTo,
    hasOpenPeriod,
    canExcludeOpen,
    excludeOpen,
    updateParam,
    clearFilters,
    selectPreset,
  } = state;

  return (
    <>
      <div className="flex flex-wrap items-end gap-x-3 gap-y-3">
        <FilterField label="Period">
          <Select<string>
            size="small"
            className="w-40"
            aria-label="Period"
            value={preset}
            onChange={(event) => selectPreset(event.target.value)}
          >
            {RANGE_OPTIONS.map((option) => (
              <MenuItem key={option.value} value={option.value}>
                {option.label}
              </MenuItem>
            ))}
          </Select>
        </FilterField>
        {preset === "custom" ? (
          <>
            <FilterField label="From">
              <TextField
                size="small"
                type="month"
                aria-label="From month"
                className="w-40"
                value={dateFrom.slice(0, 7)}
                onChange={(event) =>
                  MONTH_PATTERN.test(event.target.value) &&
                  updateParam("from", event.target.value)
                }
                inputProps={{ max: rangeTo.slice(0, 7) }}
              />
            </FilterField>
            <FilterField label="To">
              <TextField
                size="small"
                type="month"
                aria-label="To month"
                className="w-40"
                value={rangeTo.slice(0, 7)}
                onChange={(event) =>
                  MONTH_PATTERN.test(event.target.value) &&
                  updateParam("to", event.target.value)
                }
                inputProps={{
                  min: dateFrom.slice(0, 7),
                  max: monthValue(new Date()),
                }}
              />
            </FilterField>
          </>
        ) : null}
        <FilterField label="Granularity">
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
        </FilterField>
        <FilterField label="Group by">
          <Select<string>
            size="small"
            className="w-44"
            aria-label="Group by"
            value={groupBy}
            onChange={(event) => updateParam("groupBy", event.target.value)}
          >
            {GROUP_BY_OPTIONS.map((option) => (
              <MenuItem key={option.value} value={option.value}>
                {option.label}
              </MenuItem>
            ))}
          </Select>
        </FilterField>
        <Tooltip
          title={
            canExcludeOpen
              ? ""
              : hasOpenPeriod
                ? `The selected period has no complete ${granularity === "MONTHLY" ? "month" : "day"}`
                : `The selected period ends before the current ${granularity === "MONTHLY" ? "month" : "day"}`
          }
        >
          <span className="flex h-8 items-center">
            <FormControlLabel
              className="ml-0"
              control={
                <Switch
                  checked={excludeOpen}
                  disabled={!canExcludeOpen}
                  onChange={(event) =>
                    updateParam("complete", event.target.checked ? "1" : [])
                  }
                />
              }
              label={
                granularity === "MONTHLY"
                  ? "Exclude current month"
                  : "Exclude today"
              }
            />
          </span>
        </Tooltip>
      </div>
      <FilterField label="Filters">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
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
      </FilterField>
    </>
  );
}
