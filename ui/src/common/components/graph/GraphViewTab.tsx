import "@xyflow/react/base.css";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import {
  Edge,
  Handle,
  Node,
  NodeProps,
  OnNodesChange,
  Position,
  ReactFlow,
  ReactFlowProvider,
  useReactFlow,
  useViewportStore,
  Viewport,
  ViewportStore,
} from "@xyflow/react";

import {
  HeroArrowsPointingInIcon,
  HeroArrowsPointingOutIcon,
  HeroViewfinderCircleIcon,
} from "../../../icons";
import {
  resolveCrossUnitLinks,
  UNIT_PIECES_QUERY,
  unitPieceGraph,
  type ResolvedLink,
  type UnitPieces,
} from "../../../landscape/unitPieces";
import { IconButton, Tooltip } from "../../../ui";
import { cn } from "../../../utils/cn";
import { useConfig } from "../../context";
import { fetchEntityTree } from "../tree/fetchEntityTree";
import { DEFAULT_TREE_DEPTH, TreeDepthSelect } from "../tree/TreeDepthSelect";
import { TreeResponse } from "../tree/types";
import {
  CanvasGrid,
  FlowZoomToolbar,
  paintGrid,
} from "../viewers/Wiring/CanvasChrome";

import {
  GRAPH_NODE_HEIGHT,
  GRAPH_NODE_WIDTH,
  GraphNodeData,
  GraphViewNode,
} from "./GraphViewNode";

const GRAPH_MIN_ZOOM = 0.1;
const GRAPH_MAX_ZOOM = 1.5;

/** Below this zoom nodes are plain boxes; the full card is unreadable anyway. */
const DETAIL_ZOOM = 0.55;

const LINK_COLOR = "var(--color-grey-400)";
const ACTIVE_LINK_COLOR = "var(--color-info)";

interface EntityNodeData extends GraphNodeData, Record<string, unknown> {
  /** Another node is active and this one is not its neighbour. */
  dimmed?: boolean;
  /** Expanded container dimensions when cloud pieces are shown inside this resource. */
  expanded?: { width: number; height: number; pieceCount: number };
}

type EntityFlowNode = Node<EntityNodeData, "entity">;

interface PieceNodeData extends Record<string, unknown> {
  name: string;
  objectType: string;
  isData?: boolean;
  highlighted?: boolean;
  dimmed?: boolean;
}

type PieceFlowNode = Node<PieceNodeData, "piece">;
type FlowNode = EntityFlowNode | PieceFlowNode;

const PIECE_WIDTH = 200;
const PIECE_HEIGHT = 40;
const PIECE_COL_GAP = 44;
const PIECE_ROW_GAP = 12;
const CONTAINER_HEADER_HEIGHT = 64;
const CONTAINER_PAD_X = 20;
const CONTAINER_PAD_Y = 16;

interface TreeGraphNode {
  data: GraphNodeData;
  position: { x: number; y: number };
  width: number;
  height: number;
}

const zoomedIn = (s: ViewportStore) => s.transform[2] >= DETAIL_ZOOM;

// Links run from the right middle of a node to the left middle of the next;
// the handles only anchor them
const HIDDEN_HANDLE = {
  opacity: 0,
  pointerEvents: "none" as const,
  minWidth: 0,
  minHeight: 0,
  width: 1,
  height: 1,
  border: 0,
};

function EntityNodeView({ data }: NodeProps<EntityFlowNode>) {
  // Full cards only where they can be read; off-screen nodes are not
  // rendered at all (`onlyRenderVisibleElements`)
  const detail = useViewportStore(zoomedIn);
  if (data.expanded) {
    return (
      <div
        className={cn(
          "box-border rounded-surface border bg-paper/40 transition-opacity duration-150",
          data.highlighted ? "border-info" : "border-divider",
        )}
        style={{
          width: data.expanded.width,
          height: data.expanded.height,
          opacity: data.dimmed ? 0.3 : undefined,
        }}
      >
        <Handle
          type="target"
          position={Position.Left}
          isConnectable={false}
          style={HIDDEN_HANDLE}
        />
        <div
          className="flex items-center justify-between border-b border-divider/60 px-3"
          style={{ height: CONTAINER_HEADER_HEIGHT }}
        >
          <div className="min-w-0">
            <div className="truncate text-sm font-semibold text-fg">
              {data.item.name}
            </div>
            <div className="truncate text-xs text-fg-muted">
              {data.item.templateName ? `${data.item.templateName} · ` : ""}
              {data.expanded.pieceCount} cloud{" "}
              {data.expanded.pieceCount === 1 ? "piece" : "pieces"}
            </div>
          </div>
        </div>
        <Handle
          type="source"
          position={Position.Right}
          isConnectable={false}
          style={HIDDEN_HANDLE}
        />
      </div>
    );
  }
  return (
    <div
      className="transition-opacity duration-150"
      style={{ opacity: data.dimmed ? 0.3 : undefined }}
    >
      <Handle
        type="target"
        position={Position.Left}
        isConnectable={false}
        style={HIDDEN_HANDLE}
      />
      <GraphViewNode data={{ ...data, detail }} />
      <Handle
        type="source"
        position={Position.Right}
        isConnectable={false}
        style={HIDDEN_HANDLE}
      />
    </div>
  );
}

