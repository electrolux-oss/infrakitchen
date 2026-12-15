import { useCallback } from "react";

import { useConfig } from "../common";
import { entityPath } from "../common/components/entities/entityPath";
import { useEntityPreviewPage } from "../common/components/entity_preview/EntityPreviewSlot";
import {
  useEntityPeek,
  useOpenEntityPeek,
} from "../common/components/entity_preview/useEntityPeek";

import { ENTITY_TYPE, type NodeKind } from "./types";

/**
 * Node clicks. A node the dashboard can preview opens its panel, and that
 * entity is the pinned one. A modified click opens the entity in a new tab.
 */
export function useNodeSelection(nodeKindById: Map<string, NodeKind>) {
  const { linkPrefix } = useConfig();
  const openPeek = useOpenEntityPeek();
  const getPreviewPage = useEntityPreviewPage();
  const { peek } = useEntityPeek();

  const select = useCallback(
    (id: string | null, options?: { newTab: boolean }) => {
      const kind = id ? nodeKindById.get(id) : undefined;
      if (!id || !kind) return;
      if (options?.newTab) {
        window.open(entityPath(linkPrefix, ENTITY_TYPE[kind], id), "_blank");
      } else if (openPeek && getPreviewPage(ENTITY_TYPE[kind])) {
        openPeek(ENTITY_TYPE[kind], id);
      }
    },
    [nodeKindById, linkPrefix, openPeek, getPreviewPage],
  );

  return { pinnedId: peek?.id ?? null, select };
}
