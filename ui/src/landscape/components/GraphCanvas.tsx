import { useEffect, useImperativeHandle, useRef } from "react";

import { GraphController } from "./GraphController";
import type { GraphProps } from "./graphTypes";

/**
 * Canvas graph for big landscapes: nodes and edges are drawn in WebGL, and
 * pan, zoom and hit-testing are handled here instead of per-node DOM elements.
 */
export function GraphCanvas({
  nodes,
  links,
  activeId,
  neighbours,
  matches,
  highlight,
  hiddenCategories,
  showText,
  minZoom,
  maxZoom,
  onHover,
  onSelect,
  onExpand,
  onZoomChange,
  ref,
}: GraphProps) {
  const hostRef = useRef<HTMLDivElement>(null);
  const controllerRef = useRef<GraphController | null>(null);
  const latestRef = useRef({
    callbacks: { onHover, onSelect, onExpand, onZoomChange, minZoom, maxZoom },
    nodes,
    links,
    view: {
      activeId,
      neighbours,
      matches,
      highlight,
      hiddenCategories,
      showText,
    },
  });

  // Declared before the mount effect, so the controller starts from current props
  useEffect(() => {
    latestRef.current.callbacks = {
      onHover,
      onSelect,
      onExpand,
      onZoomChange,
      minZoom,
      maxZoom,
    };
    controllerRef.current?.setCallbacks(latestRef.current.callbacks);
  }, [onHover, onSelect, onExpand, onZoomChange, minZoom, maxZoom]);

  useEffect(() => {
    latestRef.current.nodes = nodes;
    latestRef.current.links = links;
    controllerRef.current?.setData(nodes, links);
  }, [nodes, links]);

  useEffect(() => {
    latestRef.current.view = {
      activeId,
      neighbours,
      matches,
      highlight,
      hiddenCategories,
      showText,
    };
    controllerRef.current?.setView(latestRef.current.view);
  }, [activeId, neighbours, matches, highlight, hiddenCategories, showText]);

  useEffect(() => {
    const host = hostRef.current;
    if (!host) return;
    const ctrl = new GraphController(host, latestRef.current.callbacks);
    ctrl.setView(latestRef.current.view);
    ctrl.setData(latestRef.current.nodes, latestRef.current.links);
    controllerRef.current = ctrl;
    void ctrl.init();
    return () => {
      controllerRef.current = null;
      ctrl.destroy();
    };
  }, []);

  useImperativeHandle(
    ref,
    () => ({
      fit: () => controllerRef.current?.fit(),
      zoomBy: (factor) => controllerRef.current?.zoomBy(factor),
    }),
    [],
  );

  return <div ref={hostRef} className="absolute inset-0 overflow-hidden" />;
}