function PieceNodeView({ data }: NodeProps<PieceFlowNode>) {
  return (
    <div
      className={cn(
        "box-border flex flex-col justify-center overflow-hidden rounded-surface border px-2 text-xs transition-opacity duration-150",
        data.isData ? "border-dashed bg-canvas/80" : "bg-paper",
        data.highlighted ? "border-info" : "border-divider",
      )}
      style={{
        width: PIECE_WIDTH,
        height: PIECE_HEIGHT,
        opacity: data.dimmed ? 0.3 : undefined,
      }}
    >
      <Handle
        type="target"
        position={Position.Left}
        isConnectable={false}
        style={HIDDEN_HANDLE}
      />
      <span className="truncate font-semibold text-fg">{data.name}</span>
      <span className="truncate font-mono text-[10px] text-fg-muted">
        {data.objectType}
      </span>
      <Handle
        type="source"
        position={Position.Right}
        isConnectable={false}
        style={HIDDEN_HANDLE}
      />
    </div>
  );
}

const NODE_TYPES = { entity: EntityNodeView, piece: PieceNodeView };
const PRO_OPTIONS = { hideAttribution: true };

const COL_GAP = 80;
const ROW_GAP = 24;

type Link = { source: string; target: string };

/**
 * Flattens the tree into graph nodes and links with a layered (level-order)
 * layout that respects dynamic widths/heights of expanded resource containers
 * so expanded piece graphs never overlap sibling or child resources.
 */
function buildGraph(
  root: TreeResponse,
  entity_name: string,
  containerSizes: Map<string, { width: number; height: number }>,
): { nodes: TreeGraphNode[]; links: Link[] } {
  const nodes: TreeGraphNode[] = [];
  const links = new Map<string, Link>();
  const entities = new Map<string, { node: TreeResponse; depth: number }>();

  const visit = (node: TreeResponse, depth: number, parentId?: string) => {
    const seen = entities.get(node.id);
    if (!seen || seen.depth < depth) entities.set(node.id, { node, depth });
    if (parentId) {
      links.set(`${parentId}->${node.id}`, {
        source: parentId,
        target: node.id,
      });
    }
    node.children?.forEach((child) => visit(child, depth + 1, node.id));
  };

  visit(root, 0);

  const levels: TreeResponse[][] = [];
  entities.forEach(({ node, depth }) => {
    if (!levels[depth]) levels[depth] = [];
    levels[depth].push(node);
  });

  let xCursor = 0;
  levels.forEach((levelNodes, depth) => {
    const dims = levelNodes.map((n) => {
      const sz = containerSizes.get(n.id);
      return {
        node: n,
        width: sz?.width ?? GRAPH_NODE_WIDTH,
        height: sz?.height ?? GRAPH_NODE_HEIGHT,
      };
    });
    const colWidth = Math.max(...dims.map((d) => d.width), GRAPH_NODE_WIDTH);
    const totalHeight =
      dims.reduce((sum, d) => sum + d.height, 0) +
      Math.max(0, dims.length - 1) * ROW_GAP;
    let yCursor = -totalHeight / 2;
    dims.forEach(({ node, width, height }) => {
      nodes.push({
        position: { x: xCursor, y: yCursor },
        width,
        height,
        data: {
          entity_name,
          entity_id: node.id,
          item: node,
          isRoot: depth === 0,
        },
      });
      yCursor += height + ROW_GAP;
    });
    xCursor += colWidth + COL_GAP;
  });

  return { nodes, links: [...links.values()] };
}

export interface GraphViewProps {
  entity_name: string;
  entity_id: string;
}

export const EntityGraphViewTab = (props: GraphViewProps) => (
  <ReactFlowProvider>
    <EntityGraphView {...props} />
  </ReactFlowProvider>
);

/**
 * Read-only view of an entity tree: drag, zoom and highlight only. Node
 * sizes are fixed so nothing is measured, and only visible nodes render.
 */
