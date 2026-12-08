import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { useLocation, useNavigate } from "react-router";

import {
  FilterConfig,
  FilterState,
} from "../components/filter_panel/FilterConfig";
import { useLocalStorage } from "../context/UIStateContext";

export interface UseFilterStateOptions {
  storageKey: string;
  filterConfigs: FilterConfig[];
  initialValues?: FilterState;
  syncToUrl?: boolean;
}

export interface UseFilterStateReturn {
  filterValues: FilterState;
  setFilterValue: (filterId: string, value: any) => void;
  setFilterValues: (values: FilterState) => void;
  resetFilters: () => void;
  resetFilter: (filterId: string) => void;
  hasActiveFilters: boolean;
  hasUnsavedFilters: boolean;
  saveFilters?: () => void;
  /** URL mode: a saved view exists for this page. */
  hasSavedFilters: boolean;
  /** URL mode: the current filters are the saved view. */
  isSavedView: boolean;
  /** URL mode: applies the saved view. */
  applySavedFilters?: () => void;
  /** URL mode: deletes the saved view (current filters stay). */
  clearSavedFilters?: () => void;
}

function isClauseValueEmpty(value: any): boolean {
  return (
    value === undefined ||
    value === null ||
    value === "" ||
    (Array.isArray(value) && value.length === 0)
  );
}

function isAdvancedClauseArray(value: any): boolean {
  return (
    Array.isArray(value) &&
    value.length > 0 &&
    typeof value[0] === "object" &&
    value[0] !== null &&
    "field" in value[0]
  );
}

function hasFilledAdvancedClause(value: any): boolean {
  if (!isAdvancedClauseArray(value)) {
    return false;
  }

  return value.some(
    (clause: any) => clause.field && !isClauseValueEmpty(clause.value),
  );
}

function isEmptyFilterValue(value: any): boolean {
  if (value === undefined || value === null || value === "") {
    return true;
  }

  if (!Array.isArray(value)) {
    return false;
  }

  if (value.length === 0) {
    return true;
  }

  if (!isAdvancedClauseArray(value)) {
    return false;
  }

  return !hasFilledAdvancedClause(value);
}

export function computeHasActiveFilters(filterValues: FilterState): boolean {
  return Object.values(filterValues).some((value) => {
    if (Array.isArray(value)) {
      if (value.length === 0) {
        return false;
      }

      if (isAdvancedClauseArray(value)) {
        return hasFilledAdvancedClause(value);
      }

      return true;
    }

    if (typeof value === "string") {
      return value.trim().length > 0;
    }

    return value !== null && value !== undefined;
  });
}

function serializeFilterValue(
  config: FilterConfig,
  value: any,
  params: URLSearchParams,
) {
  if (isEmptyFilterValue(value) || !Array.isArray(value)) {
    return;
  }

  const validClauses = value.filter(
    (clause: any) => clause.field && !isClauseValueEmpty(clause.value),
  );

  if (validClauses.length > 0) {
    params.set(config.id, JSON.stringify(validClauses));
  }
}

function deserializeFilterValue(
  config: FilterConfig,
  params: URLSearchParams,
): any {
  const values = params.getAll(config.id);
  if (values.length === 0) {
    return undefined;
  }

  try {
    return JSON.parse(values[0]);
  } catch {
    return undefined;
  }
}

function filtersToSearchParams(
  filterValues: FilterState,
  filterConfigs: FilterConfig[],
): URLSearchParams {
  const params = new URLSearchParams();

  filterConfigs.forEach((config) => {
    serializeFilterValue(config, filterValues[config.id], params);
  });

  return params;
}

function searchParamsToFilters(
  params: URLSearchParams,
  filterConfigs: FilterConfig[],
): FilterState {
  const filters: FilterState = {};

  filterConfigs.forEach((config) => {
    const value = deserializeFilterValue(config, params);
    if (value !== undefined) {
      filters[config.id] = value;
    }
  });

  return filters;
}

function hasAnyFilterParam(
  params: URLSearchParams,
  filterConfigs: FilterConfig[],
): boolean {
  return filterConfigs.some((config) => params.has(config.id));
}

function areFilterStatesEqual(left: FilterState, right: FilterState): boolean {
  return JSON.stringify(left) === JSON.stringify(right);
}

