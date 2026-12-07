import { lazy } from "react";

import type { CodeFileViewerProps } from "./internal/CodeFileViewerImpl";
import { CodeSuspense } from "./internal/CodeSuspense";

export type { CodeFileViewerProps };

// The viewer and its highlighter are heavy, so load them only when a file is shown.
const CodeFileViewerImpl = lazy(() => import("./internal/CodeFileViewerImpl"));

/** Read-only, syntax-highlighted file view. */
export function CodeFileViewer(props: CodeFileViewerProps) {
  return (
    <CodeSuspense>
      <CodeFileViewerImpl {...props} />
    </CodeSuspense>
  );
}