/**
 * Lays each expanded unit's pieces out in columns to its right, one per
 * dependency depth. Offsets are relative to the unit's position.
 */
/**
 * Lays each expanded unit's pieces out inside its expanded container box,
 * one column per dependency depth. Returns child PieceFlowNodes (with parentId)
 * and the computed container dimensions for each expanded unit.
 */
function buildPieces(expanded: Map<string, UnitPieces>) {
  const pieces: PieceFlowNode[] = [];
  const links: Link[] = [];
  const containerSizes = new Map<
    string,
    { width: number; height: number; pieceCount: number }
  >();

  for (const [unitId, unitData] of expanded) {
    const graph = unitPieceGraph(unitId, unitData);
    if (!graph.pieces.length) continue;

    const depth = new Map(graph.pieces.map((p) => [p.id, 0]));
    const deps = graph.links.filter((l) => l.source !== unitId);
    // Longest path: a piece sits right of what it depends on
    for (let i = 0; i < graph.pieces.length; i++) {
      let changed = false;
      for (const { source, target } of deps) {
        const d = (depth.get(target) ?? 0) + 1;
        if (d > (depth.get(source) ?? 0)) {
          depth.set(source, d);
          changed = true;
        }
      }
      if (!changed) break;
    }

    // Internal piece-to-piece edges only (no synthetic container -> piece edges)
    for (const l of deps) {
      links.push({ source: l.target, target: l.source });
    }

    const columns = new Map<number, typeof graph.pieces>();
    for (const p of graph.pieces) {
      const d = depth.get(p.id) ?? 0;
      columns.set(d, [...(columns.get(d) ?? []), p]);
    }

    const numCols = columns.size;
    const maxRows = Math.max(...[...columns.values()].map((c) => c.length), 1);
    const innerWidth =
      numCols * PIECE_WIDTH + Math.max(0, numCols - 1) * PIECE_COL_GAP;
    const innerHeight =
      maxRows * PIECE_HEIGHT + Math.max(0, maxRows - 1) * PIECE_ROW_GAP;
    const width = Math.max(GRAPH_NODE_WIDTH, CONTAINER_PAD_X * 2 + innerWidth);
    const height = Math.max(
      GRAPH_NODE_HEIGHT,
      CONTAINER_HEADER_HEIGHT + CONTAINER_PAD_Y * 2 + innerHeight,
    );

    containerSizes.set(unitId, {
      width,
      height,
      pieceCount: graph.pieces.length,
    });

    const sortedCols = [...columns.entries()].sort(([a], [b]) => a - b);
    sortedCols.forEach(([, column], colIdx) => {
      const colHeight =
        column.length * PIECE_HEIGHT +
        Math.max(0, column.length - 1) * PIECE_ROW_GAP;
      const yOffset =
        CONTAINER_HEADER_HEIGHT +
        CONTAINER_PAD_Y +
        (innerHeight - colHeight) / 2;
      column.forEach((p, rowIdx) => {
        pieces.push({
          id: p.id,
          type: "piece",
          parentId: unitId,
          extent: "parent",
          width: PIECE_WIDTH,
          height: PIECE_HEIGHT,
          position: {
            x: CONTAINER_PAD_X + colIdx * (PIECE_WIDTH + PIECE_COL_GAP),
            y: yOffset + rowIdx * (PIECE_HEIGHT + PIECE_ROW_GAP),
          },
          data: {
            name: p.name,
            objectType: p.objectType,
            isData: p.isData,
          },
        });
      });
    });
  }
  return { pieces, links, containerSizes };
}

