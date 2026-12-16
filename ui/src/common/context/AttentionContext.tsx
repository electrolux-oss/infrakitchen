import {
  createContext,
  ReactNode,
  use,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import { DriftSummary, GoldenStateSummary } from "../../dashboard/types";

import { useConfig } from "./ConfigContext";

const ATTENTION_QUERY = `
  query Attention {
    driftReport {
      total
      inSync
      drifted
      error
      unchecked
      failing
      projects {
        projectId
        projectName
        total
        inSync
        drifted
        error
        unchecked
        failing
      }
    }
    goldenStateReport {
      overallScore
      projects {
        projectId
        projectName
        score
        total
        compliant
        updateAvailable
        deprecated
        critical
        noGolden
      }
    }
  }
`;

const REFRESH_MS = 5 * 60 * 1000;

interface AttentionResponse {
  driftReport: DriftSummary | null;
  goldenStateReport: GoldenStateSummary | null;
}

interface AttentionContextType {
  driftReport: DriftSummary | null;
  goldenStateReport: GoldenStateSummary | null;
  /** Resources that drifted from their deployed state. */
  drifted: number;
  /** Resources on an outdated, deprecated or archived template version. */
  outdated: number;
  loading: boolean;
  /** Skips the request when the data is younger than `maxAgeMs`. */
  refresh: (options?: { maxAgeMs?: number }) => Promise<void>;
}

export const AttentionContext = createContext<AttentionContextType | undefined>(
  undefined,
);

export const AttentionProvider = ({ children }: { children: ReactNode }) => {
  const { ikApi } = useConfig();
  const [driftReport, setDriftReport] = useState<DriftSummary | null>(null);
  const [goldenStateReport, setGoldenStateReport] =
    useState<GoldenStateSummary | null>(null);
  const [loading, setLoading] = useState(true);

  const inFlightRef = useRef<Promise<void> | null>(null);
  const fetchedAtRef = useRef(0);

  const refresh = useCallback(
    async ({ maxAgeMs = 0 }: { maxAgeMs?: number } = {}) => {
      // Concurrent callers share one request
      if (inFlightRef.current) return inFlightRef.current;
      if (maxAgeMs > 0 && Date.now() - fetchedAtRef.current < maxAgeMs) return;

      inFlightRef.current = (async () => {
        try {
          const res =
            await ikApi.graphqlRequest<AttentionResponse>(ATTENTION_QUERY);
          setDriftReport(res?.driftReport ?? null);
          setGoldenStateReport(res?.goldenStateReport ?? null);
          fetchedAtRef.current = Date.now();
        } catch {
          // The header indicator is best-effort; keep the last known values
        } finally {
          setLoading(false);
          inFlightRef.current = null;
        }
      })();
      return inFlightRef.current;
    },
    [ikApi],
  );

  useEffect(() => {
    void refresh();
    // Polling pauses while the tab is hidden and catches up when it returns
    const timer = setInterval(() => {
      if (!document.hidden) void refresh({ maxAgeMs: REFRESH_MS / 2 });
    }, REFRESH_MS);
    const onVisible = () => {
      if (!document.hidden) void refresh({ maxAgeMs: REFRESH_MS });
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [refresh]);

  const value = useMemo<AttentionContextType>(() => {
    const outdated = (goldenStateReport?.projects ?? []).reduce(
      (sum, p) =>
        sum +
        (p.updateAvailable || 0) +
        (p.deprecated || 0) +
        (p.critical || 0),
      0,
    );
    return {
      driftReport,
      goldenStateReport,
      drifted: driftReport?.drifted ?? 0,
      outdated,
      loading,
      refresh,
    };
  }, [driftReport, goldenStateReport, loading, refresh]);

  return <AttentionContext value={value}>{children}</AttentionContext>;
};

export const useAttention = () => {
  const context = use(AttentionContext);
  if (!context) {
    throw new Error("useAttention must be used within an AttentionProvider");
  }
  return context;
};
