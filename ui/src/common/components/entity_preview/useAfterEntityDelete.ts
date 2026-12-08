import { useCallback } from "react";

import { useNavigate } from "react-router";

import { useConfig } from "../../context/ConfigContext";
import { entityListPath } from "../entities/entityPath";

import { useEntityPreview } from "./EntityPreviewContext";

/**
 * What to do once the shown entity is deleted: on its own page, go to its
 * list; in the preview panel, close the panel (lists showing it refresh).
 */
export function useAfterEntityDelete() {
  const preview = useEntityPreview();
  const navigate = useNavigate();
  const { linkPrefix } = useConfig();

  return useCallback(
    (type: string) => {
      if (preview) preview.onDeleted();
      else void navigate(entityListPath(linkPrefix, type));
    },
    [preview, navigate, linkPrefix],
  );
}
