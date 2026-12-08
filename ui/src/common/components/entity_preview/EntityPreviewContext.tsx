import { createContext, useContext } from "react";

import { useParams } from "react-router";

export interface EntityPreviewContextValue {
  /** Id of the entity shown in the panel. */
  entityId: string;
  /**
   * Tab label (lowercase) last picked in the panel. It is kept when another
   * entity is selected; an entity without that tab shows its default tab.
   */
  tab?: string;
  setTab: (tab: string) => void;
  /** The previewed entity was deleted: close the panel and refresh lists. */
  onDeleted: () => void;
  /**
   * Shows the loaded entity's created/updated times in the panel's top bar
   * (`undefined` clears them).
   */
  setTimestamps: (timestamps: EntityTimestamps | undefined) => void;
}

export interface EntityTimestamps {
  createdAt?: string | Date;
  updatedAt?: string | Date;
}

export const EntityPreviewContext =
  createContext<EntityPreviewContextValue | null>(null);

/**
 * The preview panel around an entity detail view, or `null` on the entity's
 * own page. Detail components use it to swap route-bound behaviour (tabs in
 * the URL, page title, navigation after delete) for panel-local behaviour.
 */
export const useEntityPreview = () => useContext(EntityPreviewContext);

/**
 * Id of the entity a detail page shows: the previewed entity inside the
 * preview panel, otherwise the route's `param` (e.g. `"resource_id"`).
 */
export function useEntityPageId(param: string): string | undefined {
  const preview = useEntityPreview();
  const params = useParams();
  return preview ? preview.entityId : params[param];
}
