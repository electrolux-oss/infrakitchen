import {
  lazy,
  Suspense,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import { useConfig } from "../../common";
import { ZoomToolbar } from "../../common/components/viewers/Wiring/CanvasChrome";
import PageContainer from "../../common/PageContainer";
import {
  HeroMagnifyingGlassIcon,
  HeroCubeTransparentIcon,
  HeroChevronRightIcon,
} from "../../icons";
import {
  Alert,
  IconButton,
  InputAdornment,
  TextField,
  Tooltip,
} from "../../ui";
import { cn } from "../../utils/cn";
import {
  CANVAS_HEIGHT,
  CanvasPlaceholder,
} from "../components/CanvasPlaceholder";
import { CanvasToolbar } from "../components/CanvasToolbar";
import { CLUSTER_PREFIX, clusterGraph } from "../components/clusters";
import { GraphLegend } from "../components/GraphLegend";
import { GraphHandle } from "../components/graphTypes";
import { ProjectList } from "../components/ProjectList";
import {
  PROJECT_LIST_QUERY,
  RESOURCE_TEMPLATES_QUERY,
  fetchAll,
} from "../data";
import {
  buildGroups,
  expandedGroupKeys,
  filterNeedsAttention,
} from "../graphPipeline";
import { TemplateIndex, ProjectSummary, Category, GroupBy } from "../types";
import { expandUnits, UNIT_PIECES_QUERY, type UnitPieces } from "../unitPieces";
import { createLandscapeCache, useLandscapeData } from "../useLandscapeData";
import { useNodeSelection } from "../useNodeSelection";

const GraphCanvas = lazy(() =>
  import("../components/GraphCanvas").then((m) => ({ default: m.GraphCanvas })),
);

const MIN_ZOOM = 0.05;
const MAX_ZOOM = 4;

export const LandscapePage = () => {
  const { ikApi } = useConfig();
  const [projects, setProjects] = useState<ProjectSummary[]>();
  const [error, setError] = useState<string>();
  const [selected, setSelected] = useState<Set<string>>(() => new Set());
  const [excluded, setExcluded] = useState<Set<string>>(() => new Set());
  const excludeMany = (ids: string[], hide: boolean) =>
    setExcluded((current) => {
      const next = new Set(current);
      for (const id of ids) {
        if (hide) next.add(id);
        else next.delete(id);
      }
      return next;
    });
  const [listOpen, setListOpen] = useState(true);
  const [fullscreen, setFullscreen] = useState(false);

  useEffect(() => {
    if (!fullscreen) return;
    const onKey = (e: globalThis.KeyboardEvent) => {
      if (e.key === "Escape") setFullscreen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [fullscreen]);

  useEffect(() => {
    fetchAll<ProjectSummary>(
      (query, variables) => ikApi.graphqlRequest(query, variables),
      PROJECT_LIST_QUERY,
      "projects",
    )
      .then(setProjects)
      .catch((e: unknown) =>
        setError(e instanceof Error ? e.message : "Could not load projects"),
      );
  }, [ikApi]);

  const [templates, setTemplates] = useState<TemplateIndex>();
  const [groupBy, setGroupBy] = useState<GroupBy>("template");
  const [alertsOnly, setAlertsOnly] = useState(false);
  useEffect(() => {
    let cancelled = false;
    fetchAll<{
      template?: { id: string; name: string } | null;
      project?: { id: string } | null;
    }>(
      (query, variables) => ikApi.graphqlRequest(query, variables),
      RESOURCE_TEMPLATES_QUERY,
      "resources",
    )
      .then((resources) => {
        if (cancelled) return;
        const index: TemplateIndex = new Map();
        for (const r of resources) {
          if (!r.project || !r.template) continue;
          const entry = index.get(r.template.id) ?? {
            ...r.template,
            projectIds: new Set<string>(),
            counts: new Map<string, number>(),
          };
          entry.projectIds.add(r.project.id);
          entry.counts.set(
            r.project.id,
            (entry.counts.get(r.project.id) ?? 0) + 1,
          );
          index.set(r.template.id, entry);
        }
        setTemplates(index);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [ikApi]);

  const toggle = (id: string) =>
    setSelected((current) => {
      const next = new Set(current);
      if (!next.delete(id)) next.add(id);
      return next;
    });
  const selectMany = (ids: string[], checked: boolean) =>
    setSelected((current) => {
      const next = new Set(current);
      for (const id of ids) {
        if (checked) next.add(id);
        else next.delete(id);
      }
      return next;
    });
  const [cache] = useState(createLandscapeCache);
  // Sorted so the same selection always maps to the same graph
  const projectIds = [...selected].sort();

  const landscape = useLandscapeData(cache, projectIds, excluded);

  const height = fullscreen ? "h-full" : CANVAS_HEIGHT;
  let body;
  if (error) body = <Alert severity="error">{error}</Alert>;
  else if (!projects)
    body = <CanvasPlaceholder loading className={CANVAS_HEIGHT} />;
  else if (!projects.length) {
    body = (
      <Alert severity="info">
        No projects yet. Create a project and it will appear here.
      </Alert>
    );
  } else {
    body = (
      <div
        className={cn(
          "flex w-full items-start gap-3",
          fullscreen && "fixed inset-0 z-1300 bg-canvas p-3",
        )}
      >
        {listOpen ? (
          <ProjectList
            projects={projects}
            selected={selected}
            onToggle={toggle}
            onSelectMany={selectMany}
            onHide={() => setListOpen(false)}
            templates={templates}
            excluded={excluded}
            onExclude={excludeMany}
            groupBy={groupBy}
            onGroupByChange={setGroupBy}
            alertsOnly={alertsOnly}
            onAlertsOnlyChange={setAlertsOnly}
            alertCount={projectIds.length ? landscape.alertCount : 0}
            className={height}
          />
        ) : (
          <Tooltip title="Show projects">
            <IconButton
              className="border border-divider bg-paper hover:bg-hover"
              size="small"
              aria-label="Show projects"
              onClick={() => setListOpen(true)}
            >
              <HeroChevronRightIcon fontSize="small" />
            </IconButton>
          </Tooltip>
        )}
        <div className={cn("min-w-0 flex-1", height)}>
          {projectIds.length ? (
            <Landscape
              key={projectIds.join(",")}
              landscape={landscape}
              excludedTemplates={excluded}
              groupBy={groupBy}
              alertsOnly={alertsOnly}
              fullscreen={fullscreen}
              onFullscreenChange={setFullscreen}
            />
          ) : (
            <CanvasPlaceholder>
              Select one or more projects to see their landscape.
            </CanvasPlaceholder>
          )}
        </div>
      </div>
    );
  }

  return (
    <PageContainer
      title="Landscape"
      icon={<HeroCubeTransparentIcon />}
      description="Explore how projects' resources, services, templates, integrations and code repositories connect, as a graph."
    >
      {body}
    </PageContainer>
  );
};

LandscapePage.path = "/landscape";

function Landscape({
  landscape: { layout, layoutKey, nodes, canvasNodes, error },
  excludedTemplates,
  groupBy,
  alertsOnly,
  fullscreen,
  onFullscreenChange,
}: {
  landscape: ReturnType<typeof useLandscapeData>;
  excludedTemplates: Set<string>;
  groupBy: GroupBy;
  alertsOnly: boolean;
  fullscreen: boolean;
  onFullscreenChange: (fullscreen: boolean) => void;
}) {
  const { ikApi, globalConfig } = useConfig();
  const observedGraphEnabled = Boolean(globalConfig?.observed_graph);
  const [showText, setShowText] = useState(false);
  const [expandedUnits, setExpandedUnits] = useState<Map<string, UnitPieces>>(
    () => new Map(),
  );
  const [search, setSearch] = useState("");
  const [hoveredId, setHoveredId] = useState<string | null>(null);

  const canvasRef = useRef<GraphHandle>(null);
  const [canvasZoom, setCanvasZoom] = useState(1);

  const toggleExpanded = useCallback(
    async (unitId: string) => {
      if (!observedGraphEnabled) return;
      if (expandedUnits.has(unitId)) {
        setExpandedUnits((cur) => {
          const next = new Map(cur);
          next.delete(unitId);
          return next;
        });
        return;
      }
      const res = await ikApi.graphqlRequest<{
        observedUnitGraph: UnitPieces | null;
      }>(UNIT_PIECES_QUERY, { unitKind: "RESOURCE", unitId });
      const data = res.observedUnitGraph;
      if (!data) return;
      setExpandedUnits((cur) => new Map(cur).set(unitId, data));
    },
    [ikApi, expandedUnits, observedGraphEnabled],
  );

  const fit = useCallback(async () => {
    await new Promise((resolve) => requestAnimationFrame(resolve));
    canvasRef.current?.fit();
  }, []);

  useEffect(() => {
    if (layout?.nodes.length) void fit();
  }, [layout, fit]);

  const [hidden, setHidden] = useState<Set<Category>>(() => new Set());
  const nodeKindById = useMemo(
    () => new Map(nodes.map((n) => [n.id, n.data.kind])),
    [nodes],
  );
  const { pinnedId, select } = useNodeSelection(nodeKindById);
  const activeId = hoveredId ?? pinnedId;
  const categoryById = useMemo(
    () => new Map(nodes.map((n) => [n.id, n.data.category])),
    [nodes],
  );
  const categoryCounts = useMemo(() => {
    const counts = new Map<Category, number>();
    for (const c of categoryById.values()) {
      counts.set(c, (counts.get(c) ?? 0) + 1);
    }
    return counts;
  }, [categoryById]);

  const query = search.trim().toLowerCase();
  const matches = useMemo(() => {
    if (!query) return null;
    return new Set(
      nodes
        .filter(
          (n) =>
            n.data.name.toLowerCase().includes(query) ||
            n.data.templateName?.toLowerCase().includes(query),
        )
        .map((n) => n.id),
    );
  }, [nodes, query]);

  // Resources collapse into one node per project (or per template, for leaf
  // resources); click a group to expand
  const [expandedState, setExpandedState] = useState<{
    groupBy: GroupBy;
    keys: Set<string>;
  }>(() => ({ groupBy, keys: new Set() }));
  // Expanded groups of another mode don't apply
  const expanded = useMemo(
    () =>
      expandedState.groupBy === groupBy
        ? expandedState.keys
        : new Set<string>(),
    [expandedState, groupBy],
  );
  const groupOf = useMemo(
    () => buildGroups(layout, groupBy),
    [layout, groupBy],
  );
  // Groups holding a search match (or, with "Needs attention", an alert) open
  // up, so the node is visible
  const forcedOpen = useMemo(() => {
    const reveal = [...(matches ?? [])];
    if (alertsOnly) {
      for (const n of canvasNodes) if (n.alert) reveal.push(n.id);
    }
    return expandedGroupKeys(expanded, groupOf, reveal);
  }, [expanded, matches, groupOf, alertsOnly, canvasNodes]);
  // With "Needs attention" on, only those nodes and what they connect to stay
  const visible = useMemo(() => {
    const links = layout?.links ?? [];
    return alertsOnly
      ? filterNeedsAttention(canvasNodes, links)
      : { nodes: canvasNodes, links };
  }, [alertsOnly, canvasNodes, layout]);
  const baseGraph = useMemo(
    () =>
      groupBy !== "none"
        ? clusterGraph(visible.nodes, visible.links, groupOf, forcedOpen)
        : visible,
    [groupBy, visible, groupOf, forcedOpen],
  );
  const graph = useMemo(
    () => expandUnits(baseGraph.nodes, baseGraph.links, expandedUnits),
    [baseGraph, expandedUnits],
  );
  const counts = useMemo(() => {
    const pieces = graph.nodes.length - baseGraph.nodes.length;
    return pieces
      ? new Map(categoryCounts).set("cloud_object", pieces)
      : categoryCounts;
  }, [categoryCounts, graph, baseGraph]);

  // Hovering a legend entry lights that kind of node and dims the rest
  const [legendHover, setLegendHover] = useState<Category | null>(null);
  const legendNodes = useMemo(() => {
    if (legendHover !== null && !hidden.has(legendHover)) {
      return new Set(
        graph.nodes.filter((n) => n.category === legendHover).map((n) => n.id),
      );
    }
    if (!alertsOnly) return null;
    return new Set(graph.nodes.filter((n) => n.alert).map((n) => n.id));
  }, [legendHover, hidden, graph, alertsOnly]);

  const neighbours = useMemo(() => {
    const ids = new Set<string>(activeId ? [activeId] : []);
    for (const l of graph.links) {
      if (l.source === activeId) ids.add(l.target);
      if (l.target === activeId) ids.add(l.source);
    }
    return ids;
  }, [activeId, graph]);

  const zoomBy = (factor: number) => canvasRef.current?.zoomBy(factor);

  const onCanvasSelect = useCallback(
    (id: string | null, options?: { newTab: boolean }) => {
      if (id?.startsWith(CLUSTER_PREFIX)) {
        setExpandedState((current) => ({
          groupBy,
          keys: new Set(current.groupBy === groupBy ? current.keys : []).add(
            id.slice(CLUSTER_PREFIX.length),
          ),
        }));
        return;
      }
      select(id, options);
    },
    [groupBy, select],
  );

  const onCanvasExpand = useCallback(
    (id: string) => {
      if (observedGraphEnabled && nodeKindById.get(id) === "resource") {
        void toggleExpanded(id);
      }
    },
    [nodeKindById, toggleExpanded, observedGraphEnabled],
  );

  useEffect(() => {
    void fit();
  }, [fit, fullscreen, alertsOnly]);

  if (error) return <Alert severity="error">{error}</Alert>;
  if (!layout) return <CanvasPlaceholder loading />;
  if (!layout.nodes.length) {
    return (
      <CanvasPlaceholder>
        {excludedTemplates.size
          ? "No templates are selected, so there is nothing to show. Select a template to see its resources."
          : "No resources or services in the selected projects yet."}
      </CanvasPlaceholder>
    );
  }

  return (
    <div
      className={cn(
        "relative h-full w-full overflow-hidden rounded-surface border border-divider bg-canvas",
      )}
    >
      <div className="absolute inset-0 select-none">
        <Suspense fallback={<CanvasPlaceholder loading />}>
          <GraphCanvas
            key={layoutKey}
            ref={canvasRef}
            nodes={graph.nodes}
            links={graph.links}
            activeId={activeId}
            neighbours={neighbours}
            matches={matches}
            highlight={legendNodes}
            hiddenCategories={hidden}
            showText={showText}
            minZoom={MIN_ZOOM}
            maxZoom={MAX_ZOOM}
            onHover={setHoveredId}
            onSelect={onCanvasSelect}
            onExpand={onCanvasExpand}
            onZoomChange={setCanvasZoom}
          />
        </Suspense>
      </div>
      <div className="absolute top-2 left-2 z-10 flex items-center gap-2">
        <TextField
          className="w-64 bg-paper"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search…"
          size="small"
          startAdornment={
            <InputAdornment position="start">
              <HeroMagnifyingGlassIcon
                className="text-fg-muted"
                fontSize="small"
              />
            </InputAdornment>
          }
        />
      </div>
      <CanvasToolbar
        showText={showText}
        onToggleText={() => setShowText((current) => !current)}
        onFit={() => void fit()}
        fullscreen={fullscreen}
        onToggleFullscreen={() => onFullscreenChange(!fullscreen)}
      />
      <GraphLegend
        hidden={hidden}
        counts={counts}
        onHover={setLegendHover}
        onToggle={(category) =>
          setHidden((current) => {
            const next = new Set(current);
            if (!next.delete(category)) next.add(category);
            return next;
          })
        }
      />
      <ZoomToolbar
        zoom={canvasZoom}
        minZoom={MIN_ZOOM}
        maxZoom={MAX_ZOOM}
        onZoomIn={() => zoomBy(1.2)}
        onZoomOut={() => zoomBy(1 / 1.2)}
      />
    </div>
  );
}
