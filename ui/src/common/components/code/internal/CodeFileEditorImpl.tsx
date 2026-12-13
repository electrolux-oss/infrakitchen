// Internal: import CodeFileEditor instead, which lazy-loads this file.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import type { FileContents } from "@pierre/diffs";
import { Editor, type EditorFactory } from "@pierre/diffs/edit";
import { EditProvider, File, Virtualizer } from "@pierre/diffs/react";

import {
  HeroArrowUturnLeftIcon,
  HeroArrowUturnRightIcon,
} from "../../../../icons";
import { IconButton } from "../../../../ui";
import {
  type CodeLanguage,
  codeFile,
  useViewerOptions,
} from "../viewerOptions";

/** Inline diagnostic with zero-based line and character positions. */
export type CodeMarker = Parameters<
  Editor<"file", undefined, undefined>["setMarkers"]
>[0][number];

export interface CodeFileEditorProps {
  /** Used to detect the language from the extension, for example "pod.yaml". */
  filename: string;
  /** Overrides the language detected from the filename, for example "json". */
  language?: CodeLanguage;
  value: string;
  onChange?: (value: string) => void;
  readOnly?: boolean;
  /** Diagnostics drawn inline, for example syntax errors. */
  markers?: CodeMarker[];
  minHeight?: string;
  maxHeight?: string;
}

const createEditor: EditorFactory<undefined, undefined> = (
  editorType,
  options,
  editStateKey,
) => new Editor(editorType, options, editStateKey);

/** Editable, syntax-highlighted text area for form fields. */
export default function CodeFileEditorImpl({
  filename,
  language,
  value,
  onChange,
  readOnly = false,
  markers,
  minHeight = "240px",
  maxHeight = "560px",
}: CodeFileEditorProps) {
  const viewerOptions = useViewerOptions();
  const options = useMemo(
    () => ({
      ...viewerOptions,
      disableFileHeader: true,
      // Without it, entering edit mode re-highlights the whole file.
      useTokenTransformer: true,
    }),
    [viewerOptions],
  );

  // The editor owns the live text, so the file only changes for outside edits.
  const lastEmittedRef = useRef(value);
  const [version, setVersion] = useState(0);
  const file = useMemo<FileContents>(
    () => codeFile(filename, lastEmittedRef.current, language, `${version}`),
    [filename, language, version],
  );
  if (value !== lastEmittedRef.current) {
    lastEmittedRef.current = value;
    setVersion((current) => current + 1);
  }

  const editorRef = useRef<Editor<"file", undefined, undefined> | null>(null);
  const [historyTick, setHistoryTick] = useState(0);
  const editorOptions = useMemo(
    () => ({
      onAttach: (editor: Editor<"file", undefined, undefined>) => {
        editorRef.current = editor;
        setHistoryTick((tick) => tick + 1);
      },
    }),
    [],
  );

  const handleChange = useCallback(
    (event: { file: FileContents }) => {
      lastEmittedRef.current = event.file.contents;
      onChange?.(event.file.contents);
      setHistoryTick((tick) => tick + 1);
    },
    [onChange],
  );

  useEffect(() => {
    // The editor attaches before its document is ready, so retry until it is.
    let frame = 0;
    let attempts = 0;
    const apply = () => {
      try {
        editorRef.current?.setMarkers(markers ?? []);
      } catch {
        if (attempts++ < 20) frame = requestAnimationFrame(apply);
      }
    };
    apply();
    return () => cancelAnimationFrame(frame);
  }, [markers, historyTick]);

  return (
    <EditProvider createEditor={createEditor}>
      {!readOnly && (
        <div className="flex justify-end gap-1 border-b border-divider px-2 py-1">
          <IconButton
            size="small"
            title="Undo"
            aria-label="Undo"
            disabled={!editorRef.current?.canUndo}
            onClick={() => editorRef.current?.undo()}
          >
            <HeroArrowUturnLeftIcon fontSize="small" />
          </IconButton>
          <IconButton
            size="small"
            title="Redo"
            aria-label="Redo"
            disabled={!editorRef.current?.canRedo}
            onClick={() => editorRef.current?.redo()}
          >
            <HeroArrowUturnRightIcon fontSize="small" />
          </IconButton>
        </div>
      )}
      <Virtualizer style={{ minHeight, maxHeight, overflow: "auto" }}>
        <div>
          <File
            file={file}
            options={options}
            edit={!readOnly}
            editorOptions={editorOptions}
            onEditChange={handleChange}
            onEditComplete={() => "accept"}
          />
        </div>
      </Virtualizer>
    </EditProvider>
  );
}
