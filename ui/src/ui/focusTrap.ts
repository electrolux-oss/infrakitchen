const FOCUSABLE =
  'a[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"]), [contenteditable="true"]';

/**
 * Keeps Tab and Shift+Tab focus inside `container` (a modal overlay): call it
 * from the container's keydown handler. Other keys are ignored.
 */
export function trapTabKey(
  container: HTMLElement | null,
  event: { key: string; shiftKey: boolean; preventDefault: () => void },
) {
  if (event.key !== "Tab" || !container) return;
  const items = Array.from(
    container.querySelectorAll<HTMLElement>(FOCUSABLE),
  ).filter((el) => el.offsetParent !== null);
  if (items.length === 0) {
    event.preventDefault();
    return;
  }
  const firstItem = items[0];
  const lastItem = items[items.length - 1];
  const active = document.activeElement;
  // Focus on the container itself (e.g. right after opening) counts as the
  // start for Shift+Tab and the end for Tab, so both wrap inside.
  if (event.shiftKey && (active === firstItem || active === container)) {
    event.preventDefault();
    lastItem.focus();
  } else if (!event.shiftKey && active === lastItem) {
    event.preventDefault();
    firstItem.focus();
  }
}
