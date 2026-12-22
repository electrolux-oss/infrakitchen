import { type ReactNode, useEffect, useRef, useState } from "react";

import { SavedViewToggle } from "../../common/components/filter_panel/SavedViewToggle";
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
import {
  GROUP_BY_OPTIONS,
  ProviderIcon,
  parseServiceKey,
  providerName,
  serviceKey,
} from "../constants";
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

const SEARCH_MIN_OPTIONS = 6;

function MenuSearch({
  value,
  onChange,
}: {
  value: string;
  onChange: (value: string) => void;
}) {
  const ref = useRef<HTMLInputElement>(null);
  // the menu moves focus to its first item after mounting; take it back
  useEffect(() => {
    const frame = requestAnimationFrame(() => ref.current?.focus());
    return () => cancelAnimationFrame(frame);
  }, []);
  return (
    <input
      ref={ref}
      type="search"
      value={value}
      placeholder="Search…"
      aria-label="Search options"
      className="mt-1 h-8 w-full rounded-md border border-divider bg-transparent px-2 text-body2 outline-none focus:border-grey-800"
      onChange={(event) => onChange(event.target.value)}
      onKeyDown={(event) => {
        // keep the space bar and typing out of the menu's item handling
        if (!["ArrowDown", "Escape", "Tab"].includes(event.key)) {
          event.stopPropagation();
        }
      }}
    />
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
  options: { value: string; label: string; icon?: ReactNode }[];
  onChange: (value: string[]) => void;
}) {
  const [search, setSearch] = useState("");
  if (!options.length) return null;
  const query = search.trim().toLowerCase();
  const visible = query
    ? options.filter((option) => option.label.toLowerCase().includes(query))
    : options;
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
      onClose={() => setSearch("")}
      value={ticked}
      onChange={(event) => emit(event.target.value as string[])}
      renderValue={(selected) =>
        isAll
          ? `All ${label.toLowerCase()}`
          : selected.length === 1
            ? (() => {
                const option = options.find((o) => o.value === selected[0]);
                return (
                  <span className="flex min-w-0 items-center gap-2">
                    {option?.icon}
                    <span className="truncate">
                      {option?.label ?? selected[0]}
                    </span>
                  </span>
                );
              })()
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
        {options.length >= SEARCH_MIN_OPTIONS ? (
          <MenuSearch value={search} onChange={setSearch} />
        ) : null}
      </li>
      {visible.length === 0 ? (
        <li role="none" className="px-3 py-2 text-caption text-fg-muted">
          No matches
        </li>
      ) : null}
      {visible.map((option) => (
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
          {option.icon ? (
            <span className="mr-2 flex">{option.icon}</span>
          ) : null}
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
    hasSavedView,
    isSavedView,
    hasUnsavedView,
    saveView,
    clearSavedView,
    restoreView,
  } = state;

  // Each filter only offers what fits the others' selections, through the
  // providers those selections imply.
  type FilterKey = "providers" | "costSourceIds" | "accountIds" | "services";
  const providerOf = (key: FilterKey, value: string): string | undefined => {
    if (key === "providers") return value;
    if (key === "services") return parseServiceKey(value).provider;
    const list =
      key === "costSourceIds" ? options?.costSources : options?.accounts;
    return list?.find((item) => item.id === value)?.provider;
  };
  const allowedProviders = (
    selection: Record<FilterKey, string[]>,
    skip: FilterKey,
  ): Set<string> | null => {
    let allowed = null as Set<string> | null;
    for (const key of Object.keys(selection) as FilterKey[]) {
      if (key === skip || selection[key].length === 0) continue;
      const implied = new Set(
        selection[key].flatMap((value) => providerOf(key, value) ?? []),
      );
      allowed = allowed
        ? new Set([...allowed].filter((provider) => implied.has(provider)))
        : implied;
    }
    return allowed;
  };
  const fits = (allowed: Set<string> | null, provider: string) =>
    allowed === null || allowed.has(provider);
  const providerOptions = (options?.providers ?? []).filter((provider) =>
    fits(allowedProviders(filters, "providers"), provider),
  );
  const sources = (options?.costSources ?? []).filter((s) =>
    fits(allowedProviders(filters, "costSourceIds"), s.provider),
  );
  const accounts = (options?.accounts ?? []).filter((a) =>
    fits(allowedProviders(filters, "accountIds"), a.provider),
  );
  const services = (options?.services ?? []).filter((s) =>
    fits(allowedProviders(filters, "services"), s.provider),
  );

  const change = (key: FilterKey, value: string[]) => {
    updateParam(key, value);
    const next = { ...filters, [key]: value };
    // drop selections of the other filters that no longer fit
    for (const other of ["costSourceIds", "accountIds", "services"] as const) {
      if (other === key) continue;
      const allowed = allowedProviders(next, other);
      const kept = next[other].filter((item) => {
        const provider = providerOf(other, item);
        return provider === undefined || fits(allowed, provider);
      });
      if (kept.length !== next[other].length) updateParam(other, kept);
    }
  };

  const savedViewActions = (
    <div className="ml-auto">
      <SavedViewToggle
        hasSaved={hasSavedView}
        isSaved={isSavedView}
        hasUnsaved={hasUnsavedView}
        onSave={saveView}
        onUnsave={clearSavedView}
        onRestore={restoreView}
      />
    </div>
  );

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
        <div className="flex w-full flex-wrap items-center gap-x-3 gap-y-2">
          <MultiFilter
            label="Providers"
            value={filters.providers}
            options={providerOptions.map((p) => ({
              value: p,
              label: providerName(p),
              icon: <ProviderIcon slug={p} />,
            }))}
            onChange={(value) => change("providers", value)}
          />
          <MultiFilter
            label="Sources"
            value={filters.costSourceIds}
            options={sources.map((s) => ({
              value: s.id,
              label: s.name,
              icon: <ProviderIcon slug={s.provider} />,
            }))}
            onChange={(value) => change("costSourceIds", value)}
          />
          <MultiFilter
            label="Accounts"
            value={filters.accountIds}
            options={accounts.map((a) => ({
              value: a.id,
              label: a.name === a.id ? a.id : `${a.name} (${a.id})`,
              icon: <ProviderIcon slug={a.provider} />,
            }))}
            onChange={(value) => change("accountIds", value)}
          />
          <MultiFilter
            label="Services"
            value={filters.services}
            options={services.map((s) => ({
              value: serviceKey(s.provider, s.service),
              label: s.service,
              icon: <ProviderIcon slug={s.provider} />,
            }))}
            onChange={(value) => change("services", value)}
          />
          {hasFilters ? (
            <Button variant="text" size="small" onClick={clearFilters}>
              Clear filters
            </Button>
          ) : null}
          {loading ? <Spinner size={20} /> : null}
          {savedViewActions}
        </div>
      </FilterField>
    </>
  );
}
