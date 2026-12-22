import {
  forceCollide,
  forceLink,
  forceManyBody,
  forceSimulation,
  type SimulationLinkDatum,
  type SimulationNodeDatum,
} from "d3-force";

import type { GraphLink, GraphNode } from "./components/graphTypes";
import { CATEGORY_COLOR } from "./types";

export const PIECE_PREFIX = "piece:";

export const UNIT_PIECES_QUERY = `
  query UnitPieces($unitKind: ObservedUnitKind!, $unitId: UUID!) {
    observedUnitGraph(unitKind: $unitKind, unitId: $unitId) {
      snapshot { internalEdges { src dst } }
      ownedObjects { mode address objectType }
      readObjects { mode address objectType }
      outboundEdges { dstUnitId evidence { srcAddress dstAddress } }
      inboundEdges { srcUnitId evidence { srcAddress dstAddress } }
    }
  }
`;

export interface UnitPieces {
  snapshot: { internalEdges: { src: string; dst: string }[] } | null;
  ownedObjects: { mode: string; address: string; objectType: string }[];
  readObjects: { mode: string; address: string; objectType: string }[];
  outboundEdges: {
    dstUnitId: string;
    evidence: { srcAddress: string; dstAddress: string | null }[];
  }[];
  inboundEdges: {
    srcUnitId: string;
    evidence: { srcAddress: string; dstAddress: string | null }[];
  }[];
}

