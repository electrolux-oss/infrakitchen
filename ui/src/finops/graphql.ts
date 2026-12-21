export const COST_SOURCE_FIELDS = `
  id
  integrationId
  integration {
    id
    name
    integrationProvider
  }
  provider
  enabled
  settings
  accountInclude
  accountExclude
  backfillMonths
  syncStatus
  lastSyncedAt
  nextSyncAt
  lastSuccessAt
  lastError
  dataFrom
  dataTo
  createdAt
  updatedAt
`;

export const COST_REPORT_QUERY = `
  query CostReport(
    $filter: CostFilterInput!
    $groupBy: CostGroupBy!
    $granularity: CostGranularity!
    $topN: Int
  ) {
    costReport(filter: $filter, groupBy: $groupBy, granularity: $granularity, topN: $topN) {
      granularity
      groupBy
      periods
      currencies
      total
      previousTotal
      previousFrom
      previousTo
      dataFrom
      series {
        key
        label
        provider
        total
        points {
          period
          amount
        }
      }
    }
  }
`;

export const COST_FILTER_OPTIONS_QUERY = `
  query CostFilterOptions($dateFrom: Date!, $dateTo: Date!) {
    costFilterOptions(dateFrom: $dateFrom, dateTo: $dateTo) {
      providers
      accounts {
        id
        name
        provider
      }
      services {
        provider
        service
      }
      costSources {
        id
        name
        provider
      }
    }
  }
`;

export const COST_SOURCES_QUERY = `
  query CostSources {
    costSources(sort: ["created_at", "ASC"], range: [0, 500]) {
      ${COST_SOURCE_FIELDS}
    }
  }
`;

export const CLOUD_INTEGRATIONS_QUERY = `
  query CloudIntegrations($filter: JSON) {
    integrations(filter: $filter, sort: ["name", "ASC"], range: [0, 500]) {
      id
      name
      integrationProvider
    }
  }
`;

export const CREATE_COST_SOURCE_MUTATION = `
  mutation CreateCostSource($input: CostSourceCreateInput!) {
    createCostSource(input: $input) {
      ${COST_SOURCE_FIELDS}
    }
  }
`;

export const UPDATE_COST_SOURCE_MUTATION = `
  mutation UpdateCostSource($id: UUID!, $input: CostSourceUpdateInput!) {
    updateCostSource(id: $id, input: $input) {
      ${COST_SOURCE_FIELDS}
    }
  }
`;

export const DELETE_COST_SOURCE_MUTATION = `
  mutation DeleteCostSource($id: UUID!) {
    deleteCostSource(id: $id)
  }
`;

export const SYNC_COST_SOURCE_MUTATION = `
  mutation SyncCostSource(
    $id: UUID!
    $full: Boolean!
    $dateFrom: Date
    $dateTo: Date
  ) {
    syncCostSource(id: $id, full: $full, dateFrom: $dateFrom, dateTo: $dateTo) {
      ${COST_SOURCE_FIELDS}
    }
  }
`;

export const INTEGRATION_COST_SUMMARY_QUERY = `
  query IntegrationCostSummary($integrationId: UUID!) {
    integrationCostSummary(integrationId: $integrationId) {
      costSourceId
      monthToDate
      lastMonth
      monthly {
        period
        amount
      }
      topServices {
        service
        amount
      }
    }
  }
`;

const BUDGET_FIELDS = `
  id
  name
  year
  scopeType
  scopeValue
  amount
  currency
  analytics {
    yearToDate
    monthToDate
    projectedCurrentMonth
    monthlyRunRate
    projectedAnnual
    remaining
    utilization
    expectedUtilization
    health
    monthly {
      month
      actual
      budget
    }
  }
`;

export const COST_BUDGET_YEARS_QUERY = `
  query CostBudgetYears {
    costBudgetYears
  }
`;

export const COST_BUDGETS_QUERY = `
  query CostBudgets($year: Int!) {
    costBudgets(year: $year) {
      ${BUDGET_FIELDS}
    }
  }
`;

export const CREATE_BUDGET_MUTATION = `
  mutation CreateBudget($input: BudgetInput!) {
    createBudget(input: $input) {
      id
    }
  }
`;

export const UPDATE_BUDGET_MUTATION = `
  mutation UpdateBudget($id: UUID!, $input: BudgetInput!) {
    updateBudget(id: $id, input: $input) {
      id
    }
  }
`;

export const DELETE_BUDGET_MUTATION = `
  mutation DeleteBudget($id: UUID!) {
    deleteBudget(id: $id)
  }
`;

export const COST_ANNOTATIONS_QUERY = `
  query CostAnnotations($dateFrom: Date, $dateTo: Date) {
    costAnnotations(dateFrom: $dateFrom, dateTo: $dateTo) {
      id
      title
      description
      annotationDate
      createdAt
      creator {
        id
        identifier
      }
    }
  }
`;

export const CREATE_ANNOTATION_MUTATION = `
  mutation CreateCostAnnotation($input: AnnotationInput!) {
    createCostAnnotation(input: $input) {
      id
    }
  }
`;

export const UPDATE_ANNOTATION_MUTATION = `
  mutation UpdateCostAnnotation($id: UUID!, $input: AnnotationInput!) {
    updateCostAnnotation(id: $id, input: $input) {
      id
    }
  }
`;

export const DELETE_ANNOTATION_MUTATION = `
  mutation DeleteCostAnnotation($id: UUID!) {
    deleteCostAnnotation(id: $id)
  }
`;
