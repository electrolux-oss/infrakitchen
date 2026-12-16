import { GqlIntegrationShort } from "../../integrations/graphql";
import { GqlProjectShort } from "../../projects/graphql";
import { GqlSecret } from "../../secrets/graphql";
import { GqlSourceCodeVersionShort } from "../../source_code_versions/graphql";
import { GqlStorage } from "../../storages/graphql";
import { GqlTemplateShort } from "../../templates/graphql";
import type { ToolShort } from "../../tools/types";
import { GqlUserShort } from "../../users/graphql";
import type { GqlWorkerTemplateShort } from "../../worker_templates/graphql/transforms";
import { GqlWorkspaceShort } from "../../workspaces/graphql";

import type {
  ResourceGraphqlShortField,
  ResourceGraphqlDetailField,
  ResourceGraphqlRelationField,
} from "./fragments";

type GqlResourceShortFieldTypes = {
  id: string;
  name: string;
  state: string;
  status: string;
  isFavorite: boolean;
  entityName: string;
};

export type GqlResourceShort = Pick<
  GqlResourceShortFieldTypes,
  ResourceGraphqlShortField
> & {
  template: GqlTemplateShort;
};

type GqlResourceDetailFieldTypes = {
  id: string;
  name: string;
  description: string;
  abstract: boolean;
  revisionNumber: number;
  storagePath: string | null;
  variables: Array<Record<string, any>> | null;
  outputs: Array<Record<string, any>> | null;
  dependencyTags: Array<Record<string, any>> | null;
  dependencyConfig: Array<Record<string, any>> | null;
  state: string;
  status: string;
  createdAt: string;
  updatedAt: string;
  labels: string[] | null;
  isFavorite: boolean;
  entityName: string;
};

type GqlResourceDrift = {
  status: string;
  checkedAt: string;
  firstDetectedAt: string | null;
  /** checks that failed in a row since the last successful one */
  consecutiveFailures: number;
  lastError: string | null;
  lastErrorAt: string | null;
};

type GqlResourceRelationFieldTypes = {
  drift: GqlResourceDrift | null;
  template: GqlTemplateShort | null;
  sourceCodeVersion: GqlSourceCodeVersionShort | null;
  integrationIds: GqlIntegrationShort[] | null;
  secretIds: GqlSecret[] | null;
  storage: GqlStorage | null;
  tool: ToolShort | null;
  workerTemplate: GqlWorkerTemplateShort | null;
  creator: GqlUserShort | null;
  tempState: GqlResourceTempState | null;
  scheduledActions: GqlScheduledResourceAction[] | null;
  parents: GqlResourceShort[] | null;
  children: GqlResourceShort[] | null;
  workspace: GqlWorkspaceShort | null;
  project: GqlProjectShort | null;
};

type GqlResourceFieldTypes = GqlResourceDetailFieldTypes &
  GqlResourceRelationFieldTypes;

export type GqlResource = Pick<
  GqlResourceFieldTypes,
  ResourceGraphqlDetailField | ResourceGraphqlRelationField
>;

export type GqlResourceOptional = Partial<GqlResource> &
  Pick<GqlResourceShortFieldTypes, "id" | "name" | "entityName">;

export interface GqlResourceTempState {
  resourceId: string;
  value: Record<string, any>;
  createdBy: string;
  createdAt: string;
  updatedAt: string;
}

export interface GqlResourceTreeNode {
  id: string;
  templateId: string;
  name: string;
  state: string;
  status: string;
  templateName: string;
  nodeId: string;
  children: GqlResourceTreeNode[];
}

export interface GqlResourceCascadeNode {
  resourceId: string;
  name: string;
  depth: number;
  included: boolean;
  reason: string | null;
  /** Has unreviewed changes; the run uses the approved configuration. */
  pendingChanges: boolean;
}

export interface GqlScheduledResourceAction {
  id: string;
  entityId: string;
  entity: string;
  action: string;
  runAt: string;
  cron: string | null;
  timezone: string | null;
  status: string;
  error: string | null;
  createdAt: string;
  updatedAt: string;
  creator?: GqlUserShort | null;
  entityData?: { id?: string; name?: string; entityName?: string } | null;
}
