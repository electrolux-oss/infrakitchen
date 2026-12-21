import { useState } from "react";

import { HeroInformationCircleIcon } from "../../icons";
import {
  Alert,
  Card,
  CardHeader,
  FormControlLabel,
  Label,
  Switch,
  Tooltip,
} from "../../ui";
import {
  GROUP_BY_OPTIONS,
  OTHERS_KEY,
  ProviderIcon,
  formatCurrency,
  formatDateRangeWithDays,
  formatPeriod,
} from "../constants";
import { useCostAnnotations } from "../hooks/useCostAnnotations";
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
  const { annotations } = useCostAnnotations(dateFrom, dateTo);
  const [showAnnotations, setShowAnnotations] = useState(true);

  const currency = report?.currencies[0] ?? "USD";
  // the previous period starts before the first day with data
  const partialPrevious =
    !!report?.dataFrom &&
    report.dataFrom > report.previousFrom &&
    report.dataFrom <= report.previousTo;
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
                    title={
                      <>
                        {`${change > 0 ? "Up" : change < 0 ? "Down" : "No change"} ${Math.abs(change).toFixed(1)}% compared with the previous period (${formatCurrency(report.previousTotal, currency)})`}
                        {partialPrevious ? (
                          <>
                            <br />
                            {`Warning: the previous period is incomplete (data only from ${formatPeriod(report.dataFrom!, false, true)}), so this change may be overstated.`}
                          </>
                        ) : null}
                      </>
                    }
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
                      >
                        {partialPrevious ? (
                          <span className="mr-1 -ml-0.5 inline-flex text-[1.25em]">
                            <HeroInformationCircleIcon fontSize="inherit" />
                          </span>
                        ) : null}
                      </Label>
                    </span>
                  </Tooltip>
                ) : undefined
              }
            />
            <StatTile
              label="Previous period"
              badge={
                partialPrevious ? (
                  <Tooltip
                    title={`Data only available from ${formatPeriod(report.dataFrom!, false, true)}.`}
                  >
                    <span className="inline-flex">
                      <Label size="small" tone="warning" label="Partial data">
                        <span className="mr-1 -ml-0.5 inline-flex text-[1.25em]">
                          <HeroInformationCircleIcon fontSize="inherit" />
                        </span>
                      </Label>
                    </span>
                  </Tooltip>
                ) : undefined
              }
              hint="Same length as the selected range, ending the day before it starts."
              value={formatCurrency(report.previousTotal, currency)}
              detail={
                partialPrevious
                  ? formatDateRangeWithDays(
                      report.previousFrom,
                      report.previousTo,
                    )
                  : change === null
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
              icon={
                topSeries?.provider ? (
                  <ProviderIcon slug={topSeries.provider} />
                ) : undefined
              }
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
                  <CardHeader
                    title="Cost over time"
                    action={
                      <div className="flex items-center gap-3">
                        <FormControlLabel
                          control={
                            <Switch
                              checked={showAnnotations}
                              onChange={(event) =>
                                setShowAnnotations(event.target.checked)
                              }
                            />
                          }
                          label={
                            <p className="m-0 text-body2">Show annotations</p>
                          }
                        />
                      </div>
                    }
                  />
                  <CostStackedBarChart
                    report={report}
                    annotations={showAnnotations ? annotations : []}
                  />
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
