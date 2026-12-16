const SNAKE_TO_CAMEL_RE = /_([a-z])/g;

const snakeToCamel = (s: string): string => {
  const camel = s.replace(SNAKE_TO_CAMEL_RE, (_, c: string) => c.toUpperCase());
  return camel.charAt(0).toLowerCase() + camel.slice(1);
};

// Fields holding user data (GraphQL JSON scalars): their contents keep the
// original keys, e.g. Terraform variable values or tags.
const RAW_JSON_FIELDS = new Set([
  "value",
  "default",
  "configuration",
  "dependency_tags",
  "dependency_config",
  "dependency_config_overrides",
  "default_variables",
  "resolved_variables",
  "resolved_dependency_config",
  "variable_overrides",
  "source_code_version_overrides",
  "parent_overrides",
  "wiring",
  "payload",
  "host_metadata",
]);

/** camelCases raw backend data (live events, error metadata), e.g. `_entity_name` → `entityName`. */
export const camelizeKeys = (obj: any): any => {
  if (Array.isArray(obj)) {
    return obj.map(camelizeKeys);
  }

  if (obj !== null && typeof obj === "object") {
    return Object.fromEntries(
      Object.entries(obj).map(([key, value]) => [
        snakeToCamel(key),
        RAW_JSON_FIELDS.has(key) ? value : camelizeKeys(value),
      ]),
    );
  }

  return obj;
};
