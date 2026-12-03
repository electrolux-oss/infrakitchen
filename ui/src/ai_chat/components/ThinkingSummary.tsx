import { useState } from "react";

import { HeroChevronDownIcon, HeroChevronRightIcon } from "../../icons";
import { Collapse } from "../../ui";

interface ThinkingSummaryProps {
  text: string;
  redacted?: boolean;
  /** While the model is still thinking the summary is shown open. */
  live?: boolean;
}

/** The model's reasoning summary, collapsed once the step is done. */
export const ThinkingSummary = ({
  text,
  redacted = false,
  live = false,
}: ThinkingSummaryProps) => {
  const [open, setOpen] = useState(false);
  const expanded = live || open;

  if (redacted) {
    return (
      <div className="text-caption text-fg-muted italic">
        Reasoning hidden by the provider
      </div>
    );
  }
  if (!text) return null;

  return (
    <div className="text-caption text-fg-muted">
      <button
        type="button"
        className="inline-flex cursor-pointer items-center gap-1 border-0 bg-transparent p-0 text-caption text-fg-muted hover:text-fg [&_svg]:size-3.5"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={expanded}
      >
        {expanded ? <HeroChevronDownIcon /> : <HeroChevronRightIcon />}
        {live ? "Thinking…" : "Reasoning"}
      </button>
      <Collapse in={expanded}>
        <div className="mt-1 border-l-2 border-divider pl-3 whitespace-pre-wrap">
          {text}
        </div>
      </Collapse>
    </div>
  );
};
