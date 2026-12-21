import { useEffect, useMemo, useState } from "react";

import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip as ChartTooltip,
  XAxis,
  YAxis,
} from "recharts";

import { UserAvatar } from "../../common/components/entities/UserAvatar";
import { EntityReference } from "../../common/components/fields/CommonField";
import { useConfig } from "../../common/context/ConfigContext";
import { notifyError } from "../../common/hooks/useNotification";
import PageContainer from "../../common/PageContainer";
import { CHART_COLORS } from "../../finops/constants";
import { HeroSparklesIcon } from "../../icons";
import {
  Card,
  CardHeader,
  DataTable,
  type DataTableColumn,
  MenuItem,
  Select,
  Spinner,
} from "../../ui";
import { AI_ASSIST_USAGE_QUERY } from "../graphql";

interface UsageRow {
  userId: string;
  userIdentifier: string;
  integrationId: string | null;
  integrationName: string | null;
  provider: string;
  model: string;
  responses: number;
  errors: number;
  inputTokens: number;
  outputTokens: number;
  cacheReadTokens: number;
  cacheWriteTokens: number;
  toolCalls: number;
  writeCalls: number;
}

interface UsageDay {
  day: string;
  responses: number;
  inputTokens: number;
  outputTokens: number;
}

interface Usage {
  rows: UsageRow[];
  days: UsageDay[];
}

const RANGES = [7, 30, 90] as const;
const DAY_MS = 24 * 60 * 60 * 1000;
const AXIS_TICK = { fill: "var(--ik-fg-muted)", fontSize: 12 };

const formatNumber = (value: number) => value.toLocaleString();
const formatCompact = (value: number) =>
  new Intl.NumberFormat(undefined, { notation: "compact" }).format(value);
const formatDay = (value: string) =>
  new Date(value).toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    timeZone: "UTC",
  });

const number = (
  field: keyof UsageRow,
  headerName: string,
  description: string,
  width = 120,
) => ({
  field,
  headerName,
  description,
  align: "right" as const,
  headerAlign: "right" as const,
  width,
  valueFormatter: (value: number) => formatNumber(value),
});

const COLUMNS: DataTableColumn<UsageRow>[] = [
  {
    field: "userIdentifier",
    headerName: "User",
    width: 80,
    renderCell: ({ row }) => (
      <UserAvatar id={row.userId} identifier={row.userIdentifier} />
    ),
  },
  {
    field: "integrationName",
    headerName: "Integration",
    flex: 1,
    valueGetter: (_, row) =>
      row.integrationId
        ? (row.integrationName ?? row.integrationId)
        : `${row.integrationName ?? "Integration"} (deleted)`,
    renderCell: ({ row }) =>
      row.integrationId ? (
        <EntityReference
          id={row.integrationId}
          entityName="integration"
          name={row.integrationName ?? row.integrationId}
          provider={row.provider}
        />
      ) : (
        <span className="text-fg-muted">
          {row.integrationName ?? "Integration"} (deleted)
        </span>
      ),
  },
  { field: "model", headerName: "Model", flex: 1.5 },
  number("responses", "Responses", "Questions answered by the AI"),
  number("errors", "Errors", "Responses that failed"),
  number(
    "inputTokens",
    "Input tokens",
    "Tokens sent to the model: the message, instructions, tools and the conversation so far",
    130,
  ),
  number(
    "outputTokens",
    "Output tokens",
    "Tokens the model generated: replies, reasoning and tool calls. Usually billed higher than input",
    140,
  ),
  number(
    "cacheReadTokens",
    "Cache read",
    "Input tokens served from the provider's cache, billed at a lower rate",
  ),
  number(
    "writeCalls",
    "Changes made",
    "Times the AI created, changed or deleted something in InfraKitchen",
    150,
  ),
];

interface TooltipEntry {
  dataKey?: string | number;
  name?: string;
  value?: number;
  color?: string;
}

const UsageTooltip = ({
  active,
  payload,
  label,
}: {
  active?: boolean;
  payload?: TooltipEntry[];
  label?: string;
}) => {
  if (!active || !payload?.length || !label) return null;
  return (
    <div className="min-w-40 rounded-surface border border-divider bg-paper p-2 text-caption shadow-md">
      <div className="mb-1 font-semibold text-fg">{formatDay(label)}</div>
      {payload.map((entry) => (
        <div
          key={String(entry.dataKey)}
          className="flex items-center justify-between gap-4 text-fg-muted"
        >
          <span className="flex items-center gap-1.5">
            <span
              aria-hidden
              className="inline-block size-2.5 rounded-full"
              style={{ backgroundColor: entry.color }}
            />
            {entry.name}
          </span>
          <span className="tabular-nums">{formatNumber(entry.value ?? 0)}</span>
        </div>
      ))}
    </div>
  );
};

