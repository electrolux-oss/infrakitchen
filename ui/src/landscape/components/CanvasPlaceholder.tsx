import { ReactNode } from "react";

import { HeroCubeTransparentIcon } from "../../icons";
import { cn } from "../../utils/cn";

export const CANVAS_HEIGHT = "h-[calc(100vh-10.5rem)] min-h-120";

interface CanvasPlaceholderProps {
  /** A pulsing icon alone, for while the graph loads. */
  loading?: boolean;
  /** Shown below the icon when not loading. */
  children?: ReactNode;
  className?: string;
}

/**
 * Stands in for the graph, loading or empty. The icon sits at the exact
 * centre in both, so switching between them doesn't move it; the message
 * hangs below.
 */
export function CanvasPlaceholder({
  loading = false,
  children,
  className = "h-full",
}: CanvasPlaceholderProps) {
  return (
    <div
      role={loading ? "status" : undefined}
      aria-label={loading ? "Loading" : undefined}
      className={cn(
        "relative flex w-full items-center justify-center rounded-surface border border-divider",
        className,
      )}
    >
      <HeroCubeTransparentIcon
        className={cn(
          "size-24 text-grey-500",
          loading && "animate-pulse motion-reduce:animate-none",
        )}
      />
      {!loading && (
        <p className="absolute inset-x-0 top-[calc(50%+3.75rem)] px-6 text-center text-body2 text-fg-muted">
          {children}
        </p>
      )}
    </div>
  );
}
