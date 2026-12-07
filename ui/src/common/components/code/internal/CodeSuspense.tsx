import { type ReactNode, Suspense } from "react";

import { Spinner } from "../../../../ui";
import { cn } from "../../../../utils/cn";

interface CodeSuspenseProps {
  children: ReactNode;
  className?: string;
  minHeight?: string;
}

/** Suspense boundary with a centered spinner, for the lazy-loaded code components. */
export function CodeSuspense({
  children,
  className,
  minHeight,
}: CodeSuspenseProps) {
  return (
    <Suspense
      fallback={
        <div
          className={cn("flex items-center justify-center p-4", className)}
          style={{ minHeight }}
        >
          <Spinner size={24} />
        </div>
      }
    >
      {children}
    </Suspense>
  );
}
