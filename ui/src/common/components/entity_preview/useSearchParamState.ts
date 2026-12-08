import { useCallback, useRef } from "react";

import { useLocation, useNavigate } from "react-router";

/**
 * Location state key of the history entry `set` added, naming its param, so
 * `clear` knows it can go back to the entry before.
 */
const PUSHED_KEY = "searchParamStatePushed";

const asRecord = (state: unknown): Record<string, unknown> =>
  state && typeof state === "object" ? (state as Record<string, unknown>) : {};

/**
 * A single query param as state. Setting it while unset adds a history entry
 * (so Back clears it again); clearing it then goes back to the entry before,
 * so closing doesn't leave a duplicate of that entry behind. Changing it, or
 * clearing it on an entry it didn't add (e.g. a shared link), replaces the
 * current one.
 *
 * `set` and `clear` keep one identity while the URL changes (unlike
 * react-router's `setSearchParams`), so values built from them don't
 * re-render their consumers on every filter or pagination change. The other
 * params, the hash and the location state are kept.
 */
export function useSearchParamState(param: string) {
  const location = useLocation();
  const navigate = useNavigate();
  const locationRef = useRef(location);
  locationRef.current = location;
  // Key of the entry `clear` is going back from: until the browser gets
  // there, further updates (e.g. a double click) would act on the wrong one.
  const leavingKeyRef = useRef<string | null>(null);

  const value = new URLSearchParams(location.search).get(param);

  const update = useCallback(
    (next: string | null) => {
      const { pathname, search, hash, state, key } = locationRef.current;
      if (leavingKeyRef.current === key) return;
      const params = new URLSearchParams(search);
      const wasSet = params.has(param);
      if (next === null) {
        if (!wasSet) return;
        if (asRecord(state)[PUSHED_KEY] === param) {
          leavingKeyRef.current = key;
          void navigate(-1);
          return;
        }
        params.delete(param);
      } else {
        params.set(param, next);
      }
      const query = params.toString();
      void navigate(
        { pathname, search: query ? `?${query}` : "", hash },
        wasSet
          ? { replace: true, state }
          : { state: { ...asRecord(state), [PUSHED_KEY]: param } },
      );
    },
    [param, navigate],
  );

  const set = useCallback((next: string) => update(next), [update]);
  const clear = useCallback(() => update(null), [update]);

  return { value, set, clear };
}
