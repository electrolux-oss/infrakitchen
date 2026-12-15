import type { NodeGroup } from "./components/clusters";
import type { GraphLink, GraphNode } from "./components/graphTypes";
import {
  CATEGORY_COLOR,
  lifecycleAlert,
  type GroupBy,
  type LandscapeData,
  type LandscapeNode,
  type Layout,
} from "./types";

/** The group each node collapses into for the chosen mode. */
export function buildGroups(
  layout: Layout | undefined,
  groupBy: GroupBy,
): Map<string, NodeGroup> {
  const groups = new Map<string, NodeGroup>();
  if (!layout || groupBy === "none") return groups;
  if (groupBy === "project") {
    for (const e of [
      ...layout.resources.values(),
      ...layout.services.values(),
    ]) {
      if (e.project) {
        groups.set(e.id, { key: e.project.id, name: e.project.name });
      }
    }
    return groups;
  }
  // Only leaf resources group by template; parents stay visible
  const parents = new Set(
    [...layout.resources.values()].flatMap((r) =>
      (r.parents ?? []).map((p) => p.id),
    ),
  );
  for (const r of layout.resources.values()) {
    if (!parents.has(r.id) && r.template) {
      groups.set(r.id, { key: r.template.id, name: r.template.name });
    }
  }
  return groups;
}

/** Group keys to show expanded: the user's, plus those holding a node to reveal. */
export function expandedGroupKeys(
  expanded: Set<string>,
  groups: Map<string, NodeGroup>,
  revealIds: Iterable<string>,
): Set<string> {
  const keys = new Set(expanded);
  for (const id of revealIds) {
    const group = groups.get(id);
    if (group) keys.add(group.key);
  }
  return keys;
}

/**
 * Only the alerted nodes and the non-resource nodes they connect to (project,
 * template, ...). Other resources, such as an alerted parent's children, are
 * noise.
 */
export function filterNeedsAttention(
  nodes: GraphNode[],
  links: GraphLink[],
): { nodes: GraphNode[]; links: GraphLink[] } {
  const alerted = new Set(nodes.filter((n) => n.alert).map((n) => n.id));
  const keep = new Set(alerted);
  const context = new Set(
    nodes.filter((n) => n.category !== "resource").map((n) => n.id),
  );
  for (const l of links) {
    if (alerted.has(l.source) && context.has(l.target)) keep.add(l.target);
    if (alerted.has(l.target) && context.has(l.source)) keep.add(l.source);
  }
  return {
    nodes: nodes.filter((n) => keep.has(n.id)),
    links: links.filter((l) => keep.has(l.source) && keep.has(l.target)),
  };
}

/** Unchecked templates drop out along with their resources. */
export function withoutExcludedTemplates(
  data: LandscapeData,
  excludedTemplates: Set<string>,
): LandscapeData {
  if (!excludedTemplates.size) return data;
  const hidden = (t?: { id: string } | null) =>
    t !== undefined && t !== null && excludedTemplates.has(t.id);
  const resources = data.resources.filter((r) => !hidden(r.template));
  const templateSources = data.templateSources.filter(
    (v) => !hidden(v.template),
  );
  // Repositories and integrations only stay while something shown uses them
  const repositoryIds = new Set<string>();
  for (const e of resources) {
    const repo = e.sourceCodeVersion?.sourceCode;
    if (repo) repositoryIds.add(repo.id);
  }
  for (const v of templateSources) {
    if (v.sourceCode) repositoryIds.add(v.sourceCode.id);
  }
  const repositories = data.repositories.filter((c) => repositoryIds.has(c.id));
  const integrationIds = new Set<string>();
  for (const r of resources) {
    for (const i of r.integrationIds ?? []) integrationIds.add(i.id);
  }
  for (const c of repositories) {
    if (c.integration) integrationIds.add(c.integration.id);
  }
  return {
    ...data,
    resources,
    // Services don't link to templates, so they'd float unattached
    services: [],
    templateSources,
    repositories,
    integrations: data.integrations.filter((i) => integrationIds.has(i.id)),
  };
}

/** Graph nodes, with the details the graph uses. */
export function toLandscapeNodes(layout: Layout): LandscapeNode[] {
  return layout.nodes.map((n) => {
    const resource = layout.resources.get(n.id);
    const project = layout.projects.get(n.id);
    const service = layout.services.get(n.id);
    const repository = layout.repositories.get(n.id);
    const template = layout.templates.get(n.id);
    const integration = layout.integrations.get(n.id);
    return {
      id: n.id,
      position: { x: n.x - n.radius, y: n.y - n.radius },
      data: {
        kind: n.kind,
        category: n.kind,
        name:
          (resource ?? service ?? project ?? template ?? integration)?.name ??
          repository?.identifier ??
          n.id,
        templateName: resource?.template?.name,
        lifecycleState: resource?.sourceCodeVersion?.lifecycleState,
        provider:
          integration?.integrationProvider ??
          repository?.sourceCodeProvider ??
          undefined,
        state: resource?.state ?? "",
        radius: n.radius,
      },
    };
  });
}

/** The renderer's view of the nodes. */
export function toCanvasNodes(nodes: LandscapeNode[]): GraphNode[] {
  return nodes.map((n) => ({
    id: n.id,
    x: n.position.x + n.data.radius,
    y: n.position.y + n.data.radius,
    radius: n.data.radius,
    color: CATEGORY_COLOR[n.data.category],
    category: n.data.category,
    name: n.data.name,
    subtitle: n.data.templateName,
    provider: n.data.provider,
    inactive:
      n.data.kind === "resource" && n.data.state.toLowerCase() === "destroyed",
    alert: lifecycleAlert(n.data.lifecycleState),
  }));
}
