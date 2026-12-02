import { useLocation, useNavigate, useParams } from "react-router";

import { useConfig } from "../context/ConfigContext";
import { useCreateDialog } from "../context/CreateDialogContext";

/**
 * Navigation state the "Create" shortcuts on entity pages pass to a create
 * page, which reads it to prefill its form.
 */
export interface CreatePrefillState {
  integration_id?: string;
  integration_ids?: string[];
  project_id?: string;
  source_code_branch?: string;
  source_code_id?: string;
  source_code_provider?: string;
  source_code_version_id?: string;
  storage_id?: string;
  storage_provider?: string;
  template_id?: string;
}

// Typed as a record so a key added to the interface must be added here too.
const PREFILL_KEYS: Record<keyof CreatePrefillState, true> = {
  integration_id: true,
  integration_ids: true,
  project_id: true,
  source_code_branch: true,
  source_code_id: true,
  source_code_provider: true,
  source_code_version_id: true,
  storage_id: true,
  storage_provider: true,
  template_id: true,
};

/**
 * State passed to the current create page: the global Create dialog's state
 * when the page is rendered in it, otherwise the router state. Create pages
 * read this instead of `location.state` so the dialog never picks up the
 * state of the page underneath it. `T` is the state the page accepts.
 */
export function useCreateLocationState<
  T extends object = CreatePrefillState,
>(): T | undefined {
  const location = useLocation();
  const dialog = useCreateDialog();
  return (dialog ? dialog.state : (location.state ?? undefined)) as
    T | undefined;
}

/**
 * Route params of the current create page: the global Create dialog's when
 * the page is rendered in it, since the router's belong to the page underneath.
 */
export function useCreateParams(): Readonly<
  Record<string, string | undefined>
> {
  const params = useParams();
  const dialog = useCreateDialog();
  return dialog ? dialog.params : params;
}

/** Prefill values passed to the current create page, if any. */
export function useCreatePrefill(): CreatePrefillState {
  return useCreateLocationState<CreatePrefillState>() ?? {};
}

/**
 * Cancel handler for a create page: closes the global Create dialog when the
 * page is rendered in it, otherwise returns to the page that opened it through
 * a shortcut, or to the entity list at `listPath`.
 */
export function useCreatePageBack(listPath: string) {
  const location = useLocation();
  const navigate = useNavigate();
  const { linkPrefix } = useConfig();
  const dialog = useCreateDialog();

  const state = location.state as Record<string, unknown> | null;
  const fromShortcut = Object.keys(PREFILL_KEYS).some(
    (key) => state?.[key] !== undefined,
  );
  // "default" is the first entry of the session, so there is nothing to go back to.
  const canGoBack = fromShortcut && location.key !== "default";

  if (dialog) return dialog.close;
  return () =>
    canGoBack ? navigate(-1) : navigate(`${linkPrefix}${listPath}`);
}
