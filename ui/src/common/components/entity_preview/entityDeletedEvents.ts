import { useEffect, useRef } from "react";

type Listener = (type: string, id: string) => void;

const listeners = new Set<Listener>();

/**
 * Announces that an entity was deleted from the preview panel, so lists on
 * the page underneath can refresh. In-process only: deletions elsewhere (its
 * own page, other users) don't come through here, as those pages navigate
 * away or refetch on their own.
 */
export const notifyEntityDeleted = (type: string, id: string) => {
  listeners.forEach((listener) => listener(type, id));
};

/** Calls `onDeleted` whenever an entity of the snake_case `type` is deleted. */
export function useOnEntityDeleted(
  type: string | undefined,
  onDeleted: (id: string) => void,
) {
  const onDeletedRef = useRef(onDeleted);
  onDeletedRef.current = onDeleted;

  useEffect(() => {
    if (!type) return;
    const listener: Listener = (deletedType, id) => {
      if (deletedType === type) onDeletedRef.current(id);
    };
    listeners.add(listener);
    return () => {
      listeners.delete(listener);
    };
  }, [type]);
}