export function useFilterState(
  options: UseFilterStateOptions,
): UseFilterStateReturn {
  const {
    storageKey,
    filterConfigs,
    initialValues = {},
    syncToUrl = false,
  } = options;
  const {
    get,
    setKey,
    value: contextValue,
  } = useLocalStorage<Record<string, FilterState>>();
  const location = useLocation();
  const navigate = useNavigate();
  // The filter params only, so other params changing (e.g. `?peek` when the
  // preview panel opens) don't produce new filter values and refetch the list.
  const filterSearch = useMemo(() => {
    const all = new URLSearchParams(location.search);
    const own = new URLSearchParams();
    filterConfigs.forEach((config) =>
      all.getAll(config.id).forEach((value) => own.append(config.id, value)),
    );
    return own.toString();
  }, [location.search, filterConfigs]);
  const searchParams = useMemo(
    () => new URLSearchParams(filterSearch),
    [filterSearch],
  );

  // Latest location for `setSearchParams`, so it keeps one identity while the
  // URL changes (e.g. opening the preview panel).
  const locationRef = useRef(location);
  locationRef.current = location;

  // Replaces the filter params only: other params (e.g. `?peek`, the entity
  // in the preview panel) and the hash are kept.
  const setSearchParams = useCallback(
    (filterSearchParams: URLSearchParams, options?: { replace?: boolean }) => {
      const location = locationRef.current;
      const nextSearchParams = new URLSearchParams(location.search);
      filterConfigs.forEach((config) => nextSearchParams.delete(config.id));
      filterSearchParams.forEach((value, key) =>
        nextSearchParams.append(key, value),
      );
      const search = nextSearchParams.toString();

      void navigate(
        {
          pathname: location.pathname,
          search: search ? `?${search}` : "",
          hash: location.hash,
        },
        { replace: options?.replace },
      );
    },
    [filterConfigs, navigate],
  );

  const getInitialState = useCallback(() => {
    const savedState = get(storageKey);
    if (savedState && Object.keys(savedState).length > 0) {
      return savedState;
    }

    return initialValues;
  }, [storageKey, get, initialValues]);

  const [storedFilterValues, setStoredFilterValues] = useState<FilterState>(
    () => getInitialState(),
  );
  const lastStoredValueRef = useRef<FilterState>(storedFilterValues);

  // Filter saved by the user (URL mode only). Re-applied to the URL when the
  // page is opened without filter params.
  const [savedUrlFilterValues, setSavedUrlFilterValues] = useState<FilterState>(
    () => {
      const saved = get(storageKey) as FilterState | undefined;
      return saved && Object.keys(saved).length > 0 ? saved : {};
    },
  );
  const hasInteractedRef = useRef(false);
  const [optimisticUrlFilterValues, setOptimisticUrlFilterValues] =
    useState<FilterState | null>(null);

  useEffect(() => {
    if (syncToUrl) {
      return;
    }

    const stored = contextValue?.[storageKey];
    if (
      stored &&
      JSON.stringify(stored) !== JSON.stringify(lastStoredValueRef.current)
    ) {
      setStoredFilterValues(stored);
    }
  }, [contextValue, storageKey, syncToUrl]);

  useEffect(() => {
    if (syncToUrl) {
      return;
    }

    lastStoredValueRef.current = storedFilterValues;
    setKey(storageKey, storedFilterValues);
  }, [storedFilterValues, storageKey, setKey, syncToUrl]);

  const clearSavedUrlFilters = useCallback(() => {
    setSavedUrlFilterValues({});
    setKey(storageKey, {});
  }, [setKey, storageKey]);

  const derivedUrlFilterValues = useMemo(() => {
    const urlHasFilters = hasAnyFilterParam(searchParams, filterConfigs);
    if (urlHasFilters) {
      return searchParamsToFilters(searchParams, filterConfigs);
    }

    if (hasInteractedRef.current) {
      return {};
    }

    return savedUrlFilterValues;
  }, [searchParams, filterConfigs, savedUrlFilterValues]);

  // On first load without filter params, write the saved filter into the URL.
  useEffect(() => {
    if (!syncToUrl || hasInteractedRef.current) {
      return;
    }

    if (hasAnyFilterParam(searchParams, filterConfigs)) {
      return;
    }

    if (Object.keys(savedUrlFilterValues).length === 0) {
      return;
    }

    setSearchParams(
      filtersToSearchParams(savedUrlFilterValues, filterConfigs),
      { replace: true },
    );
  }, [
    searchParams,
    filterConfigs,
    savedUrlFilterValues,
    setSearchParams,
    syncToUrl,
  ]);

  useEffect(() => {
    if (!syncToUrl || optimisticUrlFilterValues === null) {
      return;
    }

    if (
      areFilterStatesEqual(optimisticUrlFilterValues, derivedUrlFilterValues)
    ) {
      setOptimisticUrlFilterValues(null);
    }
  }, [derivedUrlFilterValues, optimisticUrlFilterValues, syncToUrl]);

  const filterValues = syncToUrl
    ? (optimisticUrlFilterValues ?? derivedUrlFilterValues)
    : storedFilterValues;

  const setFilterValue = useCallback(
    (filterId: string, value: any) => {
      if (syncToUrl) {
        hasInteractedRef.current = true;

        const currentFromUrl = hasAnyFilterParam(searchParams, filterConfigs)
          ? searchParamsToFilters(searchParams, filterConfigs)
          : savedUrlFilterValues;
        const newValues = { ...currentFromUrl };

        if (isEmptyFilterValue(value)) {
          delete newValues[filterId];
        } else {
          newValues[filterId] = value;
        }

        setOptimisticUrlFilterValues(newValues);
        setSearchParams(filtersToSearchParams(newValues, filterConfigs), {
          replace: true,
        });
        return;
      }

      setStoredFilterValues((prev) => {
        const updated = { ...prev };

        if (isEmptyFilterValue(value)) {
          delete updated[filterId];
        } else {
          updated[filterId] = value;
        }

        return updated;
      });
    },
    [
      syncToUrl,
      searchParams,
      filterConfigs,
      savedUrlFilterValues,
      setSearchParams,
    ],
  );

  const setFilterValues = useCallback(
    (values: FilterState) => {
      if (syncToUrl) {
        hasInteractedRef.current = true;
        setOptimisticUrlFilterValues(values);
        setSearchParams(filtersToSearchParams(values, filterConfigs), {
          replace: true,
        });
        return;
      }

      setStoredFilterValues(values);
    },
    [filterConfigs, setSearchParams, syncToUrl],
  );

  const resetFilters = useCallback(() => {
    if (syncToUrl) {
      // Clears the current filters only; the saved view stays the page default.
      hasInteractedRef.current = true;
      setOptimisticUrlFilterValues({});
      setSearchParams(new URLSearchParams(), { replace: true });
      return;
    }

    setStoredFilterValues(initialValues);
  }, [initialValues, setSearchParams, syncToUrl]);

  const resetFilter = useCallback(
    (filterId: string) => {
      if (syncToUrl) {
        hasInteractedRef.current = true;

        const currentFromUrl = hasAnyFilterParam(searchParams, filterConfigs)
          ? searchParamsToFilters(searchParams, filterConfigs)
          : savedUrlFilterValues;
        const newValues = { ...currentFromUrl };

        delete newValues[filterId];

        setOptimisticUrlFilterValues(newValues);
        setSearchParams(filtersToSearchParams(newValues, filterConfigs), {
          replace: true,
        });
        return;
      }

      setStoredFilterValues((prev) => {
        const updated = { ...prev };
        delete updated[filterId];
        return updated;
      });
    },
    [
      syncToUrl,
      searchParams,
      filterConfigs,
      savedUrlFilterValues,
      setSearchParams,
    ],
  );

  const saveFilters = useCallback(() => {
    if (!syncToUrl) {
      return;
    }

    hasInteractedRef.current = true;
    setSavedUrlFilterValues(filterValues);
    setKey(storageKey, filterValues);
  }, [filterValues, setKey, storageKey, syncToUrl]);

  const applySavedFilters = useCallback(() => {
    hasInteractedRef.current = true;
    setOptimisticUrlFilterValues(savedUrlFilterValues);
    setSearchParams(
      filtersToSearchParams(savedUrlFilterValues, filterConfigs),
      {
        replace: true,
      },
    );
  }, [filterConfigs, savedUrlFilterValues, setSearchParams]);

  const hasSavedFilters =
    syncToUrl && computeHasActiveFilters(savedUrlFilterValues);

  return {
    filterValues,
    setFilterValue,
    setFilterValues,
    resetFilters,
    resetFilter,
    hasActiveFilters: computeHasActiveFilters(filterValues),
    hasUnsavedFilters: syncToUrl
      ? !areFilterStatesEqual(filterValues, savedUrlFilterValues)
      : false,
    saveFilters: syncToUrl ? saveFilters : undefined,
    hasSavedFilters,
    isSavedView:
      hasSavedFilters &&
      areFilterStatesEqual(filterValues, savedUrlFilterValues),
    applySavedFilters: syncToUrl ? applySavedFilters : undefined,
    clearSavedFilters: syncToUrl ? clearSavedUrlFilters : undefined,
  };
}
