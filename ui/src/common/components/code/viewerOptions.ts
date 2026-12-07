import { useMemo } from "react";

import type { FileContents } from "@pierre/diffs";

import { useColorScheme } from "../../../ui";

/** Caption size used for diff lines and gutters. */
export const VIEWER_FONT_SIZE = "0.75rem";

/** Row height in px; the editor sizes itself from it. */
export const VIEWER_LINE_HEIGHT_PX = 20;

/** Applies the app's mono font and caption size inside the viewer's shadow DOM. */
export const VIEWER_CSS = `
  :host {
    --diffs-font-family: var(--ik-font-mono);
    --diffs-font-size: ${VIEWER_FONT_SIZE};
    --diffs-line-height: ${VIEWER_LINE_HEIGHT_PX}px;
    font-size: ${VIEWER_FONT_SIZE};
  }
  [data-change-icon] {
    display: none;
  }
`;

const VIEWER_THEME = { dark: "pierre-dark", light: "pierre-light" } as const;

/** Options shared by every code and diff viewer: theme, color mode and base CSS. */
export function useViewerOptions(extraCss = "") {
  const { resolvedMode } = useColorScheme();
  return useMemo(
    () => ({
      theme: VIEWER_THEME,
      themeType: resolvedMode,
      stickyHeader: true,
      unsafeCSS: VIEWER_CSS + extraCss,
    }),
    [resolvedMode, extraCss],
  );
}

/** Language override for viewers and editors; by default it is detected from the filename. */
export type CodeLanguage = FileContents["lang"];

/** Builds the file object shared by the code viewer and editor. */
export function codeFile(
  name: string,
  contents: string,
  lang?: CodeLanguage,
  cacheKey?: string,
): FileContents {
  return { name, contents, lang, cacheKey };
}
