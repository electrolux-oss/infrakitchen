export type CostGroupBy = "PROVIDER" | "COST_SOURCE" | "ACCOUNT" | "SERVICE";

export type CostGranularity = "DAILY" | "MONTHLY";

export type SyncStatus = "never" | "queued" | "in_progress" | "ok" | "error";

export interface CostSource {
  id: string;
  integrationId: string;
  integration: {
    id: string;
    name: string;
    integrationProvider: string;
  } | null;
  provider: string;
  enabled: boolean;
  settings: Record<string, any>;
  accountInclude: string[];
  accountExclude: string[];
  backfillMonths: number | null;
  syncStatus: SyncStatus;
  lastSyncedAt: string | null;
  nextSyncAt: string | null;
  lastSuccessAt: string | null;
  lastError: string | null;
  dataFrom: string | null;
  dataTo: string | null;
  createdAt: string | null;
  updatedAt: string | null;
}

export interface CostPoint {
  period: string;
  amount: number;
}

export interface CostSeries {
  key: string;
  label: string;
  provider: string | null;
  total: number;
  points: CostPoint[];
}

export interface CostReport {
  granularity: CostGranularity;
  groupBy: CostGroupBy;
  periods: string[];
  currencies: string[];
  total: number;
  previousTotal: number;
  previousFrom: string;
  previousTo: string;
  dataFrom: string | null;
  series: CostSeries[];
}

export interface CostFilterOptions {
  providers: string[];
  accounts: { id: string; name: string; provider: string }[];
  services: { provider: string; service: string }[];
  costSources: { id: string; name: string; provider: string }[];
}

export interface CostFilterState {
  dateFrom: string;
  dateTo: string;
  providers: string[];
  costSourceIds: string[];
  accountIds: string[];
  services: string[];
}

export interface IntegrationCostSummary {
  costSourceId: string;
  monthToDate: number;
  lastMonth: number;
  monthly: CostPoint[];
  topServices: { service: string; amount: number }[];
}

export interface CloudIntegrationOption {
  id: string;
  name: string;
  integrationProvider: string;
}

export type BudgetHealth = "healthy" | "warning" | "critical";
export type BudgetScope = "all" | "provider" | "cost_source";

export interface BudgetAnalytics {
  yearToDate: number;
  monthToDate: number;
  projectedCurrentMonth: number;
  monthlyRunRate: number;
  projectedAnnual: number;
  remaining: number;
  utilization: number;
  expectedUtilization: number;
  health: BudgetHealth;
  monthly: { month: string; actual: number; budget: number }[];
}

export interface Budget {
  id: string;
  name: string;
  year: number;
  scopeType: BudgetScope;
  scopeValue: string;
  amount: number;
  currency: string;
  analytics: BudgetAnalytics | null;
}

export interface CostAnnotation {
  id: string;
  title: string;
  description: string;
  annotationDate: string;
  createdAt: string | null;
  creator: { id: string; identifier: string | null } | null;
}
