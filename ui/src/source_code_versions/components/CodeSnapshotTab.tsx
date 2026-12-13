import { CSSProperties, FC, useEffect, useMemo, useRef, useState } from "react";

import { FileTree, useFileTree } from "@pierre/trees/react";

import { CodeFileViewer } from "../../common/components/code/CodeFileViewer";
import { openTofuColorIconData } from "../../icons/Icons";
import { FormControlLabel, Switch } from "../../ui";
import { Label } from "../../ui/Label";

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
    // Custom icons layered on top of the built-in set.
    icons: {
      set: "complete" as const,
      spriteSheet: `<svg xmlns="http://www.w3.org/2000/svg" width="0" height="0" style="position:absolute" aria-hidden="true"><symbol id="opentofu" viewBox="0 0 ${openTofuColorIconData.width} ${openTofuColorIconData.height}">${openTofuColorIconData.body}</symbol></svg>`,
      byFileExtension: {
        tf: "opentofu",
        tfvars: "opentofu",
        tfstate: "opentofu",
      },
      byFileName: { ".terraform.lock.hcl": "opentofu" },
    },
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
  const modelPathsRef = useRef(paths);
  useEffect(() => {
    if (modelPathsRef.current === paths) return;
    modelPathsRef.current = paths;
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
