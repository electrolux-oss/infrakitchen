// Internal: import CodeFileViewer instead, which lazy-loads this file.
import { ReactNode, useMemo } from "react";

import { File } from "@pierre/diffs/react";

import {
  type CodeLanguage,
  codeFile,
  useViewerOptions,
} from "../viewerOptions";

export interface CodeFileViewerProps {
  /** Used to detect the language from the extension. */
  filename: string;
  /** Overrides the language detected from the filename. */
  language?: CodeLanguage;
  content: string;
  /** Wrap long lines instead of scrolling horizontally. */
  wrap?: boolean;
  /** Hides the filename header. */
  hideHeader?: boolean;
  /** Shown right after the filename in the header. */
  headerSuffix?: ReactNode;
  /** Shown at the end of the header. */
  headerMetadata?: ReactNode;
}

/** Read-only, syntax-highlighted file view. */
export default function CodeFileViewerImpl({
  filename,
  language,
  content,
  wrap = false,
  hideHeader = false,
  headerSuffix,
  headerMetadata,
}: CodeFileViewerProps) {
  const viewerOptions = useViewerOptions();
  const file = useMemo(
    () => codeFile(filename, content, language),
    [filename, content, language],
  );

  return (
    <File
      file={file}
      renderHeaderFilenameSuffix={headerSuffix ? () => headerSuffix : undefined}
      renderHeaderMetadata={headerMetadata ? () => headerMetadata : undefined}
      options={{
        ...viewerOptions,
        disableFileHeader: hideHeader,
        overflow: wrap ? "wrap" : "scroll",
      }}
    />
  );
}
