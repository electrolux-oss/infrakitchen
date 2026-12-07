/**
 * Path of an entity's detail page, e.g. `/source_code_versions/<id>/logs`.
 * `type` is the snake_case entity type; the id is URL-encoded (roles are keyed
 * by name).
 */
export const entityPath = (
  linkPrefix: string,
  type: string,
  id: string,
  tab?: string,
) => `${linkPrefix}${type}s/${encodeURIComponent(id)}${tab ? `/${tab}` : ""}`;

/** Path of an entity type's list page, e.g. `/source_code_versions`. */
export const entityListPath = (linkPrefix: string, type: string) =>
  `${linkPrefix}${type}s`;

/**
 * snake_case entity type of a GraphQL entity name, which is sometimes
 * camelCase ("sourceCodeVersion" → "source_code_version"). Routes, labels and
 * icons key on the snake_case type.
 */
export const toEntityType = (entityName: string) =>
  entityName.replace(/[A-Z]/g, (char) => `_${char.toLowerCase()}`);
