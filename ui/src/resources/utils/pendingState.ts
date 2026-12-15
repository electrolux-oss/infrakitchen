import { IkEntity } from "../../types";

/**
 * Picks the entity's current values for the keys present in a pending temp
 * state, so the two sides of a diff cover the same fields.
 */
export function pickCurrentState(
  entity: IkEntity | undefined,
  pendingValue: Record<string, unknown> | null | undefined,
): Record<string, unknown> {
  const current: Record<string, unknown> = {};
  if (!entity || !pendingValue) return current;

  const source = entity as unknown as Record<string, unknown>;
  Object.keys(pendingValue).forEach((key) => {
    if (Object.prototype.hasOwnProperty.call(source, key)) {
      const value = source[key];
      // Compare ID arrays by ID rather than by the full expanded objects.
      current[key] =
        (key.endsWith("_ids") || key === "parents") && Array.isArray(value)
          ? value.map((item) =>
              item && typeof item === "object" ? (item as any).id : item,
            )
          : value;
    } else if (key === "storage_id") {
      // The entity exposes "storage" as an expanded object; map it back to a UUID.
      const storage = source["storage"];
      current[key] =
        storage && typeof storage === "object"
          ? (storage as any).id
          : (storage ?? null);
    }
  });
  return current;
}

const MASKED = "••••••";

const isEmpty = (value: unknown) =>
  value == null ||
  value === "" ||
  (Array.isArray(value) && value.length === 0) ||
  (typeof value === "object" &&
    !Array.isArray(value) &&
    Object.keys(value as object).length === 0);

const idOf = (item: any) => (item && typeof item === "object" ? item.id : item);

/**
 * The configuration of a resource that has never been applied, shaped like a
 * temp state (relations as ids, sensitive variables masked) so it can be shown
 * as a diff against nothing.
 */
export function describeNewResource(
  entity: IkEntity | undefined,
): Record<string, unknown> {
  if (!entity) return {};
  const source = entity as Record<string, any>;

  const variables: Record<string, unknown> = {};
  (Array.isArray(source.variables) ? source.variables : []).forEach(
    (variable: any) => {
      if (isEmpty(variable?.value)) return;
      variables[variable.name] = variable.sensitive ? MASKED : variable.value;
    },
  );

  const config: Record<string, unknown> = {
    name: source.name,
    description: source.description,
    labels: source.labels,
    template_id: idOf(source.template),
    source_code_version_id: idOf(source.sourceCodeVersion),
    integration_ids: (source.integrationIds ?? []).map(idOf),
    secret_ids: (source.secretIds ?? []).map(idOf),
    storage_id: idOf(source.storage),
    storage_path: source.storagePath,
    tool_id: idOf(source.tool),
    workspace_id: idOf(source.workspace),
    project_id: idOf(source.project),
    variables,
  };

  return Object.fromEntries(
    Object.entries(config).filter(([, value]) => !isEmpty(value)),
  );
}
