import { useEffect, useMemo, useState } from "react";

import { useConfig } from "../common";

import {
  assembleLandscape,
  computeLayout,
  fetchProjectEntities,
  fetchSharedEntities,
  type ProjectEntities,
  type Request,
  type SharedEntities,
} from "./data";
import {
  toCanvasNodes,
  toLandscapeNodes,
  withoutExcludedTemplates,
} from "./graphPipeline";
import type { LandscapeData, Layout } from "./types";

/** Kept above the canvas, which remounts on every selection change. */
export interface LandscapeCache {
  projects: Map<string, Promise<ProjectEntities>>;
  shared?: Promise<SharedEntities>;
  layouts: Map<string, Layout>;
}

export const createLandscapeCache = (): LandscapeCache => ({
  projects: new Map(),
  layouts: new Map(),
});

/**
 * Fetches the landscape of the projects and lays it out, without the unchecked
 * templates. Results of another project selection are never returned.
 */
export function useLandscapeData(
  cache: LandscapeCache,
  projectIds: string[],
  excludedTemplates: Set<string>,
) {
  const { ikApi } = useConfig();
  const idsKey = projectIds.join(",");
  const layoutKey = `${idsKey}|${[...excludedTemplates].sort().join(",")}`;
  const [loaded, setLoaded] = useState<{ key: string; data: LandscapeData }>();
  const [laidOut, setLaidOut] = useState(() => {
    const cached = cache.layouts.get(layoutKey);
    return cached && { key: layoutKey, idsKey, layout: cached };
  });
  const [failure, setFailure] = useState<{ key: string; message: string }>();

  useEffect(() => {
    if (!idsKey) return;
    let stale = false;
    const request: Request = (query, variables) =>
      ikApi.graphqlRequest(query, variables);
    if (!cache.shared) {
      const shared = fetchSharedEntities(request);
      // A failed fetch must not stay cached
      shared.catch(() => {
        if (cache.shared === shared) cache.shared = undefined;
      });
      cache.shared = shared;
    }
    const entities = idsKey.split(",").map((id) => {
      let entry = cache.projects.get(id);
      if (!entry) {
        entry = fetchProjectEntities(request, id);
        // A failed fetch must not stay cached
        entry.catch(() => cache.projects.delete(id));
        cache.projects.set(id, entry);
      }
      return entry;
    });
    Promise.all([Promise.all(entities), cache.shared])
      .then(([projects, shared]) => {
        if (stale) return;
        setFailure(undefined);
        setLoaded({
          key: idsKey,
          data: assembleLandscape(
            {
              resources: projects.flatMap((e) => e.resources),
              services: projects.flatMap((e) => e.services),
            },
            shared,
          ),
        });
      })
      .catch((e: unknown) => {
        if (stale) return;
        setFailure({
          key: idsKey,
          message:
            e instanceof Error ? e.message : "Could not load the landscape",
        });
      });
    return () => {
      stale = true;
    };
  }, [ikApi, cache, idsKey]);

  const data = loaded?.key === idsKey ? loaded.data : undefined;
  const visibleData = useMemo(
    () => data && withoutExcludedTemplates(data, excludedTemplates),
    [data, excludedTemplates],
  );

  useEffect(() => {
    if (!visibleData) return;
    const cached = cache.layouts.get(layoutKey);
    if (cached) {
      setLaidOut({ key: layoutKey, idsKey, layout: cached });
      return;
    }
    const controller = new AbortController();
    computeLayout(visibleData, controller.signal)
      .then((computed) => {
        cache.layouts.set(layoutKey, computed);
        setFailure(undefined);
        setLaidOut({ key: layoutKey, idsKey, layout: computed });
      })
      .catch((e: unknown) => {
        if (!controller.signal.aborted) {
          setFailure({
            key: idsKey,
            message: e instanceof Error ? e.message : "Could not lay out",
          });
        }
      });
    return () => controller.abort();
  }, [visibleData, cache, layoutKey, idsKey]);

  // The previous layout of the same projects stays up while a template filter
  // relays it out
  const current = laidOut?.idsKey === idsKey ? laidOut : undefined;
  const layout = current?.layout;
  const nodes = useMemo(
    () => (layout ? toLandscapeNodes(layout) : []),
    [layout],
  );
  const canvasNodes = useMemo(() => toCanvasNodes(nodes), [nodes]);
  const alertCount = useMemo(
    () => canvasNodes.filter((n) => n.alert).length,
    [canvasNodes],
  );

  return {
    layout,
    layoutKey: current?.key ?? "",
    nodes,
    canvasNodes,
    alertCount,
    error: failure?.key === idsKey ? failure.message : undefined,
  };
}
