import { CSSProperties, FC, useEffect, useMemo, useRef, useState } from "react";

import { FileTree, useFileTree } from "@pierre/trees/react";

import { CodeFileViewer } from "../../common/components/code/CodeFileViewer";
import { FormControlLabel, Switch } from "../../ui";
import { Label } from "../../ui/Label";

// Full-colour OpenTofu logo; the packaged icon is monochrome.
const OPENTOFU_VIEWBOX = "0 0 128 128";
const OPENTOFU_BODY =
  '<path fill="#0d1a2a" fill-rule="evenodd" d="M68.3 1.1a9 9 0 0 0-8.66 0L15.31 25.5l-.1.06l-5.84 3.21a9 9 0 0 0-4.65 7.87V91.4c0 3.28 1.78 6.3 4.65 7.87l44.78 24.6l.19.1l5.33 2.93a9 9 0 0 0 8.65 0l5.37-2.94l.16-.09l44.77-24.6a9 9 0 0 0 4.66-7.87V36.6c0-3.28-1.78-6.3-4.66-7.87l-5.8-3.18s-.1-.06-.13-.06L68.35 1.1zm2.84 62.92l41.5-22.8s.08-.06.12-.06l.5-.28a2.07 2.07 0 0 1 3.06 1.81v42.65a2.07 2.07 0 0 1-3.06 1.81l-.38-.22s-.15-.09-.25-.12zM15.18 41.16l.1.06l41.5 22.8l-41.5 22.79s-.16.1-.22.12l-.4.22a2.07 2.07 0 0 1-3.07-1.8v-42.7a2.07 2.07 0 0 1 3.06-1.8l.53.28zm94.17-9.58L70.48 10.22a2.06 2.06 0 0 0-3.06 1.75V58.2l41.93-23.04a2.08 2.08 0 0 0 0-3.56zm-90.8 3.55L60.5 58.18V11.94a2.07 2.07 0 0 0-3.06-1.75L18.55 31.54a2.05 2.05 0 0 0 0 3.56zm.07 61.39a2.05 2.05 0 0 1-.1-3.56l42-23.07v46.24a2.1 2.1 0 0 1-3 1.8l-38.9-21.38zm48.8 19.51V69.86l42 23.07a2.07 2.07 0 0 1-.13 3.56l-38.87 21.39a2.07 2.07 0 0 1-3-1.78z"/><path fill="#e6c220" fill-rule="none" d="M62.95 7.13a2.1 2.1 0 0 1 2 0L109.3 31.5a2.06 2.06 0 0 1 0 3.62l-44.35 24.4c-.62.34-1.37.34-2 0L18.62 35.13a2.06 2.06 0 0 1 0-3.62z"/><path fill="#feda15" fill-rule="none" d="M11.6 42.66a2.07 2.07 0 0 1 3.05-1.81l44.78 24.6a2.1 2.1 0 0 1 1.06 1.81V116a2.07 2.07 0 0 1-3.06 1.81l-44.78-24.6a2.1 2.1 0 0 1-1.06-1.81z"/><path fill="#fff" fill-rule="none" d="M113.26 40.85a2.07 2.07 0 0 1 3.05 1.8V91.4c0 .75-.4 1.47-1.06 1.81l-44.77 24.6a2.07 2.07 0 0 1-3.06-1.8V67.25c0-.75.4-1.46 1.06-1.8z"/><path fill="#0d1a2a" fill-rule="none" d="M30.39 80.9v.07l-10.5-5.53v-.06c.26-3.28 2.79-4.68 5.69-3.15a9.8 9.8 0 0 1 4.8 8.68m16.52 9.52v.06l-10.49-5.52v-.07c.25-3.27 2.78-4.68 5.69-3.15a9.8 9.8 0 0 1 4.8 8.68"/>';

const OPENTOFU_ICON = {
  name: "ik-opentofu",
  width: 128,
  height: 128,
  viewBox: OPENTOFU_VIEWBOX,
};

const TREE_ICONS = {
  set: "complete" as const,
  spriteSheet: `<svg xmlns="http://www.w3.org/2000/svg" width="0" height="0" style="position:absolute" aria-hidden="true"><symbol id="ik-opentofu" viewBox="${OPENTOFU_VIEWBOX}">${OPENTOFU_BODY}</symbol></svg>`,
  byFileExtension: {
    tf: OPENTOFU_ICON,
    tfvars: OPENTOFU_ICON,
    tfstate: OPENTOFU_ICON,
  },
  byFileName: { ".terraform.lock.hcl": OPENTOFU_ICON },
};

interface CodeSnapshotTabProps {
  codeSnapshot: string | null | undefined;
  defaultRef?: string;
}

interface ParsedFile {
  filename: string;
  content: string;
  ref?: string;
}

const FILE_DIVIDER_PATTERN = /^#\s*-{2,}\s*FILE:\s*(.+?)\s*-{2,}\s*$/;
const REF_PATTERN = /@([^/]+)$/;

const displayRef = (ref: string) => (ref === "HEAD" ? "Latest" : ref);

