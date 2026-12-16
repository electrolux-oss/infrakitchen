import { Label } from "../../../ui/Label";
import { DependencySource, InheritedTag } from "../../types";

export const sourceLabel = (source: DependencySource) =>
  source.kind === "project" ? `project "${source.name}"` : source.name;

export const sameValue = (a: unknown, b: unknown) =>
  JSON.stringify(a ?? null) === JSON.stringify(b ?? null);

export const formatInheritedValue = (value: unknown) =>
  value !== null && typeof value === "object"
    ? JSON.stringify(value)
    : String(value ?? "empty");

export const InheritedTags = ({
  tags,
  value,
}: {
  tags: InheritedTag[];
  value: unknown;
}) => {
  const ownKeys =
    value && typeof value === "object" && !Array.isArray(value)
      ? new Set(Object.keys(value))
      : new Set<string>();
  return (
    <div className="mt-2">
      <p className="m-0 mb-1 text-caption text-fg-muted">
        Also gets these tags when it runs. Its own tags win on the same key.
      </p>
      <div className="flex flex-wrap gap-1">
        {tags.map((tag) => (
          <Label
            key={tag.name}
            size="small"
            tone={ownKeys.has(tag.name) ? "warning" : "default"}
            className="h-auto min-h-5 py-0.5"
            labelClassName="whitespace-normal break-all"
            title={
              ownKeys.has(tag.name)
                ? `Overridden here; ${sourceLabel(tag.source)} passes ${tag.value}`
                : `From ${sourceLabel(tag.source)}`
            }
            label={`${ownKeys.has(tag.name) ? "overridden: " : ""}${tag.name}=${
              tag.value
            } · ${sourceLabel(tag.source)}`}
          />
        ))}
      </div>
    </div>
  );
};
