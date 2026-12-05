import { lazy } from "react";

import type {
  CodeFileEditorProps,
  CodeMarker,
} from "./internal/CodeFileEditorImpl";
import { CodeSuspense } from "./internal/CodeSuspense";

export type { CodeFileEditorProps, CodeMarker };

// The editor and its highlighter are heavy, so load them only when a field is shown.
const CodeFileEditorImpl = lazy(() => import("./internal/CodeFileEditorImpl"));

/** Editable, syntax-highlighted text area for form fields. */
export function CodeFileEditor(props: CodeFileEditorProps) {
  return (
    <CodeSuspense minHeight={props.minHeight ?? "240px"}>
      <CodeFileEditorImpl {...props} />
    </CodeSuspense>
  );
}
