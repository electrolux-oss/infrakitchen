import { useMemo } from "react";

import { parseDocument } from "yaml";

import { CodeFileEditor, type CodeMarker } from "./CodeFileEditor";
import { CodeFieldFrame } from "./internal/CodeFieldFrame";

const errorSummary = (message: string) => message.split(" at line ")[0];

/** Positioned errors become hover markers; the rest are returned as text. */
function yamlDiagnostics(text: string): {
  markers: CodeMarker[];
  unpositioned?: string;
} {
  const markers: CodeMarker[] = [];
  let unpositioned: string | undefined;
  const lines = text.split("\n");
  for (const e of parseDocument(text).errors) {
    const [start] = e.linePos ?? [];
    if (!start) {
      unpositioned ??= errorSummary(e.message);
      continue;
    }
    // Marks the whole line: freshly edited lines render as one token starting at
    // column 0, so a narrower range can't be hovered.
    const line = start.line - 1;
    const lineLength = lines[line]?.length ?? 0;
    markers.push({
      severity: "error",
      source: "yaml",
      message: errorSummary(e.message),
      start: { line, character: 0 },
      end: { line, character: lineLength },
    });
  }
  return { markers, unpositioned };
}

export interface YamlEditorFieldProps {
  label: string;
  value: string;
  onChange?: (value: string) => void;
  helperText?: string;
  error?: string;
  readOnly?: boolean;
}

/** YAML text editor with syntax highlighting, styled like the other form fields. */
export const YamlEditorField = ({
  label,
  value,
  onChange,
  helperText,
  error,
  readOnly = false,
}: YamlEditorFieldProps) => {
  const { markers, unpositioned } = useMemo(
    () => yamlDiagnostics(value),
    [value],
  );
  const shownError = error ?? unpositioned;

  return (
    <CodeFieldFrame label={label} error={shownError} helperText={helperText}>
      <CodeFileEditor
        filename="manifest.yaml"
        value={value}
        onChange={onChange}
        readOnly={readOnly}
        markers={markers}
      />
    </CodeFieldFrame>
  );
};