/** `module.a["x"].aws_s3_bucket.b[0]` -> `module.a.aws_s3_bucket.b` */
const configAddress = (address: string) =>
  address
    .replace(/ \(deposed .*\)$/, "")
    .replace(/\[(?:\d+|"(?:[^"\\]|\\.)*")\]/g, "");

export const pieceId = (unitId: string, address: string) =>
  `${PIECE_PREFIX}${unitId}:${configAddress(address)}`;

export interface Piece {
  id: string;
  name: string;
  objectType: string;
  isData?: boolean;
}

export type ResolvedLinkKind =
  "declared" | "declared_unobserved" | "observed" | "internal";

export interface ResolvedLink {
  source: string;
  target: string;
  kind: ResolvedLinkKind;
}

/**
 * One unit's managed pieces (plus any `data` sources that participate in
 * cross-unit reads), linked by transitively reduced internal dependencies.
 */
export function unitPieceGraph(
  unitId: string,
  data: UnitPieces,
): { pieces: Piece[]; links: GraphLink[] } {
  const pieces = new Map<string, Piece>();
  for (const obj of data.ownedObjects) {
    if (obj.mode !== "managed") continue;
    const id = pieceId(unitId, obj.address);
    if (pieces.has(id)) continue;
    pieces.set(id, {
      id,
      name: configAddress(obj.address).split(".").slice(-1)[0],
      objectType: obj.objectType,
      isData: false,
    });
  }

  // Include `data` blocks that actually participate in outbound cross-unit reads
  const outboundSrcIds = new Set<string>();
  for (const edge of data.outboundEdges ?? []) {
    for (const ev of edge.evidence) {
      outboundSrcIds.add(pieceId(unitId, ev.srcAddress));
    }
  }
  for (const obj of data.readObjects ?? []) {
    if (obj.mode !== "data") continue;
    const id = pieceId(unitId, obj.address);
    if (!outboundSrcIds.has(id) || pieces.has(id)) continue;
    pieces.set(id, {
      id,
      name: configAddress(obj.address).split(".").slice(-1)[0],
      objectType: `data.${obj.objectType}`,
      isData: true,
    });
  }

  const links: GraphLink[] = [];
  const hasParent = new Set<string>();
  const edges = (data.snapshot?.internalEdges ?? [])
    .map(({ src, dst }): [string, string] => [
      `${PIECE_PREFIX}${unitId}:${src}`,
      `${PIECE_PREFIX}${unitId}:${dst}`,
    ])
    .filter(([s, t]) => s !== t && pieces.has(s) && pieces.has(t));
  for (const [s, t] of transitiveReduction(edges)) {
    links.push({ source: s, target: t });
    hasParent.add(s);
  }
  for (const id of pieces.keys()) {
    if (!hasParent.has(id)) links.push({ source: unitId, target: id });
  }
  return { pieces: [...pieces.values()], links };
}

/**
 * Resolves container-level declared links against exact observed evidence from
 * expanded units:
 * - Neither side expanded -> keep container link (`declared`).
 * - At least one side expanded and exact evidence exists between those units ->
 *   replace the container link with piece-level link(s) (`observed`).
 * - At least one side expanded and no observed evidence exists -> keep a dashed
 *   container link (`declared_unobserved`).
 */
export function resolveCrossUnitLinks(
  declaredLinks: GraphLink[],
  visibleUnitIds: Set<string>,
  expanded: Map<string, UnitPieces>,
  pieceIds: Set<string>,
): ResolvedLink[] {
  if (!expanded.size) {
    return declaredLinks.map((l) => ({ ...l, kind: "declared" }));
  }

  // Gather deduplicated evidence tuples between visible units from both
  // outboundEdges and inboundEdges of all expanded units
  const evidenceByPair = new Map<
    string,
    {
      srcUnitId: string;
      srcAddress: string;
      dstUnitId: string;
      dstAddress: string | null;
    }[]
  >();
  const seenEv = new Set<string>();
  const pairKey = (a: string, b: string) => (a < b ? `${a}|${b}` : `${b}|${a}`);

  const record = (
    srcUnitId: string,
    srcAddress: string,
    dstUnitId: string,
    dstAddress: string | null,
  ) => {
    if (srcUnitId === dstUnitId) return;
    if (!visibleUnitIds.has(srcUnitId) || !visibleUnitIds.has(dstUnitId))
      return;
    const dedup = `${srcUnitId}:${configAddress(srcAddress)}->${dstUnitId}:${dstAddress ? configAddress(dstAddress) : ""}`;
    if (seenEv.has(dedup)) return;
    seenEv.add(dedup);
    const pk = pairKey(srcUnitId, dstUnitId);
    const list = evidenceByPair.get(pk) ?? [];
    list.push({ srcUnitId, srcAddress, dstUnitId, dstAddress });
    evidenceByPair.set(pk, list);
  };

  for (const [unitId, data] of expanded) {
    for (const edge of data.outboundEdges ?? []) {
      for (const ev of edge.evidence) {
        record(unitId, ev.srcAddress, edge.dstUnitId, ev.dstAddress);
      }
    }
    for (const edge of data.inboundEdges ?? []) {
      for (const ev of edge.evidence) {
        record(edge.srcUnitId, ev.srcAddress, unitId, ev.dstAddress);
      }
    }
  }

  const out: ResolvedLink[] = [];
  const emitted = new Set<string>();
  const push = (source: string, target: string, kind: ResolvedLinkKind) => {
    if (source === target) return;
    const k = `${source}->${target}`;
    if (emitted.has(k)) return;
    emitted.add(k);
    out.push({ source, target, kind });
  };

  const handledPairs = new Set<string>();
  for (const l of declaredLinks) {
    const aExp = expanded.has(l.source);
    const bExp = expanded.has(l.target);
    if (!aExp && !bExp) {
      push(l.source, l.target, "declared");
      continue;
    }
    const pk = pairKey(l.source, l.target);
    handledPairs.add(pk);
    const evs = evidenceByPair.get(pk);
    if (!evs || !evs.length) {
      push(l.source, l.target, "declared_unobserved");
      continue;
    }
    for (const ev of evs) {
      const sPiece = pieceId(ev.srcUnitId, ev.srcAddress);
      const dPiece = ev.dstAddress
        ? pieceId(ev.dstUnitId, ev.dstAddress)
        : null;
      const src =
        expanded.has(ev.srcUnitId) && pieceIds.has(sPiece)
          ? sPiece
          : ev.srcUnitId;
      const dst =
        dPiece && expanded.has(ev.dstUnitId) && pieceIds.has(dPiece)
          ? dPiece
          : ev.dstUnitId;
      push(src, dst, "observed");
    }
  }

  // Also emit observed piece links between visible units that had no declared link
  for (const [pk, evs] of evidenceByPair) {
    if (handledPairs.has(pk)) continue;
    for (const ev of evs) {
      const sPiece = pieceId(ev.srcUnitId, ev.srcAddress);
      const dPiece = ev.dstAddress
        ? pieceId(ev.dstUnitId, ev.dstAddress)
        : null;
      const src =
        expanded.has(ev.srcUnitId) && pieceIds.has(sPiece)
          ? sPiece
          : ev.srcUnitId;
      const dst =
        dPiece && expanded.has(ev.dstUnitId) && pieceIds.has(dPiece)
          ? dPiece
          : ev.dstUnitId;
      push(src, dst, "observed");
    }
  }

  return out;
}

const MAX_REDUCTION_NODES = 200;
const MAX_REDUCTION_EDGES = 1500;

/** Drops edges implied by a longer path, e.g. a→c when a→b→c exists (bounded for large states). */
function transitiveReduction(edges: [string, string][]): [string, string][] {
  const out = new Map<string, Set<string>>();
  let dedupCount = 0;
  for (const [s, t] of edges) {
    if (s === t) continue;
    let ts = out.get(s);
    if (!ts) {
      ts = new Set();
      out.set(s, ts);
    }
    if (!ts.has(t)) {
      ts.add(t);
      dedupCount += 1;
    }
  }
  if (out.size > MAX_REDUCTION_NODES || dedupCount > MAX_REDUCTION_EDGES) {
    return [...out].flatMap(([s, ts]) =>
      [...ts].map((t): [string, string] => [s, t]),
    );
  }
  const reachableVia = (from: string, target: string) => {
    const stack = [...(out.get(from) ?? [])].filter((n) => n !== target);
    const seen = new Set(stack);
    while (stack.length) {
      const n = stack.pop()!;
      if (n === target) return true;
      for (const m of out.get(n) ?? []) {
        if (!seen.has(m)) {
          seen.add(m);
          stack.push(m);
        }
      }
    }
    return false;
  };
  return [...out].flatMap(([s, ts]) =>
    [...ts]
      .filter((t) => !reachableVia(s, t))
      .map((t): [string, string] => [s, t]),
  );
}

type SimNode = SimulationNodeDatum & { id: string };

/**
 * Adds each expanded unit's pieces as ordinary nodes linked to their unit,
 * to each other and to pieces/units they reference. Only the new nodes are laid out.
 */
export function expandUnits(
  nodes: GraphNode[],
  links: GraphLink[],
  expanded: Map<string, UnitPieces>,
): { nodes: GraphNode[]; links: GraphLink[] } {
  if (!expanded.size) return { nodes, links };

  const byId = new Map(nodes.map((n) => [n.id, n]));
  const pieces: GraphNode[] = [];
  const newLinks: GraphLink[] = [];

  for (const [unitId, data] of expanded) {
    const unit = byId.get(unitId);
    if (!unit) continue;
    const graph = unitPieceGraph(unitId, data);
    for (const p of graph.pieces) {
      pieces.push({
        id: p.id,
        x: unit.x,
        y: unit.y,
        radius: 4,
        color: CATEGORY_COLOR.cloud_object,
        category: "cloud_object",
        name: p.name,
        subtitle: p.objectType,
      });
    }
    newLinks.push(...graph.links);
  }

  const pieceIds = new Set(pieces.map((p) => p.id));
  const visibleUnitIds = new Set(byId.keys());
  const resolved = resolveCrossUnitLinks(
    links,
    visibleUnitIds,
    expanded,
    pieceIds,
  );

  const pieceLinks = resolved.filter(
    (l) =>
      l.source.startsWith(PIECE_PREFIX) || l.target.startsWith(PIECE_PREFIX),
  );
  layoutPieces(pieces, [...newLinks, ...pieceLinks], byId);
  return {
    nodes: [...nodes, ...pieces],
    links: [
      ...resolved.map(({ source, target }) => ({ source, target })),
      ...newLinks,
    ],
  };
}

function layoutPieces(
  pieces: GraphNode[],
  links: GraphLink[],
  existing: Map<string, GraphNode>,
) {
  const sim = new Map<string, SimNode>();
  pieces.forEach((p, i) => {
    // Spread around the unit so the simulation does not start from one point
    const a = i * 2.4;
    const r = 10 + 3 * Math.sqrt(i);
    sim.set(p.id, {
      id: p.id,
      x: p.x + r * Math.cos(a),
      y: p.y + r * Math.sin(a),
    });
  });
  for (const l of links) {
    for (const id of [l.source, l.target]) {
      const n = existing.get(id);
      if (n && !sim.has(id))
        sim.set(id, { id, x: n.x, y: n.y, fx: n.x, fy: n.y });
    }
  }
  const simLinks: SimulationLinkDatum<SimNode>[] = links.map((l) => ({
    source: l.source,
    target: l.target,
  }));
  forceSimulation([...sim.values()])
    .force(
      "link",
      forceLink<SimNode, SimulationLinkDatum<SimNode>>(simLinks)
        .id((d) => d.id)
        .distance(18),
    )
    .force("charge", forceManyBody().strength(-25))
    .force("collide", forceCollide(7))
    .stop()
    .tick(200);
  for (const p of pieces) {
    const s = sim.get(p.id)!;
    p.x = s.x!;
    p.y = s.y!;
  }
}
