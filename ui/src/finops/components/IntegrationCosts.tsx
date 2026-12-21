import { useEffect, useState } from "react";

import { Link as RouterLink } from "react-router";

import { useConfig } from "../../common";
import { notifyError } from "../../common/hooks/useNotification";
import {
  Card,
  CardHeader,
  Spinner,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableRow,
} from "../../ui";
import { formatCurrency, formatPeriod } from "../constants";
import { INTEGRATION_COST_SUMMARY_QUERY } from "../graphql";
import { CostReport, IntegrationCostSummary } from "../types";

import { CostStackedBarChart } from "./charts";

export function IntegrationCosts({ integrationId }: { integrationId: string }) {
  const { ikApi } = useConfig();
  const [summary, setSummary] = useState<IntegrationCostSummary | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    ikApi
      .graphqlRequest<{
        integrationCostSummary: IntegrationCostSummary | null;
      }>(INTEGRATION_COST_SUMMARY_QUERY, { integrationId })
      .then((response) => setSummary(response.integrationCostSummary))
      .catch(notifyError)
      .finally(() => setLoading(false));
  }, [ikApi, integrationId]);

  if (loading) {
    return (
      <div className="flex justify-center p-4">
        <Spinner size={24} />
      </div>
    );
  }

  if (!summary) {
    return (
      <Card>
        <p className="m-0 text-body2 text-fg-muted">
          This integration is not a cost source. Add it on the{" "}
          <RouterLink to="/finops/sources">Costs page</RouterLink> to sync its
          costs.
        </p>
      </Card>
    );
  }

  // the monthly series as a one-series report, so the overview chart is reused
  const report: CostReport = {
    granularity: "MONTHLY",
    groupBy: "COST_SOURCE",
    periods: summary.monthly.map((point) => point.period),
    currencies: ["USD"],
    total: summary.monthly.reduce((sum, point) => sum + point.amount, 0),
    previousTotal: 0,
    previousFrom: "",
    previousTo: "",
    dataFrom: null,
    series: [
      {
        key: summary.costSourceId,
        label: "Monthly cost",
        provider: null,
        total: 0,
        points: summary.monthly,
      },
    ],
  };

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-col gap-4 sm:flex-row">
        <Card className="flex flex-1 flex-col gap-1">
          <span className="text-caption text-fg-muted">Month to date</span>
          <span className="text-h6 font-semibold tabular-nums">
            {formatCurrency(summary.monthToDate)}
          </span>
        </Card>
        <Card className="flex flex-1 flex-col gap-1">
          <span className="text-caption text-fg-muted">Last month</span>
          <span className="text-h6 font-semibold tabular-nums">
            {formatCurrency(summary.lastMonth)}
          </span>
        </Card>
      </div>
      <Card className="min-w-0">
        <CardHeader
          title="Last 6 months"
          action={
            <RouterLink to={`/finops?costSourceIds=${summary.costSourceId}`}>
              Open in Costs
            </RouterLink>
          }
        />
        <CostStackedBarChart report={report} height={220} />
      </Card>
      {summary.topServices.length ? (
        <Card className="min-w-0">
          <CardHeader
            title={`Top services, ${formatPeriod(summary.monthly[summary.monthly.length - 1].period, true)}`}
          />
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>Service</TableCell>
                <TableCell align="right">Cost</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {summary.topServices.map((item) => (
                <TableRow key={item.service}>
                  <TableCell>{item.service}</TableCell>
                  <TableCell align="right" className="tabular-nums">
                    {formatCurrency(item.amount)}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Card>
      ) : null}
    </div>
  );
}
