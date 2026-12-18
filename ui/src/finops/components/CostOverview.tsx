import { Alert, Card, CardHeader, Label, Tooltip } from "../../ui";
import {
  GROUP_BY_OPTIONS,
  OTHERS_KEY,
  formatCurrency,
  formatDateRangeWithDays,
} from "../constants";
import { useCostFilters } from "../hooks/useCostFilters";
import { useCostReport } from "../hooks/useCostReport";

import { CostDonutChart, CostStackedBarChart } from "./charts";
import { CostFilterBar } from "./CostFilterBar";
import { CostTable } from "./CostTable";
import { StatTile } from "./StatTile";

export function CostOverview() {
  const filterState = useCostFilters();
  const { groupBy, dateFrom, dateTo } = filterState;
  const { report, fullReport, options, loading } = useCostReport(filterState);

  const currency = report?.currencies[0] ?? "USD";
  const change =
    report && report.previousTotal
      ? ((report.total - report.previousTotal) / report.previousTotal) * 100
      : null;
  const topSeries = report?.series.find((item) => item.key !== OTHERS_KEY);

  return (
    <div className="flex w-full flex-col gap-4">
      <CostFilterBar state={filterState} options={options} loading={loading} />

      {report && report.currencies.length > 1 ? (
        <Alert severity="warning">
          Costs are reported in several currencies (
          {report.currencies.join(", ")}) and are summed without conversion.
        </Alert>
      ) : null}

      {report ? (
        <>
          <div className="flex flex-col gap-4 sm:flex-row">
            <StatTile
              label="Total cost"
              value={formatCurrency(report.total, currency)}
              detail={formatDateRangeWithDays(dateFrom, dateTo)}
              badge={
                change !== null ? (
                  <Tooltip
                    title={`${change > 0 ? "Up" : change < 0 ? "Down" : "No change"} ${Math.abs(change).toFixed(1)}% compared with the previous period (${formatCurrency(report.previousTotal, currency)})`}
                  >
                    <span className="inline-flex">
                      <Label
                        size="small"
                        tone={
                          change > 0
                            ? "error"
                            : change < 0
                              ? "success"
                              : "default"
                        }
                        label={`${change > 0 ? "▲" : change < 0 ? "▼" : ""} ${Math.abs(change).toFixed(1)}%`.trim()}
                      />
                    </span>
                  </Tooltip>
                ) : undefined
              }
            />
            <StatTile
              label="Previous period"
              hint="Same length as the selected range, ending the day before it starts."
              value={formatCurrency(report.previousTotal, currency)}
              detail={
                change === null
                  ? `No data for ${formatDateRangeWithDays(report.previousFrom, report.previousTo)}`
                  : formatDateRangeWithDays(
                      report.previousFrom,
                      report.previousTo,
                    )
              }
            />
            <StatTile
              label={`Top ${GROUP_BY_OPTIONS.find((o) => o.value === groupBy)?.label.toLowerCase()}`}
              value={topSeries?.label ?? "—"}
              detail={
                topSeries
                  ? formatCurrency(topSeries.total, currency)
                  : undefined
              }
            />
          </div>

          {report.series.length === 0 ? (
            <Card>
              <p className="m-0 text-body2 text-fg-muted">
                No costs for this period. Add a cost source on the Sources tab
                and wait for its first sync.
              </p>
            </Card>
          ) : (
            <>
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
                <Card className="min-w-0 lg:col-span-2">
                  <CardHeader title="Cost over time" />
                  <CostStackedBarChart report={report} />
                </Card>
                <Card className="min-w-0">
                  <CardHeader title="Cost distribution" />
                  <CostDonutChart report={report} />
                </Card>
              </div>
              <Card className="min-w-0">
                <CardHeader
                  title={`Cost by ${GROUP_BY_OPTIONS.find((o) => o.value === groupBy)?.label.toLowerCase()}`}
                />
                <CostTable report={fullReport ?? report} />
              </Card>
            </>
          )}
        </>
      ) : null}
    </div>
  );
}
