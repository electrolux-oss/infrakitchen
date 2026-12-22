import { SimulationNodeDatum } from "d3-force";

// Each template and its resource count per project, by template id
export type TemplateIndex = Map<
  string,
  {
    id: string;
    name: string;
    projectIds: Set<string>;
    counts: Map<string, number>;
  }
>;

export interface ProjectSummary {
  id: string;
  name: string;
  description?: string | null;
  status?: string | null;
  resourcesCount?: number | null;
  servicesCount?: number | null;
}

export interface GqlLandscapeResource {
  id: string;
  name: string;
  state: string;
  template?: GqlLandscapeProject | null;
  parents?: { id: string }[] | null;
  integrationIds?: { id: string }[] | null;
  project?: { id: string; name: string } | null;
  sourceCodeVersion?: {
    id: string;
    lifecycleState?: string | null;
    sourceCode?: GqlLandscapeRepository | null;
  } | null;
}

export interface GqlLandscapeProject {
  id: string;
  name: string;
}

export interface GqlLandscapeRepository {
  id: string;
  identifier: string;
  sourceCodeProvider?: string | null;
  integration?: { id: string } | null;
}

export interface GqlLandscapeIntegration extends GqlLandscapeProject {
  integrationProvider?: string | null;
}

export interface GqlLandscapeTemplateSource {
  id: string;
  template?: GqlLandscapeProject | null;
  sourceCode?: GqlLandscapeRepository | null;
}

export interface GqlLandscapeService extends GqlLandscapeProject {
  project?: GqlLandscapeProject | null;
  sourceCode: GqlLandscapeRepository | null;
}

export type NodeKind =
  | "project"
  | "resource"
  | "cloud_object"
  | "service"
  | "repository"
  | "template"
  | "integration";

export interface LandscapeNodeData {
  kind: NodeKind;
  category: Category;
  name: string;
  templateName?: string;
  lifecycleState?: string | null;
  /** Brand icon shown inside the node, for integrations and repositories. */
  provider?: string;
  state: string;
  radius: number;
}

export interface LandscapeNode {
  id: string;
  position: { x: number; y: number };
  data: LandscapeNodeData;
}

export interface SimNode extends SimulationNodeDatum {
  id: string;
  kind: NodeKind;
  radius: number;
  group?: string;
}

export interface Link {
  source: string;
  target: string;
}

export interface Layout {
  nodes: (SimNode & { x: number; y: number })[];
  links: Link[];
  resources: Map<string, GqlLandscapeResource>;
  projects: Map<string, GqlLandscapeProject>;
  services: Map<string, GqlLandscapeService>;
  repositories: Map<string, GqlLandscapeRepository>;
  templates: Map<string, GqlLandscapeProject>;
  integrations: Map<string, GqlLandscapeIntegration>;
}

export interface LandscapeData {
  resources: GqlLandscapeResource[];
  projects: GqlLandscapeProject[];
  services: GqlLandscapeService[];
  repositories: GqlLandscapeRepository[];
  templates: GqlLandscapeProject[];
  templateSources: GqlLandscapeTemplateSource[];
  integrations: GqlLandscapeIntegration[];
}

export type Category = NodeKind;

export type GroupBy = "project" | "template" | "none";

export const CATEGORIES: { key: Category; label: string; color: string }[] = [
  { key: "repository", label: "Code Repository", color: "hsl(25, 85%, 52%)" },
  {
    key: "integration",
    label: "Integration",
    color: "hsl(190, 70%, 42%)",
  },
  { key: "project", label: "Project", color: "hsl(280, 60%, 55%)" },
  { key: "resource", label: "Resource", color: "hsl(215, 80%, 55%)" },
  { key: "cloud_object", label: "Cloud Piece", color: "hsl(172, 65%, 45%)" },
  { key: "service", label: "Service", color: "hsl(150, 55%, 42%)" },
  { key: "template", label: "Template", color: "hsl(340, 70%, 58%)" },
];

export const CATEGORY_COLOR = Object.fromEntries(
  CATEGORIES.map((c) => [c.key, c.color]),
) as Record<Category, string>;

export const ENTITY_TYPE: Record<NodeKind, string> = {
  project: "project",
  resource: "resource",
  cloud_object: "resource",
  service: "service",
  repository: "source_code",
  template: "template",
  integration: "integration",
};

export const lifecycleAlert = (state?: string | null) => {
  const value = state?.toLowerCase();
  return value === "deprecated" || value === "archived" ? value : undefined;
};

/** What puts a node under "Needs attention"; keep in step with the alert rules. */
export const ATTENTION_RULES = "a deprecated or archived template version";
