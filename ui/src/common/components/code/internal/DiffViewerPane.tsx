import { ReactNode, useMemo } from "react";

import { File, MultiFileDiff } from "@pierre/diffs/react";

import type { DiffViewerProps } from "../DiffViewer";
import { useViewerOptions } from "../viewerOptions";

type DiffViewerPaneProps = Required<Pick<DiffViewerProps, "splitView">> &
  Omit<DiffViewerProps, "splitView"> & { headerActions: ReactNode };

const HIDE_HEADER_TITLE_CSS =
  "[data-title], [data-prev-name], [data-rename-icon] { display: none; }";

// Avoids a "No newline at end of file" marker on the last line.
const withTrailingNewline = (text: string) =>
  text === "" || text.endsWith("\n") ? text : `${text}\n`;

/** Overlays the header so each title sits above its own column. */
function SideTitles({
  original,
  modified,
}: {
  original?: string;
  modified?: string;
}) {
  return (
    <div className="pointer-events-none absolute inset-0 grid grid-cols-2 items-center font-mono text-caption text-fg-muted">
      <span className="px-3">{original}</span>
      <span className="px-3">{modified}</span>
    </div>
  );
}

/** The rendering half of DiffViewer, loaded on demand. */
export default function DiffViewerPane({
  originalText,
  modifiedText,
  splitView,
  originalTitle,
  modifiedTitle,
  language = "json",
  headerActions,
}: DiffViewerPaneProps) {
  const modifiedName = modifiedTitle ?? "data.json";
  const originalName = originalTitle ?? modifiedName;

  const oldFile = useMemo(
    () => ({
      name: originalName,
      lang: language,
      contents: withTrailingNewline(originalText),
    }),
    [originalText, originalName, language],
  );
  const newFile = useMemo(
    () => ({
      name: modifiedName,
      lang: language,
      contents: withTrailingNewline(modifiedText),
    }),
    [modifiedText, modifiedName, language],
  );

  const isIdentical = originalText === modifiedText;
  const showSideTitles = Boolean(
    splitView && !isIdentical && originalTitle && modifiedTitle,
  );

  // The placeholder filename is meaningless, and side titles replace "v1 → v2".
  const hideHeaderTitle = !modifiedTitle || showSideTitles;
  const viewerOptions = useViewerOptions(
    hideHeaderTitle ? HIDE_HEADER_TITLE_CSS : "",
  );

  // An identical pair has no hunks, so a diff would render nothing.
  if (isIdentical) {
    return (
      <File
        file={newFile}
        renderHeaderMetadata={() => headerActions}
        options={viewerOptions}
      />
    );
  }

  return (
    <MultiFileDiff
      oldFile={oldFile}
      newFile={newFile}
      renderHeaderPrefix={
        showSideTitles
          ? () => (
              <SideTitles original={originalTitle} modified={modifiedTitle} />
            )
          : undefined
      }
      renderHeaderMetadata={() => headerActions}
      options={{
        ...viewerOptions,
        diffStyle: splitView ? "split" : "unified",
        expandUnchanged: false,
        lineDiffType: "word-alt",
      }}
    />
  );
}
