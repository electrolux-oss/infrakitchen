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

/** Series shown before the rest is folded into "Others", which has its own color. */
export const DEFAULT_TOP_N = 10;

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
  "var(--ik-chart-9)",
  "var(--ik-chart-10)",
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

/** History fetched by the first sync when a source sets none, as in the server's cost clients. */
export const DEFAULT_BACKFILL_MONTHS: Record<string, number> = { azurerm: 11 };
export const FALLBACK_BACKFILL_MONTHS = 12;

export function isCostProvider(slug: string | null | undefined): boolean {
  return COST_PROVIDERS.some((provider) => provider.slug === slug);
}

export function providerName(slug: string | null | undefined): string {
  if (!slug) return "";
  return COST_PROVIDERS.find((p) => p.slug === slug)?.name ?? slug;
}

export const GROUP_BY_OPTIONS: { value: CostGroupBy; label: string }[] = [
  { value: "SERVICE", label: "Service" },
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

// en-US like the rest of the app (see getDateValue), whatever the browser locale is
const DATE_LOCALE = "en-US";

/** Monthly periods show the month and year; daily ones the day, with the year when `withYear`. */
export function formatPeriod(
  period: string,
  monthly: boolean,
  withYear = false,
): string {
  const date = new Date(`${period}T00:00:00`);
  return date.toLocaleDateString(DATE_LOCALE, {
    month: "short",
    day: monthly ? undefined : "numeric",
    year: monthly || withYear ? "numeric" : undefined,
  });
}

/** "Oct 1, 2026 – Dec 17, 2026" from two ISO dates. */
export function formatDateRange(from: string, to: string): string {
  return `${formatPeriod(from, false, true)} – ${formatPeriod(to, false, true)}`;
}

function localIsoDate(date: Date): string {
  const offset = date.getTimezoneOffset() * 60000;
  return new Date(date.getTime() - offset).toISOString().slice(0, 10);
}

/** The current day or month is still accumulating costs. */
export function isOpenPeriod(period: string, monthly: boolean): boolean {
  const today = localIsoDate(new Date());
  return monthly ? period.slice(0, 7) === today.slice(0, 7) : period >= today;
}

/** Last day of the latest finished day, or month when monthly. */
export function lastCompleteDate(monthly: boolean): string {
  const now = new Date();
  return localIsoDate(
    monthly
      ? new Date(now.getFullYear(), now.getMonth(), 0)
      : new Date(now.getFullYear(), now.getMonth(), now.getDate() - 1),
  );
}

/** "Oct 1, 2026 – Dec 17, 2026 (78 days)" from two ISO dates. */
export function formatDateRangeWithDays(from: string, to: string): string {
  const ms =
    new Date(`${to}T00:00:00`).getTime() -
    new Date(`${from}T00:00:00`).getTime();
  const days = Math.round(ms / 86_400_000) + 1;
  return `${formatDateRange(from, to)} (${days} ${days === 1 ? "day" : "days"})`;
}

/** A service in the URL: provider slugs have no colon, service names may. */
export const serviceKey = (provider: string, service: string) =>
  `${provider}:${service}`;

export function parseServiceKey(key: string) {
  const split = key.indexOf(":");
  return { provider: key.slice(0, split), service: key.slice(split + 1) };
}

/** Just the provider's icon, or nothing for an unknown provider. */
export function ProviderIcon({ slug }: { slug: string | null | undefined }) {
  const Icon = COST_PROVIDERS.find((p) => p.slug === slug)?.icon;
  return Icon ? <Icon width="16" height="16" className="shrink-0" /> : null;
}

/** Provider name with its icon. */
export function ProviderLabel({ slug }: { slug: string | null | undefined }) {
  const Icon = COST_PROVIDERS.find((p) => p.slug === slug)?.icon;
  return (
    <span className="flex items-center gap-2">
      {Icon ? <Icon width="18" height="18" /> : null}
      {providerName(slug)}
    </span>
  );
}
