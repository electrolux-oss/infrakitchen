/**
 * A resource edited while provisioned keeps its changes in the temporary
 * state until they are applied; a non-empty value means it needs a review.
 */
export const hasPendingChanges = (
  row: { tempState?: { value?: Record<string, unknown> | null } | null } | null,
): boolean => {
  const value = row?.tempState?.value;
  return !!value && Object.keys(value).length > 0;
};

const PENDING_KEY_LABELS: Record<string, string> = {
  source_code_version_id: "template version",
  tool_id: "tool",
  integration_ids: "integrations",
  secret_ids: "secrets",
  storage_id: "storage",
  storage_path: "storage path",
  workspace_id: "workspace",
  dependency_tags: "dependency tags",
  dependency_config: "dependency config",
};

/** Human-readable name of a temp-state key, e.g. "template version". */
export const describePendingKey = (key: string): string =>
  PENDING_KEY_LABELS[key] ??
  key
    .replace(/_ids?$/, "")
    .replace(/_/g, " ")
    .trim();
