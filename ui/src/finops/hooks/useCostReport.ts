import { useEffect, useState } from "react";

import { useConfig } from "../../common";
import { notifyError } from "../../common/hooks/useNotification";
import { DEFAULT_TOP_N, parseServiceKey } from "../constants";
import { COST_FILTER_OPTIONS_QUERY, COST_REPORT_QUERY } from "../graphql";
import { CostFilterOptions, CostReport } from "../types";

import { CostFiltersState } from "./useCostFilters";

/** Loads the report for the filters: the top groups for the charts, every group for the table. */
export function useCostReport({
  dateFrom,
  dateTo,
  filters,
  groupBy,
  granularity,
}: Pick<
  CostFiltersState,
  "dateFrom" | "dateTo" | "filters" | "groupBy" | "granularity"
>) {
  const { ikApi } = useConfig();
  const [report, setReport] = useState<CostReport | null>(null);
  const [fullReport, setFullReport] = useState<CostReport | null>(null);
  const [options, setOptions] = useState<CostFilterOptions | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    const request = (topN: number | null) =>
      ikApi
        .graphqlRequest<{ costReport: CostReport }>(COST_REPORT_QUERY, {
          filter: {
            dateFrom,
            dateTo,
            ...filters,
            services: filters.services
              .filter((key) => key.includes(":"))
              .map(parseServiceKey),
          },
          groupBy,
          granularity,
          topN,
        })
        .then((response) => response.costReport);
    Promise.all([request(DEFAULT_TOP_N), request(null)])
      .then(([top, full]) => {
        if (cancelled) return;
        setReport(top);
        setFullReport(full);
      })
      .catch((error) => {
        if (!cancelled) notifyError(error);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [ikApi, dateFrom, dateTo, filters, groupBy, granularity]);

  useEffect(() => {
    ikApi
      .graphqlRequest<{ costFilterOptions: CostFilterOptions }>(
        COST_FILTER_OPTIONS_QUERY,
        { dateFrom, dateTo },
      )
      .then((response) => setOptions(response.costFilterOptions))
      .catch(notifyError);
  }, [ikApi, dateFrom, dateTo]);

  return { report, fullReport, options, loading };
}
