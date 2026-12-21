import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { useSearchParams } from "react-router";

import { useLocalStorage } from "../../common/context/UIStateContext";
import { GROUP_BY_OPTIONS, lastCompleteDate } from "../constants";
import { CostGranularity } from "../types";

export type RangePreset = "mtd" | "3m" | "6m" | "12m" | "ytd";
export type RangeChoice = RangePreset | "custom";

export const RANGE_OPTIONS: { value: RangeChoice; label: string }[] = [
  { value: "mtd", label: "This month" },
  { value: "3m", label: "Last 3 months" },
  { value: "6m", label: "Last 6 months" },
  { value: "12m", label: "Last 12 months" },
  { value: "ytd", label: "Year to date" },
  { value: "custom", label: "Custom" },
];

export const MONTH_PATTERN = /^\d{4}-(0[1-9]|1[0-2])$/;

export function monthValue(date: Date): string {
  return isoDate(date).slice(0, 7);
}

/** Inclusive range from two "YYYY-MM" values; the end is capped at today. */
function monthsRange(
  from: string,
  to: string,
  today = new Date(),
): [string, string] {
  const [start, end] = from <= to ? [from, to] : [to, from];
  const [year, month] = end.split("-").map(Number);
  const lastDay = isoDate(new Date(year, month, 0));
  const todayIso = isoDate(today);
  return [`${start}-01`, lastDay < todayIso ? lastDay : todayIso];
}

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

export const FILTER_PARAMS = [
  "providers",
  "costSourceIds",
  "accountIds",
  "services",
] as const;
export type FilterParam = (typeof FILTER_PARAMS)[number];

const VIEW_PARAMS = [
  "range",
  "from",
  "to",
  "groupBy",
  "granularity",
  "complete",
  ...FILTER_PARAMS,
];
const SAVED_VIEW_KEY = "finops_cost_view";

const VIEW_DEFAULTS: Record<string, string> = {
  range: "3m",
  groupBy: "SERVICE",
  granularity: "MONTHLY",
};

/**
 * The report controls of a search string, in a stable order and without
 * values that match the defaults, so equal views serialize equally.
 */
function serializeView(params: URLSearchParams): string {
  const view = new URLSearchParams();
  const isCustom = params.get("range") === "custom";
  for (const name of VIEW_PARAMS) {
    if ((name === "from" || name === "to") && !isCustom) continue;
    [...params.getAll(name)]
      .filter((value) => value !== VIEW_DEFAULTS[name])
      .sort()
      .forEach((value) => view.append(name, value));
  }
  return view.toString();
}

/** The report controls, kept in the URL so a view can be shared. */
export function useCostFilters() {
  const [searchParams, setSearchParams] = useSearchParams();
  const { get, setKey } = useLocalStorage<any>();
  const [savedView, setSavedView] = useState<string>(
    () => (get(SAVED_VIEW_KEY)?.view as string | undefined) ?? "",
  );
  const currentView = serializeView(searchParams);
  const hasSavedView = savedView !== "";
  const isSavedView = hasSavedView && currentView === savedView;
  // with no saved view, the defaults (an empty view) are what the page opens with
  const hasUnsavedView = currentView !== savedView;

  const applyView = useCallback(
    (view: string) => {
      const saved = new URLSearchParams(view);
      setSearchParams(
        (params) => {
          const next = new URLSearchParams(params);
          VIEW_PARAMS.forEach((name) => next.delete(name));
          saved.forEach((value, name) => next.append(name, value));
          return next;
        },
        { replace: true },
      );
    },
    [setSearchParams],
  );

  // A page opened without any report controls starts from the saved view.
  const appliedInitialRef = useRef(false);
  useEffect(() => {
    if (appliedInitialRef.current) return;
    appliedInitialRef.current = true;
    if (savedView && currentView === "") applyView(savedView);
  }, [savedView, currentView, applyView]);

  const saveView = useCallback(() => {
    setSavedView(currentView);
    setKey(SAVED_VIEW_KEY, { view: currentView });
  }, [currentView, setKey]);

  const clearSavedView = useCallback(() => {
    setSavedView("");
    setKey(SAVED_VIEW_KEY, { view: "" });
  }, [setKey]);

  const restoreView = useCallback(
    () => applyView(savedView),
    [applyView, savedView],
  );

  // the URL can be edited by hand: unknown values fall back to the defaults
  const preset = oneOf<RangeChoice>(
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
  const [dateFrom, rangeTo] = useMemo(() => {
    if (preset === "custom") {
      const now = monthValue(new Date());
      const from = searchParams.get("from");
      const to = searchParams.get("to");
      return monthsRange(
        from && MONTH_PATTERN.test(from) ? from : now,
        to && MONTH_PATTERN.test(to) ? to : now,
      );
    }
    return rangeFor(preset);
  }, [preset, searchParams]);
  // the open day or month is cut off, unless nothing would be left
  const lastComplete = lastCompleteDate(granularity === "MONTHLY");
  const hasOpenPeriod = rangeTo > lastComplete;
  const canExcludeOpen = hasOpenPeriod && lastComplete >= dateFrom;
  const excludeOpen = searchParams.get("complete") === "1" && canExcludeOpen;
  const dateTo = excludeOpen ? lastComplete : rangeTo;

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

  // switching to custom months starts from the months of the range shown now
  const selectPreset = (value: string) => {
    if (value !== "custom") {
      updateParam("range", value);
      return;
    }
    setSearchParams(
      (params) => {
        const next = new URLSearchParams(params);
        next.set("range", "custom");
        next.set("from", dateFrom.slice(0, 7));
        next.set("to", rangeTo.slice(0, 7));
        return next;
      },
      { replace: true },
    );
  };

  return {
    preset,
    groupBy,
    granularity,
    filters,
    hasFilters: FILTER_PARAMS.some((param) => filters[param].length > 0),
    dateFrom,
    rangeTo,
    dateTo,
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
  };
}

export type CostFiltersState = ReturnType<typeof useCostFilters>;
