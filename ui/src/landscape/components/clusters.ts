import type { GraphLink, GraphNode } from "./graphTypes";

export const CLUSTER_PREFIX = "cluster:";
/** Groups smaller than this aren't worth collapsing. */
const MIN_GROUP_SIZE = 5;

export interface NodeGroup {
  key: string;
  name: string;
}

/**
 * Collapses each group of nodes into one cluster node, except groups listed
 * in `expanded`. Links are rerouted to the clusters. A group whose key is the
 * id of a node (its template) gets its cluster beside that node, towards the
 * members; otherwise the cluster sits at the members' centroid.
 */
export function clusterGraph(
  nodes: GraphNode[],
  links: GraphLink[],
  groupOf: Map<string, NodeGroup>,
  expanded: Set<string>,
): { nodes: GraphNode[]; links: GraphLink[] } {
  const groups = new Map<string, { name: string; members: GraphNode[] }>();
  for (const n of nodes) {
    const group = groupOf.get(n.id);
    if (!group) continue;
    const entry = groups.get(group.key) ?? { name: group.name, members: [] };
    entry.members.push(n);
    groups.set(group.key, entry);
  }

  const byId = new Map(nodes.map((n) => [n.id, n]));
  const clusterOf = new Map<string, string>();
  const clusters: GraphNode[] = [];
  for (const [key, { name, members }] of groups) {
    if (members.length < MIN_GROUP_SIZE || expanded.has(key)) continue;
    const id = `${CLUSTER_PREFIX}${key}`;
    for (const m of members) clusterOf.set(m.id, id);
    const radius = Math.min(36, 8 + Math.sqrt(members.length) * 3);
    let x = members.reduce((sum, m) => sum + m.x, 0) / members.length;
    let y = members.reduce((sum, m) => sum + m.y, 0) / members.length;
    const anchor = byId.get(key);
    if (anchor) {
      // Members ring their anchor, so push out far enough not to hide it
      let dx = x - anchor.x;
      let dy = y - anchor.y;
      let length = Math.hypot(dx, dy);
      if (length < 1) {
        const angle = [...key].reduce((h, c) => h * 31 + c.charCodeAt(0), 7);
        dx = Math.cos(angle);
        dy = Math.sin(angle);
        length = 1;
      }
      const reach = anchor.radius + radius + 8;
      x = anchor.x + (dx / length) * reach;
      y = anchor.y + (dy / length) * reach;
    }
    clusters.push({
      id,
      x,
      y,
      radius,
      color: members[0].color,
      category: members[0].category,
      name: `${name} (${members.length})`,
      count: members.length,
    });
  }
  if (!clusters.length) return { nodes, links };

  const seen = new Set<string>();
  const merged: GraphLink[] = [];
  for (const l of links) {
    const source = clusterOf.get(l.source) ?? l.source;
    const target = clusterOf.get(l.target) ?? l.target;
    const key = `${source}->${target}`;
    if (source === target || seen.has(key)) continue;
    seen.add(key);
    merged.push({ source, target });
  }
  return {
    nodes: [...nodes.filter((n) => !clusterOf.has(n.id)), ...clusters],
    links: merged,
  };
}
