import { lazy, useState } from "react";

import { HeroBars3Icon, HeroViewColumnsIcon } from "../../../icons";
import { Tab, Tabs, Tooltip } from "../../../ui";

import { CodeSuspense } from "./internal/CodeSuspense";
import type { CodeLanguage } from "./viewerOptions";

// The diff renderer and its syntax highlighter are heavy, so load them only when a diff is shown.
const DiffViewerPane = lazy(() => import("./internal/DiffViewerPane"));

export interface DiffViewerProps {
  originalText: string;
  modifiedText: string;
  /** Initial layout: side-by-side (true) vs stacked (false). Users can switch it. Defaults to stacked. */
  splitView?: boolean;
  /** Header label for the original side. With a different `modifiedTitle`, the header reads "original → modified". */
  originalTitle?: string;
  /** Header label for the modified side, for example "v2". */
  modifiedTitle?: string;
  /** Syntax highlighting language, for example "json" or "terraform". Defaults to "json". */
  language?: CodeLanguage;
}

export function DiffViewer({
  splitView: initialSplitView = false,
  ...props
}: DiffViewerProps) {
  const [splitView, setSplitView] = useState(initialSplitView);

  const layoutToggle = (
    <Tabs
      appearance="segmented"
      value={splitView ? "split" : "stacked"}
      onChange={(_, value) => setSplitView(value === "split")}
      aria-label="Diff layout"
    >
      <Tab
        value="stacked"
        aria-label="Stacked view"
        className="px-3"
        label={
          <Tooltip title="Stacked view">
            <HeroBars3Icon className="text-[1rem]" />
          </Tooltip>
        }
      />
      <Tab
        value="split"
        aria-label="Split view"
        className="px-3"
        label={
          <Tooltip title="Split view">
            <HeroViewColumnsIcon className="text-[1rem]" />
          </Tooltip>
        }
      />
    </Tabs>
  );

  return (
    <div className="h-full">
      <CodeSuspense className="h-full">
        <DiffViewerPane
          {...props}
          splitView={splitView}
          headerActions={layoutToggle}
        />
      </CodeSuspense>
    </div>
  );
}
