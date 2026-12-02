import {
  createContext,
  ReactNode,
  useCallback,
  useContext,
  useEffect,
  useId,
  useMemo,
  useState,
} from "react";

import type { CreatePrefillState } from "../hooks/useCreatePrefill";

/**
 * What a create page reads when it is rendered inside the global Create
 * dialog instead of as a route, where the router's state and params belong
 * to the page underneath.
 */
export interface CreateDialogContextValue {
  /** Prefill, in place of router state. */
  state: CreatePrefillState;
  /** Route params, in place of the URL's (e.g. `provider`). */
  params: Readonly<Record<string, string | undefined>>;
  close: () => void;
}

const CreateDialogContext = createContext<CreateDialogContextValue | null>(
  null,
);

export const CreateDialogProvider = CreateDialogContext.Provider;

/** The global Create dialog a create page is rendered in, or null on a route. */
export function useCreateDialog(): CreateDialogContextValue | null {
  return useContext(CreateDialogContext);
}

/** Create page path (e.g. "resources/create") to the state it is prefilled with. */
export type CreatePrefillEntries = Record<string, CreatePrefillState>;

interface CreatePrefillRegistry {
  prefills: CreatePrefillEntries;
  register: (id: string, entries: CreatePrefillEntries) => void;
  unregister: (id: string) => void;
}

const CreatePrefillRegistryContext =
  createContext<CreatePrefillRegistry | null>(null);

/**
 * Collects the prefill the current page offers for each create page, so the
 * global Create dialog can prefill its form from the page the user is on.
 */
export function CreatePrefillRegistryProvider({
  children,
}: {
  children: ReactNode;
}) {
  const [byOwner, setByOwner] = useState<Record<string, CreatePrefillEntries>>(
    {},
  );

  const register = useCallback(
    (id: string, entries: CreatePrefillEntries) =>
      setByOwner((current) => ({ ...current, [id]: entries })),
    [],
  );

  const unregister = useCallback(
    (id: string) =>
      setByOwner((current) => {
        if (!(id in current)) return current;
        const next = { ...current };
        delete next[id];
        return next;
      }),
    [],
  );

  const prefills = useMemo(
    () => Object.assign({}, ...Object.values(byOwner)) as CreatePrefillEntries,
    [byOwner],
  );

  const value = useMemo(
    () => ({ prefills, register, unregister }),
    [prefills, register, unregister],
  );

  return (
    <CreatePrefillRegistryContext.Provider value={value}>
      {children}
    </CreatePrefillRegistryContext.Provider>
  );
}

/** Prefill the current page offers, keyed by create page path. */
export function useRegisteredCreatePrefills(): CreatePrefillEntries {
  return useContext(CreatePrefillRegistryContext)?.prefills ?? {};
}

/**
 * Offers prefill for create pages to the global Create dialog while the
 * calling component is mounted. A no-op outside the registry provider, or
 * when `entries` is null.
 */
export function useRegisterCreatePrefill(entries: CreatePrefillEntries | null) {
  const registry = useContext(CreatePrefillRegistryContext);
  const id = useId();
  // Callers build the object inline, so compare by content.
  const key = entries ? JSON.stringify(entries) : null;

  useEffect(() => {
    if (!registry || key === null) return;
    registry.register(id, JSON.parse(key) as CreatePrefillEntries);
    return () => registry.unregister(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [registry?.register, registry?.unregister, id, key]);
}
