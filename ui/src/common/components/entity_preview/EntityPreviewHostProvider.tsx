import { ReactNode, use, useCallback, useEffect, useMemo } from "react";

import { EntityPreview } from "./EntityPreview";
import {
  EntityPeekContext,
  EntityPeekState,
  EntityPreviewHost,
  EntityPreviewHostContext,
  EntityPreviewPage,
  PublishEntityPreviewHostContext,
} from "./EntityPreviewSlot";
import { formatPeek, parsePeek, PEEK_PARAM } from "./useEntityPeek";
import { useSearchParamState } from "./useSearchParamState";

interface EntityPreviewHostProviderProps {
  /** Element the panel is portaled into; `null` until it mounts. */
  slot: HTMLElement | null;
  getPreviewPage: (type?: string) => EntityPreviewPage | null;
  children: ReactNode;
}

/**
 * Hosts the dashboard's entity preview panel. The shown entity lives in
 * `?peek=<type>:<id>`, so it survives a reload and can be shared; opening it
 * adds a history entry (Back closes it), switching replaces it, and closing
 * goes back to the entry it was opened from (see `useSearchParamState`).
 * Entity links and list rows open it on any page of the dashboard.
 */
export const EntityPreviewHostProvider = ({
  slot,
  getPreviewPage,
  children,
}: EntityPreviewHostProviderProps) => {
  const { value, set, clear } = useSearchParamState(PEEK_PARAM);

  const openPeek = useCallback(
    (type: string, id: string) => set(formatPeek(type, id)),
    [set],
  );
  const host = useMemo<EntityPreviewHost | null>(
    () => (slot ? { slot, getPreviewPage, openPeek } : null),
    [slot, getPreviewPage, openPeek],
  );

  const publishHost = use(PublishEntityPreviewHostContext);
  useEffect(() => {
    if (!publishHost) return;
    publishHost(host);
    return () => publishHost(null);
  }, [publishHost, host]);

  // A param naming an entity the user can't preview (stale or hand-edited)
  // shows nothing.
  const parsed = parsePeek(value);
  const peekType =
    parsed && host?.getPreviewPage(parsed.type) ? parsed.type : null;
  const peekId = peekType ? parsed?.id : undefined;
  const peekState = useMemo<EntityPeekState>(
    () => ({
      peek: peekType && peekId ? { type: peekType, id: peekId } : null,
      closePeek: clear,
    }),
    [peekType, peekId, clear],
  );

  return (
    <EntityPreviewHostContext value={host}>
      <EntityPeekContext value={peekState}>
        {children}
        {peekState.peek && (
          <EntityPreview
            type={peekState.peek.type}
            id={peekState.peek.id}
            onClose={clear}
          />
        )}
      </EntityPeekContext>
    </EntityPreviewHostContext>
  );
};