function parseCodeSnapshot(
  snapshot: string | null | undefined,
  defaultRef?: string,
): ParsedFile[] {
  if (!snapshot) return [];
  const lines = snapshot.split("\n");
  const files: ParsedFile[] = [];
  let currentFile: ParsedFile | null = null;

  for (const line of lines) {
    const match = line.match(FILE_DIVIDER_PATTERN);
    if (match) {
      if (currentFile) {
        currentFile.content = currentFile.content.trimEnd();
        files.push(currentFile);
      }
      const filename = match[1].trim();
      const refMatch = filename.match(REF_PATTERN);
      currentFile = {
        filename,
        content: "",
        ref: refMatch ? refMatch[1] : defaultRef,
      };
    } else if (currentFile) {
      currentFile.content += line + "\n";
    }
  }

  if (currentFile) {
    currentFile.content = currentFile.content.trimEnd();
    files.push(currentFile);
  }

  return files;
}

const stripRef = (filename: string) => filename.replace(/@[^/]+$/, "");

// Tree style from the app's tokens, so the tree follows every theme.
const treeStyle = {
  height: "100%",
  "--trees-theme-sidebar-bg": "var(--ik-canvas)",
  "--trees-theme-sidebar-fg": "var(--ik-fg)",
  "--trees-theme-sidebar-border": "var(--ik-divider)",
  "--trees-theme-list-hover-bg": "var(--ik-hover)",
  "--trees-theme-list-active-selection-bg": "var(--ik-selected)",
  "--trees-theme-list-active-selection-fg": "var(--ik-fg)",
  "--trees-theme-focus-ring": "var(--ik-primary)",
  fontFamily: "var(--ik-font-mono)",
} as CSSProperties;

const CodeSnapshotBrowser: FC<{ files: ParsedFile[] }> = ({ files }) => {
  // Show names without the ref, unless that would make two files collide.
  const { paths, filesByPath } = useMemo(() => {
    const stripped = files.map((f) => stripRef(f.filename));
    const useStripped = new Set(stripped).size === files.length;
    const byPath = new Map<string, ParsedFile>();
    files.forEach((f, i) =>
      byPath.set(useStripped ? stripped[i] : f.filename, f),
    );
    return { paths: [...byPath.keys()], filesByPath: byPath };
  }, [files]);

  const [selected, setSelected] = useState<string | null>(paths[0] ?? null);
  const [wrap, setWrap] = useState(false);

  const { model } = useFileTree({
    paths,
    icons: TREE_ICONS,
    initialExpansion: "open",
    initialSelectedPaths: paths.slice(0, 1),
    onSelectionChange: (selectedPaths) => {
      // Only switch the file when a file (not a folder) is selected.
      const file = selectedPaths.find((path) => filesByPath.has(path));
      if (file) setSelected(file);
    },
    renderRowDecoration: ({ item }) => {
      const ref = filesByPath.get(item.path)?.ref;
      return ref ? { text: displayRef(ref) } : null;
    },
  });

  // The model is created once, so later snapshot changes must be pushed in.
  const modelPaths = useRef(paths);
  useEffect(() => {
    if (modelPaths.current === paths) return;
    modelPaths.current = paths;
    model.resetPaths(paths);
    setSelected((current) =>
      current && filesByPath.has(current) ? current : (paths[0] ?? null),
    );
  }, [model, paths, filesByPath]);

  const selectedFile = selected ? filesByPath.get(selected) : undefined;

  return (
    <div className="flex h-[70vh] min-h-100 overflow-hidden rounded-surface border border-divider">
      <div className="w-75 shrink-0 border-r border-divider">
        <FileTree model={model} style={treeStyle} />
      </div>
      <div className="flex min-w-0 flex-1 flex-col">
        {selectedFile ? (
          <>
            {/* Keyed by file so each file opens scrolled to the top. */}
            <div key={selected} className="flex-1 overflow-auto">
              <CodeFileViewer
                filename={stripRef(selectedFile.filename)}
                content={selectedFile.content}
                wrap={wrap}
                headerSuffix={
                  selectedFile.ref && (
                    <Label size="small" label={displayRef(selectedFile.ref)} />
                  )
                }
                headerMetadata={
                  <FormControlLabel
                    className="mr-0"
                    control={
                      <Switch
                        size="small"
                        checked={wrap}
                        onChange={(e) => setWrap(e.target.checked)}
                      />
                    }
                    label="Wrap lines"
                  />
                }
              />
            </div>
          </>
        ) : (
          <p className="m-0 p-4 text-body2 text-fg-muted">
            Select a file to view its contents.
          </p>
        )}
      </div>
    </div>
  );
};

export const CodeSnapshotTab: FC<CodeSnapshotTabProps> = ({
  codeSnapshot,
  defaultRef,
}) => {
  const files = useMemo(
    () => parseCodeSnapshot(codeSnapshot, defaultRef),
    [codeSnapshot, defaultRef],
  );

  if (files.length === 0) {
    return (
      <p className="m-0 p-4 text-body2 text-fg-muted">
        No code files found in snapshot.
      </p>
    );
  }

  return <CodeSnapshotBrowser files={files} />;
};
