import {
  GraphqlFieldMap,
  buildSelection,
  buildNestedSelection,
} from "../../common/graphql/buildGraphqlFields";
import { GOLDEN_STATE_PROJECT_REPORT_FIELDS } from "../../dashboard/graphql";
import { USER_OWNER_FIELDS, USER_SHORT_FIELDS } from "../../users/graphql";

export const PROJECT_GRAPHQL_FIELDS = {
  short: ["id", "name", "status", "entityName"] as const,
  detail: [
    "id",
    "name",
    "description",
    "workspaceId",
    "configuration",
    "dependencyTags",
    "dependencyConfig",
    "labels",
    "status",
    "revisionNumber",
    "resourcesCount",
    "executorsCount",
    "servicesCount",
    "createdAt",
    "updatedAt",
    "entityName",
  ] as const,
  relations: {
    creator: "creator",
    owners: "owners",
    workspace: "workspace",
  } as const,
};

export type ProjectGraphqlShortField =
  | (typeof PROJECT_GRAPHQL_FIELDS.short)[number]
  | typeof PROJECT_GRAPHQL_FIELDS.relations.owners;
export type ProjectGraphqlDetailField =
  (typeof PROJECT_GRAPHQL_FIELDS.detail)[number] | "goldenState";
export type ProjectGraphqlRelationKey =
  keyof typeof PROJECT_GRAPHQL_FIELDS.relations;
export type ProjectGraphqlRelationField =
  (typeof PROJECT_GRAPHQL_FIELDS.relations)[ProjectGraphqlRelationKey];

export const PROJECT_SHORT_FIELDS = `
  ${buildSelection(PROJECT_GRAPHQL_FIELDS.short)}
  ${buildNestedSelection(PROJECT_GRAPHQL_FIELDS.relations.owners, USER_OWNER_FIELDS)}
`;

const WORKSPACE_SHORT_FIELDS = `
  id
  name
  workspaceProvider
`;

/** Maps table column fields to their GraphQL selection strings. */
export const PROJECT_FIELD_MAP: GraphqlFieldMap = {
  workspace: buildNestedSelection(
    PROJECT_GRAPHQL_FIELDS.relations.workspace,
    WORKSPACE_SHORT_FIELDS,
  ),
  // Lists show only the score; the full report is on the detail page.
  goldenState: buildNestedSelection("goldenState", "score"),
};

export const PROJECT_DETAIL_FIELDS = `
  ${buildSelection(PROJECT_GRAPHQL_FIELDS.detail)}
  ${buildNestedSelection("goldenState", GOLDEN_STATE_PROJECT_REPORT_FIELDS)}
  ${buildNestedSelection(PROJECT_GRAPHQL_FIELDS.relations.creator, USER_SHORT_FIELDS)}
  ${buildNestedSelection(PROJECT_GRAPHQL_FIELDS.relations.owners, USER_OWNER_FIELDS)}
  ${buildNestedSelection(PROJECT_GRAPHQL_FIELDS.relations.workspace, WORKSPACE_SHORT_FIELDS)}
`;
