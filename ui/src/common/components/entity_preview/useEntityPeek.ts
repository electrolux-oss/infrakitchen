import { useContext } from "react";

import {
  EntityPeek,
  EntityPeekContext,
  EntityPreviewHostContext,
} from "./EntityPreviewSlot";

/** Query param holding the entity shown in the preview panel. */
export const PEEK_PARAM = "peek";

/** Reads `<type>:<id>`; `null` for anything else. */
export const parsePeek = (value: string | null): EntityPeek | null => {
  if (!value) return null;
  const separator = value.indexOf(":");
  if (separator <= 0 || separator === value.length - 1) return null;
  return { type: value.slice(0, separator), id: value.slice(separator + 1) };
};

export const formatPeek = (type: string, id: string) => `${type}:${id}`;

const noop = () => {};

/**
 * The entity shown in the preview panel, or `null`. Re-renders only when it
 * changes, not on other URL changes.
 */
export function useEntityPeek() {
  const state = useContext(EntityPeekContext);
  return { peek: state?.peek ?? null, close: state?.closePeek ?? noop };
}

/**
 * Opens an entity in the preview panel; `null` outside the dashboard. Stable
 * across navigations, so it is cheap to use in every entity link.
 */
export const useOpenEntityPeek = () =>
  useContext(EntityPreviewHostContext)?.openPeek ?? null;
