import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import {
  type ParseError,
  parse as parseJson,
  printParseErrorCode,
} from "jsonc-parser";

import { CodeFileEditor, type CodeMarker } from "./CodeFileEditor";
import { CodeFieldFrame } from "./internal/CodeFieldFrame";
import { VIEWER_LINE_HEIGHT_PX } from "./viewerOptions";

export interface JsonEditorFieldProps {
  label: string;
  value: any;
  onChange: (value: any) => void;
  helperText?: string;
  readOnly?: boolean;
  invalid?: boolean;
  minHeight?: string;
}

/** Locates the first syntax error as a marker on its whole line (see YamlEditorField), since JSON.parse gives no reliable position. */
function jsonErrorMarker(text: string): CodeMarker | undefined {
  const errors: ParseError[] = [];
  parseJson(text, errors, { allowTrailingComma: false });
  const first = errors[0];
  if (!first) return undefined;
  const line =
    text.slice(0, Math.min(first.offset, text.length)).split("\n").length - 1;
  const lineLength = text.split("\n")[line]?.length ?? 0;
  return {
    severity: "error",
    source: "json",
    message: printParseErrorCode(first.error)
      .replace(/([a-z])([A-Z])/g, "$1 $2")
      .toLowerCase()
      .replace(/^./, (c) => c.toUpperCase()),
    start: { line, character: 0 },
    end: { line, character: lineLength },
  };
}

export const JsonEditorField = ({
  label,
  value,
  onChange,
  helperText,
  readOnly,
  invalid,
  minHeight,
}: JsonEditorFieldProps) => {
  const [initialText] = useState<string>(() =>
    JSON.stringify(value ?? {}, null, 2),
  );
  // Sized to the initial content (one row per line) so small values don't leave empty space.
  const [initialHeight] = useState(
    () =>
      `${Math.max(3, initialText.split("\n").length) * VIEWER_LINE_HEIGHT_PX + 8}px`,
  );
  const [text, setText] = useState<string>(initialText);
  const textRef = useRef(text);
  textRef.current = text;
  const [error, setError] = useState<string | null>(null);
  // Positioned errors show as hover markers; others fall back to text below the field.
  const marker = useMemo(
    () => (error ? jsonErrorMarker(text) : undefined),
    [error, text],
  );
  const markers = useMemo(() => (marker ? [marker] : []), [marker]);
  const shownError = marker ? null : error;

  useEffect(() => {
    // Skip echoes of our own edits so typing isn't reformatted.
    try {
      const current =
        textRef.current.trim() === "" ? {} : JSON.parse(textRef.current);
      if (JSON.stringify(current) === JSON.stringify(value ?? {})) return;
    } catch {
      // Invalid text always yields to the new value.
    }
    setText(JSON.stringify(value ?? {}, null, 2));
    setError(null);
  }, [value]);

  const handleChange = useCallback(
    (next: string) => {
      setText(next);
      try {
        const parsed = next.trim() === "" ? {} : JSON.parse(next);
        onChange(parsed);
        setError(null);
      } catch (e) {
        setError((e as Error).message);
      }
    },
    [onChange],
  );

  return (
    <CodeFieldFrame
      label={label}
      error={shownError}
      invalid={invalid || !!error}
      helperText={helperText}
    >
      <CodeFileEditor
        filename="value.json"
        value={text}
        onChange={handleChange}
        readOnly={readOnly}
        markers={markers}
        minHeight={minHeight ?? initialHeight}
      />
    </CodeFieldFrame>
  );
};
