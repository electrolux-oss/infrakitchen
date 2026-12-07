interface ClickLike {
  button: number;
  metaKey: boolean;
  ctrlKey: boolean;
  shiftKey: boolean;
  altKey: boolean;
}

/**
 * A plain primary-button click. Anything else (Cmd/Ctrl/Shift/Alt held, or
 * another button) is left to the browser, which opens links in a new tab or
 * window.
 */
export const isPlainClick = (e: ClickLike) =>
  e.button === 0 && !e.metaKey && !e.ctrlKey && !e.shiftKey && !e.altKey;
