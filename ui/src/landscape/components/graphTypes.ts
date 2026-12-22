import type { Ref } from "react";

export interface GraphNode {
  id: string;
  x: number;
  y: number;
  radius: number;
  /** Any CSS colour. */
  color: string;
  category: string;
  name: string;
  subtitle?: string;
  /** Set on a node that stands in for this many collapsed nodes. */
  count?: number;
  /** Brand icon shown on a hollow ring; other nodes show the icon of their category. */
  provider?: string;
  /** The template version this node runs is deprecated or archived. */
  /** Destroyed: drawn as a faded hollow ring. */
  inactive?: boolean;
  alert?: "deprecated" | "archived";
}

export interface GraphLink {
  source: string;
  target: string;
}

export interface GraphHandle {
  fit: () => void;
  zoomBy: (factor: number) => void;
}

export interface GraphProps {
  nodes: GraphNode[];
  links: GraphLink[];
  activeId: string | null;
  /** The active node and the nodes linked to it. */
  neighbours: Set<string>;
  /** Null when no search is running. */
  matches: Set<string> | null;
  /** Dims everything else without labelling, as hovering a legend entry does. */
  highlight: Set<string> | null;
  hiddenCategories: Set<string>;
  showText: boolean;
  minZoom: number;
  maxZoom: number;
  onHover: (id: string | null) => void;
  /** `newTab` is set for modified clicks (Cmd/Ctrl/Shift/Alt), as in tables. */
  onSelect: (id: string | null, options?: { newTab: boolean }) => void;
  /** Double-click on a node. */
  onExpand?: (id: string) => void;
  onZoomChange: (zoom: number) => void;
  ref?: Ref<GraphHandle>;
}
