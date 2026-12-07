import type { ReactNode } from "react";

import { FormControl, FormLabel } from "../../../../ui";
import { cn } from "../../../../utils/cn";

interface CodeFieldFrameProps {
  label: string;
  error?: string | null;
  invalid?: boolean;
  helperText?: string;
  children: ReactNode;
}

/** Labeled, bordered frame with helper/error text shared by the code editor fields. */
export function CodeFieldFrame({
  label,
  error,
  invalid,
  helperText,
  children,
}: CodeFieldFrameProps) {
  return (
    <FormControl fullWidth margin="normal" error={!!error || invalid}>
      <FormLabel>{label}</FormLabel>
      <div className="rounded-surface border border-divider">{children}</div>
      {(error || helperText) && (
        <span
          className={cn(
            "mt-1 text-caption",
            error ? "text-error" : "text-fg-muted",
          )}
        >
          {error ?? helperText}
        </span>
      )}
    </FormControl>
  );
}
