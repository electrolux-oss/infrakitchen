import { HeroEyeIcon, HeroEyeSlashIcon } from "../../icons";
import { Tooltip } from "../../ui";
import { cn } from "../../utils/cn";
import { CATEGORIES, type Category } from "../types";

interface GraphLegendProps {
  hidden: Set<Category>;
  counts: Map<Category, number>;
  onToggle: (category: Category) => void;
  /** The category being hovered or focused, to light it up in the graph. */
  onHover: (category: Category | null) => void;
}

/** Colour key that also shows or hides each kind of node. */
export function GraphLegend({
  hidden,
  counts,
  onToggle,
  onHover,
}: GraphLegendProps) {
  return (
    <div className="absolute top-14 left-2 z-10 flex flex-col items-start gap-2">
      {CATEGORIES.map((c) => (
        <Tooltip
          key={c.key}
          title={`${hidden.has(c.key) ? "Show" : "Hide"} ${c.label.toLowerCase()}s`}
          placement="right"
        >
          <button
            type="button"
            aria-pressed={!hidden.has(c.key)}
            onMouseEnter={() => onHover(c.key)}
            onMouseLeave={() => onHover(null)}
            onFocus={() => onHover(c.key)}
            onBlur={() => onHover(null)}
            onClick={() => onToggle(c.key)}
            className={cn(
              "flex cursor-pointer items-center gap-2 rounded-full border border-divider bg-paper px-3 py-1 text-body2 text-fg transition-opacity hover:bg-hover",
              hidden.has(c.key) && "opacity-50",
            )}
          >
            <span
              className="size-2.5 rounded-full"
              style={{ background: c.color }}
            />
            <span className={cn(hidden.has(c.key) && "line-through")}>
              {c.label}
            </span>
            <span className="text-fg-muted">{counts.get(c.key) ?? 0}</span>
            {hidden.has(c.key) ? (
              <HeroEyeSlashIcon className="size-3.5 text-fg-muted" />
            ) : (
              <HeroEyeIcon className="size-3.5 text-fg-muted" />
            )}
          </button>
        </Tooltip>
      ))}
    </div>
  );
}
