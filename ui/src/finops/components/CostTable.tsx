import { useState } from "react";

import { ProviderIcon } from "../../icons/Icons";
import {
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TablePagination,
  TableRow,
} from "../../ui";
import {
  DEFAULT_TOP_N,
  OTHERS_COLOR,
  formatCurrency,
  providerName,
} from "../constants";
import { CostReport } from "../types";

import { Sparkline, useColoredSeries } from "./charts";

const TABLE_PAGE_SIZES = [10, 25, 50, 100];
const DEFAULT_TABLE_PAGE_SIZE = 25;

export function CostTable({ report }: { report: CostReport }) {
  // the charts show the top groups, the rest is grey like their "Others"
  const series = useColoredSeries(report).map((item, index) =>
    index >= DEFAULT_TOP_N ? { ...item, color: OTHERS_COLOR } : item,
  );
  const currency = report.currencies[0] ?? "USD";
  const showProvider =
    report.groupBy === "SERVICE" || report.groupBy === "ACCOUNT";
  const [page, setPage] = useState(0);
  const [rowsPerPage, setRowsPerPage] = useState(DEFAULT_TABLE_PAGE_SIZE);
  // a new report may have fewer pages than the one shown before
  const lastPage = Math.max(
    0,
    Math.ceil(report.series.length / rowsPerPage) - 1,
  );
  const currentPage = Math.min(page, lastPage);
  const firstIndex = currentPage * rowsPerPage;

  return (
    <TableContainer>
      <Table size="small">
        <TableHead>
          <TableRow>
            <TableCell>Name</TableCell>
            {showProvider ? <TableCell>Provider</TableCell> : null}
            <TableCell>Trend</TableCell>
            <TableCell align="right">Share</TableCell>
            <TableCell align="right">Total</TableCell>
          </TableRow>
        </TableHead>
        <TableBody>
          {report.series
            .slice(firstIndex, firstIndex + rowsPerPage)
            .map((item, pageIndex) => {
              const index = firstIndex + pageIndex;
              return (
                <TableRow key={item.key} hover>
                  <TableCell>
                    <span className="flex min-w-0 items-center gap-2">
                      <span
                        aria-hidden
                        className="inline-block size-2.5 shrink-0 rounded-full"
                        style={{ backgroundColor: series[index]?.color }}
                      />
                      <span className="truncate">{item.label}</span>
                    </span>
                  </TableCell>
                  {showProvider ? (
                    <TableCell>
                      <span className="flex items-center gap-2">
                        <ProviderIcon provider={item.provider ?? undefined} />
                        {providerName(item.provider)}
                      </span>
                    </TableCell>
                  ) : null}
                  <TableCell>
                    <Sparkline
                      values={item.points.map((point) => point.amount)}
                      color={series[index]?.color ?? "var(--ik-chart-1)"}
                    />
                  </TableCell>
                  <TableCell align="right" className="tabular-nums">
                    {report.total
                      ? `${((item.total / report.total) * 100).toFixed(1)}%`
                      : "—"}
                  </TableCell>
                  <TableCell align="right" className="tabular-nums">
                    {formatCurrency(item.total, currency)}
                  </TableCell>
                </TableRow>
              );
            })}
        </TableBody>
      </Table>
      {report.series.length > TABLE_PAGE_SIZES[0] ? (
        <TablePagination
          className="border-t border-divider"
          count={report.series.length}
          page={currentPage}
          onPageChange={(_, newPage) => setPage(newPage)}
          rowsPerPage={rowsPerPage}
          onRowsPerPageChange={(event) => {
            setRowsPerPage(parseInt(event.target.value, 10));
            setPage(0);
          }}
          rowsPerPageOptions={TABLE_PAGE_SIZES}
        />
      ) : null}
    </TableContainer>
  );
}
