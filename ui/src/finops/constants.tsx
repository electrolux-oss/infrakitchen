import type React from "react";

import {
  AwsIcon,
  AzureIcon,
  DatadogIcon,
  GoogleCloudIcon,
  MongoDBIcon,
} from "../icons/Icons";

import { CostGroupBy, SyncStatus } from "./types";

export const OTHERS_KEY = "__others__";

/** Series shown before the rest is folded into "Others": 7 + Others = 8 colors. */
export const DEFAULT_TOP_N = 7;

/** Categorical chart colors, assigned in this fixed order (see --ik-chart-* in styles.css). */
export const CHART_COLORS = [
  "var(--ik-chart-1)",
  "var(--ik-chart-2)",
  "var(--ik-chart-3)",
  "var(--ik-chart-4)",
  "var(--ik-chart-5)",
  "var(--ik-chart-6)",
  "var(--ik-chart-7)",
  "var(--ik-chart-8)",
];
export const OTHERS_COLOR = "var(--ik-chart-other)";

// Each provider keeps its color when grouping by provider, whatever the series count
const PROVIDER_COLOR_INDEX: Record<string, number> = {
  aws: 1,
  azurerm: 0,
  gcp: 2,
  datadog: 6,
  mongodb_atlas: 5,
};

export function seriesColor(
  key: string,
  index: number,
  groupBy: CostGroupBy,
): string {
  if (key === OTHERS_KEY) return OTHERS_COLOR;
  if (groupBy === "PROVIDER" && key in PROVIDER_COLOR_INDEX) {
    return CHART_COLORS[PROVIDER_COLOR_INDEX[key]];
  }
  return CHART_COLORS[index % CHART_COLORS.length];
}

export interface CostProvider {
  slug: string;
  name: string;
  icon: React.FC<any>;
}

/** Providers whose costs the server can sync, see the server's clients.COST_CLIENTS. */
export const COST_PROVIDERS: CostProvider[] = [
  { slug: "aws", name: "AWS", icon: AwsIcon },
  { slug: "azurerm", name: "Azure", icon: AzureIcon },
  { slug: "gcp", name: "Google Cloud", icon: GoogleCloudIcon },
  { slug: "datadog", name: "Datadog", icon: DatadogIcon },
  { slug: "mongodb_atlas", name: "MongoDB Atlas", icon: MongoDBIcon },
];

export function isCostProvider(slug: string | null | undefined): boolean {
  return COST_PROVIDERS.some((provider) => provider.slug === slug);
}

export function providerName(slug: string | null | undefined): string {
  if (!slug) return "";
  return COST_PROVIDERS.find((p) => p.slug === slug)?.name ?? slug;
}

export const GROUP_BY_OPTIONS: { value: CostGroupBy; label: string }[] = [
  { value: "SERVICE", label: "Service" },
  { value: "CATEGORY", label: "Category" },
  { value: "ACCOUNT", label: "Account" },
  { value: "PROVIDER", label: "Provider" },
  { value: "COST_SOURCE", label: "Cost source" },
];

export const SYNC_STATUS_LABELS: Record<SyncStatus, string> = {
  never: "Never synced",
  queued: "Queued",
  in_progress: "Syncing",
  ok: "Synced",
  error: "Failed",
};

export function formatCurrency(
  amount: number,
  currency = "USD",
  compact = false,
): string {
  try {
    return new Intl.NumberFormat(undefined, {
      style: "currency",
      currency,
      notation: compact ? "compact" : "standard",
      maximumFractionDigits: compact ? 1 : 2,
    }).format(amount);
  } catch {
    return `${amount.toFixed(2)} ${currency}`;
  }
}

export function formatPeriod(period: string, monthly: boolean): string {
  const date = new Date(`${period}T00:00:00`);
  return date.toLocaleDateString(undefined, {
    month: "short",
    day: monthly ? undefined : "numeric",
    year: monthly ? "2-digit" : undefined,
  });
}
