import {
  forceCollide,
  forceLink,
  forceManyBody,
  forceRadial,
  forceSimulation,
  forceX,
  forceY,
  SimulationLinkDatum,
  SimulationNodeDatum,
} from "d3-force";

export interface LayoutRequest {
  /**
   * Nodes sharing a group (their project) settle into the same island; `ring`
   * nodes (templates, integrations, repositories) settle on a ring around them.
   */
  nodes: { id: string; radius: number; group?: string; ring?: boolean }[];
  links: { source: string; target: string }[];
  ticks: number;
}

export interface SimNode extends SimulationNodeDatum {
  id: string;
  radius: number;
  group?: string;
  ring?: boolean;
}

/** Packs groups on a spiral, sized by area, so islands don't overlap. */
function groupCenters(nodes: { radius: number; group?: string }[]): {
  centers: Map<string, { x: number; y: number }>;
  extent: number;
} {
  const areas = new Map<string, number>();
  for (const n of nodes) {
    if (!n.group) continue;
    const r = n.radius + 8;
    areas.set(n.group, (areas.get(n.group) ?? 0) + Math.PI * r * r);
  }
  const centers = new Map<string, { x: number; y: number }>();
  let used = 0;
  let extent = 0;
  const sorted = [...areas].sort((a, b) => b[1] - a[1]);
  sorted.forEach(([group, area], i) => {
    // Golden angle spreads groups evenly around the middle
    const angle = i * 2.399963;
    const dist = Math.sqrt((used + area / 2) / Math.PI) * 1.4;
    centers.set(group, {
      x: Math.cos(angle) * dist,
      y: Math.sin(angle) * dist,
    });
    used += area;
    extent = Math.max(extent, dist + Math.sqrt(area / Math.PI));
  });
  return { centers, extent };
}

/**
 * Aims each ring node at the point of the ring facing the islands it links to,
 * so hubs sit next to their projects instead of all piling up on one side.
 */
function ringTargets<N extends SimNode>(
  nodes: N[],
  links: SimulationLinkDatum<N>[],
  centers: Map<string, { x: number; y: number }>,
  ringRadius: number,
  id: (n: N) => string | number,
): Map<N, { x: number; y: number }> {
  const byId = new Map(nodes.map((n) => [id(n), n]));
  const resolve = (end: N | string | number) =>
    typeof end === "object" ? end : byId.get(end);
  const sums = new Map<N, { x: number; y: number }>();
  const add = (hub: N, other: N) => {
    const c = other.group ? centers.get(other.group) : undefined;
    if (!hub.ring || !c) return;
    const sum = sums.get(hub) ?? { x: 0, y: 0 };
    sum.x += c.x;
    sum.y += c.y;
    sums.set(hub, sum);
  };
  for (const l of links) {
    const a = resolve(l.source);
    const b = resolve(l.target);
    if (!a || !b) continue;
    add(a, b);
    add(b, a);
  }
  const targets = new Map<N, { x: number; y: number }>();
  let rank = 0;
  for (const [hub, { x, y }] of sums) {
    const length = Math.hypot(x, y);
    if (length < 1e-6) continue;
    // Staggered radii give hubs facing the same way room to spread
    const radius = ringRadius + (rank++ % 3) * 30;
    targets.set(hub, { x: (x / length) * radius, y: (y / length) * radius });
  }
  return targets;
}

export function createSimulation<N extends SimNode>(
  nodes: N[],
  links: SimulationLinkDatum<N>[],
  id?: (n: N) => string | number,
) {
  const { centers, extent } = groupCenters(nodes);
  const ringRadius = extent * 1.2 + 60;
  const link = forceLink<N, SimulationLinkDatum<N>>(links)
    .distance(60)
    .strength((l) => {
      if (!centers.size) return 0.8;
      const { source, target } = l as { source: N; target: N };
      // Links across islands (to shared templates, integrations) stay loose
      return source.group && source.group === target.group ? 0.8 : 0.03;
    });
  if (id) link.id(id);
  const targets = ringTargets(
    nodes,
    links,
    centers,
    ringRadius,
    id ?? ((n) => n.id),
  );
  const pull = (axis: "x" | "y") => (n: N) =>
    n.group
      ? (centers.get(n.group)?.[axis] ?? 0)
      : (targets.get(n)?.[axis] ?? 0);
  const gravity = (n: N) => (n.group ? 0.2 : targets.has(n) ? 0.5 : 0.05);
  return (
    forceSimulation(nodes)
      .force("link", link)
      // Distant nodes barely repel, which keeps big graphs fast to settle
      .force("charge", forceManyBody().strength(-220).distanceMax(400))
      // Gravity keeps unlinked resources near the cluster, like Obsidian orphans
      .force("x", forceX<N>(pull("x")).strength(gravity))
      .force("y", forceY<N>(pull("y")).strength(gravity))
      // Hubs shared by projects sit outside the islands, not among them
      .force(
        "ring",
        forceRadial<N>(ringRadius, 0, 0).strength((n) =>
          centers.size && n.ring ? 0.6 : 0,
        ),
      )
      .force(
        "collide",
        forceCollide<N>().radius((n) => n.radius + (n.ring ? 20 : 8)),
      )
  );
}

/** Force-directed layout, run to rest. Returns x, y of each node in order. */
export function runSimulation({
  nodes,
  links,
  ticks,
}: LayoutRequest): Float64Array {
  const simNodes: SimNode[] = nodes.map((n) => ({ ...n }));
  const simLinks: SimulationLinkDatum<SimNode>[] = links.map((l) => ({ ...l }));
  createSimulation(simNodes, simLinks, (n) => n.id)
    .stop()
    .tick(ticks);

  const positions = new Float64Array(simNodes.length * 2);
  simNodes.forEach((n, i) => {
    positions[i * 2] = n.x ?? 0;
    positions[i * 2 + 1] = n.y ?? 0;
  });
  return positions;
}