function EntityGraphView({ entity_id, entity_name }: GraphViewProps) {
  const { ikApi, globalConfig } = useConfig();
  const observedGraphEnabled = Boolean(globalConfig?.observed_graph);
  const [tree, setTree] = useState<TreeResponse>();
  const [fullscreen, setFullscreen] = useState(false);
  const [depth, setDepth] = useState<number>(DEFAULT_TREE_DEPTH);
  // Panning and zooming repaint the grid directly, without a re-render
  const gridRef = useRef<HTMLDivElement>(null);
  const flow = useReactFlow<FlowNode>();

  useEffect(() => {
    fetchEntityTree(ikApi, entity_name, entity_id, "children", depth).then(
      setTree,
    );
  }, [entity_id, entity_name, ikApi, depth]);

  // Double-clicking a resource expands it into a container holding its cloud pieces
  const [expanded, setExpanded] = useState<Map<string, UnitPieces>>(
    () => new Map(),
  );
  useEffect(() => {
    setExpanded(new Map());
  }, [tree]);

  const pieceGraph = useMemo(() => buildPieces(expanded), [expanded]);
  const data = useMemo(
    () =>
      tree
        ? buildGraph(tree, entity_name, pieceGraph.containerSizes)
        : { nodes: [], links: [] },
    [tree, entity_name, pieceGraph.containerSizes],
  );

  const [hoveredId, setHoveredId] = useState<string | null>(null);
  const [pinnedId, setPinnedId] = useState<string | null>(null);
  // Hover wins while it lasts; otherwise the clicked (pinned) node stays highlighted.
  const activeId = hoveredId ?? pinnedId;

  /** Fit every node in view, never zooming in past 100%. */
  const fit = useCallback(async () => {
    // Let the store pick up new nodes first
    await new Promise((resolve) => requestAnimationFrame(resolve));
    await flow.fitView({ padding: "2.4%", maxZoom: 1 });
  }, [flow]);

  const toggleExpanded = useCallback(
    async (unitId: string) => {
      if (!observedGraphEnabled) return;
      if (expanded.has(unitId)) {
        setExpanded((cur) => {
          const next = new Map(cur);
          next.delete(unitId);
          return next;
        });
        return;
      }
      const res = await ikApi.graphqlRequest<{
        observedUnitGraph: UnitPieces | null;
      }>(UNIT_PIECES_QUERY, { unitKind: "RESOURCE", unitId });
      const unitPieces = res.observedUnitGraph;
      if (!unitPieces) return;
      setExpanded((cur) => new Map(cur).set(unitId, unitPieces));
    },
    [ikApi, expanded, observedGraphEnabled],
  );

  const links = useMemo<ResolvedLink[]>(() => {
    const visibleUnitIds = new Set(data.nodes.map((n) => n.data.entity_id));
    const pieceIds = new Set(pieceGraph.pieces.map((p) => p.id));
    const cross = resolveCrossUnitLinks(
      data.links,
      visibleUnitIds,
      expanded,
      pieceIds,
    );
    const internal: ResolvedLink[] = pieceGraph.links.map((l) => ({
      ...l,
      kind: "internal",
    }));
    return [...cross, ...internal];
  }, [data, pieceGraph, expanded]);

  // Re-layout entities + child pieces whenever the tree or expanded containers change
  const [nodes, setNodes] = useState<FlowNode[]>([]);
  useEffect(() => {
    const entityNodes: EntityFlowNode[] = data.nodes.map((n) => ({
      id: n.data.entity_id,
      type: "entity",
      position: n.position,
      width: n.width,
      height: n.height,
      data: {
        ...n.data,
        expanded: pieceGraph.containerSizes.get(n.data.entity_id),
      },
    }));
    const validParents = new Set(entityNodes.map((n) => n.id));
    const childPieces = pieceGraph.pieces.filter(
      (p) => p.parentId && validParents.has(p.parentId),
    );
    setNodes([...entityNodes, ...childPieces]);
    if (entityNodes.length) void fit();
  }, [data, pieceGraph, fit]);

  const onNodesChange: OnNodesChange<FlowNode> = useCallback(
    (changes) => setNodes((ns) => changes.applyTo(ns)),
    [],
  );

  // The active node is highlighted with its direct neighbours and the links
  // between them; everything else is dimmed.
  const neighbours = useMemo(() => {
    const ids = new Set<string>(activeId ? [activeId] : []);
    for (const l of links) {
      if (l.source === activeId) ids.add(l.target);
      if (l.target === activeId) ids.add(l.source);
    }
    return ids;
  }, [activeId, links]);

  // Only nodes whose highlight changed get a new object and re-render
  const shownCacheRef = useRef(new Map<FlowNode, FlowNode>());
  const shownNodes = useMemo(() => {
    const cache = new Map<FlowNode, FlowNode>();
    const result = nodes.map((n) => {
      const highlighted = activeId !== null && neighbours.has(n.id);
      const dimmed = activeId !== null && !highlighted;
      const old = shownCacheRef.current.get(n);
      const shown =
        old &&
        Boolean(old.data.highlighted) === highlighted &&
        Boolean(old.data.dimmed) === dimmed
          ? old
          : ({ ...n, data: { ...n.data, highlighted, dimmed } } as FlowNode);
      cache.set(n, shown);
      return shown;
    });
    shownCacheRef.current = cache;
    return result;
  }, [nodes, activeId, neighbours]);

  const edges = useMemo<Edge[]>(
    () =>
      links.map((l) => {
        const active = l.source === activeId || l.target === activeId;
        const isObserved = l.kind === "observed";
        const isInternal = l.kind === "internal";
        const isUnobserved = l.kind === "declared_unobserved";
        return {
          id: `${l.source}->${l.target}`,
          source: l.source,
          target: l.target,
          selectable: false,
          focusable: false,
          interactionWidth: 0,
          // Keep cross-container observed edges above both containers, and
          // internal piece edges above their own container box
          zIndex: isObserved
            ? active
              ? 13
              : 12
            : isInternal
              ? active
                ? 11
                : 10
              : active
                ? 1
                : 0,
          style: {
            stroke: active
              ? ACTIVE_LINK_COLOR
              : isObserved
                ? ACTIVE_LINK_COLOR
                : LINK_COLOR,
            strokeWidth: active ? 2 : 1.5,
            strokeDasharray: isUnobserved ? "5 4" : undefined,
            opacity:
              activeId !== null && !active
                ? 0.2
                : isUnobserved
                  ? 0.55
                  : undefined,
            transition: "opacity 150ms",
          },
        };
      }),
    [links, activeId],
  );

  const zoomBy = (factor: number) =>
    void flow.zoomTo(
      Math.min(
        GRAPH_MAX_ZOOM,
        Math.max(GRAPH_MIN_ZOOM, flow.getZoom() * factor),
      ),
    );

  const onMove = useCallback(
    (_: unknown, vp: Viewport) =>
      paintGrid(gridRef.current, { x: vp.x, y: vp.y, k: vp.zoom }),
    [],
  );

  useEffect(() => {
    if (!fullscreen) return;
    const onKey = (e: globalThis.KeyboardEvent) => {
      if (e.key === "Escape") setFullscreen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [fullscreen]);

  // Re-fit when the canvas changes size
  useEffect(() => {
    void fit();
  }, [fit, fullscreen]);

  return (
    <div
      // Full screen only changes classes, so the flow keeps its element and
      // its view
      className={cn(
        "overflow-hidden bg-canvas",
        fullscreen
          ? "fixed inset-0 z-1300 h-screen w-screen"
          : "relative h-120 w-full rounded-surface border border-divider",
      )}
    >
      <CanvasGrid gridRef={gridRef} />
      <div className="absolute inset-0 select-none">
        <ReactFlow<FlowNode>
          nodes={shownNodes}
          edges={edges}
          nodeTypes={NODE_TYPES}
          onNodesChange={onNodesChange}
          onNodeMouseEnter={(_, node) => setHoveredId(node.id)}
          onNodeMouseLeave={() => setHoveredId(null)}
          onNodeClick={(_, node) =>
            setPinnedId((current) => (current === node.id ? null : node.id))
          }
          onNodeDoubleClick={(_, node) => {
            if (
              observedGraphEnabled &&
              node.type === "entity" &&
              entity_name === "resource"
            ) {
              void toggleExpanded(node.id);
            }
          }}
          onPaneClick={() => setPinnedId(null)}
          onMove={onMove}
          nodesConnectable={false}
          nodesDraggable
          elementsSelectable={false}
          zoomOnDoubleClick={false}
          onlyRenderVisibleElements
          minZoom={GRAPH_MIN_ZOOM}
          maxZoom={GRAPH_MAX_ZOOM}
          proOptions={PRO_OPTIONS}
        />
      </div>
      <TreeDepthSelect
        value={depth}
        onChange={setDepth}
        className="absolute top-2 left-2 z-10"
      />
      <div className="absolute top-2 right-2 z-10 flex gap-2">
        <Tooltip title="Fit to view">
          <IconButton
            className="border border-divider bg-paper hover:bg-hover"
            size="small"
            aria-label="Fit to view"
            onClick={() => void fit()}
          >
            <HeroViewfinderCircleIcon fontSize="small" />
          </IconButton>
        </Tooltip>
        <Tooltip title={fullscreen ? "Exit fullscreen" : "Fullscreen"}>
          <IconButton
            className="border border-divider bg-paper hover:bg-hover"
            size="small"
            aria-label={fullscreen ? "Exit fullscreen" : "Enter fullscreen"}
            onClick={() => setFullscreen((current) => !current)}
          >
            {fullscreen ? (
              <HeroArrowsPointingInIcon fontSize="small" />
            ) : (
              <HeroArrowsPointingOutIcon fontSize="small" />
            )}
          </IconButton>
        </Tooltip>
      </div>
      <FlowZoomToolbar
        onZoomIn={() => zoomBy(1.2)}
        onZoomOut={() => zoomBy(1 / 1.2)}
      />
    </div>
  );
}
