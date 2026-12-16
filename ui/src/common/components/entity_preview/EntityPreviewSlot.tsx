import { ComponentType, createContext, use } from "react";

/** Detail page component an entity previews with (reads its id with `useEntityPageId`). */
export type EntityPreviewPage = ComponentType;

/** The entity shown in the preview panel. */
export interface EntityPeek {
  /** snake_case entity type, e.g. `source_code_version`. */
  type: string;
  id: string;
}

/**
 * The dashboard's preview panel host (see `EntityPreviewHostProvider`). It
 * keeps one identity while the URL changes, so entity links reading it don't
 * re-render on every navigation.
 */
export interface EntityPreviewHost {
  /**
   * The dashboard's main column (around the page's `<main>`, beside the
   * navigation) that the preview panel is portaled into. It is positioned
   * over the column, so it spans its full height and scrolls on its own.
   */
  slot: HTMLElement;
  /**
   * Detail page an entity of this snake_case type previews with, or `null`
   * when it has none or the user may not open it. Provided by the app layer,
   * which owns the routes, so common code doesn't import them.
   */
  getPreviewPage: (type?: string) => EntityPreviewPage | null;
  /** Shows an entity in the panel (`?peek=<type>:<id>`). */
  openPeek: (type: string, id: string) => void;
}

/** The entity currently in the panel; changes with `?peek`. */
export interface EntityPeekState {
  peek: EntityPeek | null;
  closePeek: () => void;
}

export const EntityPreviewHostContext = createContext<EntityPreviewHost | null>(
  null,
);

export const EntityPeekContext = createContext<EntityPeekState | null>(null);

/**
 * Lets the preview host reach content rendered outside the dashboard's tree,
 * such as toasts (their Toaster sits above the routes): the host publishes
 * itself here while mounted, and the Toaster's owner provides it to them.
 */
export const PublishEntityPreviewHostContext = createContext<
  ((host: EntityPreviewHost | null) => void) | null
>(null);

const noPreviewPage = () => null;

/** The preview panel's slot element; `null` outside the dashboard. */
export const useEntityPreviewSlot = () =>
  use(EntityPreviewHostContext)?.slot ?? null;

/**
 * Resolves the detail page an entity type previews with. Outside the
 * dashboard (no panel to show it in) nothing can be previewed.
 */
export const useEntityPreviewPage = () =>
  use(EntityPreviewHostContext)?.getPreviewPage ?? noPreviewPage;