const Stat = ({ label, value }: { label: string; value: string }) => (
  <Card>
    <div className="text-caption text-fg-muted">{label}</div>
    <div className="text-h5 tabular-nums">{value}</div>
  </Card>
);

/** Who used how much AI Assist. Counts only, never what was asked. */
export const AiAssistUsagePage = () => {
  const { ikApi } = useConfig();
  const [days, setDays] = useState<(typeof RANGES)[number]>(30);
  const [usage, setUsage] = useState<Usage | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    const end = new Date();
    const start = new Date(end.getTime() - days * DAY_MS);
    setLoading(true);
    ikApi
      .graphqlRequest<{ aiAssistUsage: Usage }>(AI_ASSIST_USAGE_QUERY, {
        start: start.toISOString(),
        end: end.toISOString(),
      })
      .then((response) => {
        if (!cancelled) setUsage(response.aiAssistUsage);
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
  }, [ikApi, days]);

  const totals = useMemo(() => {
    const rows = usage?.rows ?? [];
    return {
      responses: rows.reduce((sum, row) => sum + row.responses, 0),
      errors: rows.reduce((sum, row) => sum + row.errors, 0),
      inputTokens: rows.reduce((sum, row) => sum + row.inputTokens, 0),
      outputTokens: rows.reduce((sum, row) => sum + row.outputTokens, 0),
      users: new Set(rows.map((row) => row.userId)).size,
    };
  }, [usage]);

  return (
    <PageContainer
      title="AI Assist usage"
      icon={<HeroSparklesIcon />}
      description="Tokens used by each user, as billed by the AI integration."
      actions={
        <Select<number>
          size="small"
          className="w-36"
          aria-label="Period"
          value={days}
          onChange={(event) =>
            setDays(Number(event.target.value) as (typeof RANGES)[number])
          }
        >
          {RANGES.map((range) => (
            <MenuItem key={range} value={range}>
              Last {range} days
            </MenuItem>
          ))}
        </Select>
      }
    >
      {loading && !usage ? (
        <div className="flex justify-center p-8">
          <Spinner />
        </div>
      ) : usage ? (
        <div className="flex w-full flex-col gap-4 pb-6">
          <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
            <Stat label="Users" value={formatNumber(totals.users)} />
            <Stat label="Responses" value={formatNumber(totals.responses)} />
            <Stat
              label="Input tokens"
              value={formatCompact(totals.inputTokens)}
            />
            <Stat
              label="Output tokens"
              value={formatCompact(totals.outputTokens)}
            />
          </div>

          {usage.days.length > 0 ? (
            <Card>
              <CardHeader title="Tokens per day (UTC)" className="mb-2" />
              <div style={{ height: 220 }} className="w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={usage.days}>
                    <CartesianGrid
                      vertical={false}
                      stroke="var(--ik-divider)"
                    />
                    <XAxis
                      dataKey="day"
                      tickFormatter={formatDay}
                      tick={AXIS_TICK}
                      tickLine={false}
                      axisLine={{ stroke: "var(--ik-divider)" }}
                      minTickGap={16}
                    />
                    <YAxis
                      tickFormatter={formatCompact}
                      tick={AXIS_TICK}
                      tickLine={false}
                      axisLine={false}
                      width={48}
                    />
                    <ChartTooltip content={<UsageTooltip />} />
                    <Bar
                      dataKey="inputTokens"
                      name="Input"
                      stackId="tokens"
                      fill={CHART_COLORS[0]}
                      maxBarSize={48}
                      isAnimationActive={false}
                    />
                    <Bar
                      dataKey="outputTokens"
                      name="Output"
                      stackId="tokens"
                      fill={CHART_COLORS[1]}
                      maxBarSize={48}
                      isAnimationActive={false}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
          ) : null}

          <Card>
            <CardHeader title="Usage per user" className="mb-2" />
            <DataTable
              aria-label="AI Assist usage per user"
              rows={usage.rows}
              columns={COLUMNS}
              getRowId={(row) =>
                `${row.userId}:${row.integrationId}:${row.model}`
              }
              density="compact"
              hideFooter
              emptyLabel="No AI Assist use in this period."
            />
          </Card>
        </div>
      ) : null}
    </PageContainer>
  );
};

export default AiAssistUsagePage;
