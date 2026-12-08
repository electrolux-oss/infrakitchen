import {
  KeyboardEvent as ReactKeyboardEvent,
  PointerEvent as ReactPointerEvent,
  ReactNode,
  Suspense,
  useEffect,
  useId,
  useRef,
  useState,
} from "react";

import { createPortal } from "react-dom";
import { Link } from "react-router";

import { HeroArrowTopRightOnSquareIcon, HeroXMarkIcon } from "../../../icons";
import {
  breakpointUp,
  IconButton,
  Spinner,
  Tooltip,
  useMediaQuery,
} from "../../../ui";
import { trapTabKey } from "../../../ui/focusTrap";
import {
  hasOpenOverlay,
  isTopOverlay,
  popOverlay,
  pushOverlay,
} from "../../../ui/overlayStack";
import { cn } from "../../../utils/cn";
import { useLocalStorage } from "../../context/UIStateContext";

import { useEntityPreviewSlot } from "./EntityPreviewSlot";

/** Local storage key for the docked panel's width (px). */
const WIDTH_KEY = "entityPreviewWidth";
const MIN_WIDTH = 420;
/** Part of the page always left uncovered beside the panel. */
const MIN_PAGE_WIDTH = 480;
/** Default share of the main column that the panel takes. */
const DEFAULT_WIDTH = "45%";

/**
 * The docked panel's width: the preferred one (px, or the default share of
 * the main column it is positioned in), kept within the limits by CSS, so it
 * follows window resizes and the navigation expanding or collapsing.
 */
const dockedWidth = (preferred: number | null) =>
  `clamp(${MIN_WIDTH}px, ${preferred === null ? DEFAULT_WIDTH : `${preferred}px`}, calc(100% - ${MIN_PAGE_WIDTH}px))`;

const isEditable = (target: EventTarget | null) =>
  target instanceof HTMLElement &&
  (target.isContentEditable ||
    ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName));

const linkButtonClass =
  "inline-grid size-9 shrink-0 place-items-center rounded-md text-fg-muted transition-colors hover:bg-hover hover:text-fg [&_svg]:text-base";

export interface EntityPreviewPanelProps {
  /** Entity type shown in the panel's top bar, e.g. "Resource". */
  entityLabel: string;
  entityIcon?: ReactNode;
  /** The entity's own page, opened by the "Open full page" button. */
  fullPageHref: string;
  /** Secondary info at the end of the top bar, e.g. created/updated times. */
  meta?: ReactNode;
  onClose: () => void;
  children: ReactNode;
}

/**
 * Right-hand panel showing an entity's detail view, portaled into the
 * dashboard's main column (beside the navigation). From `lg` up it floats
 * over the right of the column (resizable), leaving the page underneath at
 * its full width and clickable; below `lg` it covers the whole column.
 */
export const EntityPreviewPanel = ({
  entityLabel,
  entityIcon,
  fullPageHref,
  meta,
  onClose,
  children,
}: EntityPreviewPanelProps) => {
  const slot = useEntityPreviewSlot();
  const docked = useMediaQuery(breakpointUp.lg);
  const { get, setKey } = useLocalStorage<Record<string, unknown>>();
  const storedWidth = get(WIDTH_KEY);
  const [dragWidth, setDragWidth] = useState<number | null>(null);
  const preferredWidth =
    dragWidth ?? (typeof storedWidth === "number" ? storedWidth : null);

  const overlayId = useId();
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;
  const panelRef = useRef<HTMLElement>(null);

  // Focus moves into the panel when it opens, so keyboard users land in it,
  // and back to where it was (e.g. the clicked link) when it closes. Switching
  // entities keeps the panel mounted and leaves focus alone.
  useEffect(() => {
    const previouslyFocused = document.activeElement as HTMLElement | null;
    const panel = panelRef.current;
    if (panel && !panel.contains(document.activeElement)) {
      panel.focus({ preventScroll: true });
    }
    return () => {
      // Only if focus went down with the panel; not when the user has moved
      // on to something else on the page.
      const active = document.activeElement;
      if (
        (!active || active === document.body) &&
        previouslyFocused?.isConnected
      ) {
        previouslyFocused.focus({ preventScroll: true });
      }
    };
  }, []);

  // As an overlay, the panel joins the modal stack: it locks page scroll and
  // dialogs opened from it stack (and take Escape) above it.
  useEffect(() => {
    if (docked) return;
    pushOverlay(overlayId);
    return () => popOverlay(overlayId);
  }, [docked, overlayId]);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || event.defaultPrevented) return;
      if (docked ? hasOpenOverlay() : !isTopOverlay(overlayId)) return;
      if (isEditable(event.target)) return;
      onCloseRef.current();
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [docked, overlayId]);

  const startResize = (event: ReactPointerEvent<HTMLDivElement>) => {
    const panel = panelRef.current;
    const column = panel?.parentElement;
    if (!panel || !column) return;
    event.preventDefault();
    const handle = event.currentTarget;
    const startX = event.clientX;
    const startWidth = panel.getBoundingClientRect().width;
    // Clamped here too (the column doesn't resize while dragging), so the
    // handle follows the pointer back right away from past a limit, and the
    // stored width is one that fits.
    const maxWidth = column.clientWidth - MIN_PAGE_WIDTH;
    let latest = Math.round(startWidth);
    handle.setPointerCapture(event.pointerId);
    const move = (moveEvent: PointerEvent) => {
      // The handle is on the left edge: dragging left widens the panel.
      const width = startWidth + startX - moveEvent.clientX;
      latest = Math.round(Math.max(MIN_WIDTH, Math.min(width, maxWidth)));
      setDragWidth(latest);
    };
    const end = () => {
      handle.removeEventListener("pointermove", move);
      handle.removeEventListener("pointerup", end);
      handle.removeEventListener("pointercancel", end);
      setKey(WIDTH_KEY, latest);
      setDragWidth(null);
    };
    handle.addEventListener("pointermove", move);
    handle.addEventListener("pointerup", end);
    handle.addEventListener("pointercancel", end);
  };

  if (!slot) return null;

  // As a full-width overlay the panel is modal: Tab stays inside it.
  const onKeyDown = (event: ReactKeyboardEvent<HTMLElement>) => {
    if (!docked) trapTabKey(panelRef.current, event);
  };

  const panel = (
    <aside
      ref={panelRef}
      // "preview", not "details": the entity's own properties sidebar inside
      // is already labelled "<Entity> details".
      aria-label={`${entityLabel} preview`}
      role={docked ? undefined : "dialog"}
      aria-modal={docked ? undefined : true}
      tabIndex={-1}
      onKeyDown={onKeyDown}
      data-entity-preview
      className={cn(
        "flex min-h-0 flex-col bg-canvas outline-none print:hidden",
        docked
          ? // Below the mobile navigation drawer (1200) and dialogs.
            "absolute inset-y-0 right-0 z-[1100] border-l border-divider shadow-[var(--ik-shadow-8)]"
          : "absolute inset-0 z-[1210]",
      )}
      style={docked ? { width: dockedWidth(preferredWidth) } : undefined}
    >
      {docked && (
        <div
          role="separator"
          aria-orientation="vertical"
          aria-label="Resize preview panel"
          title="Drag to resize, double-click to reset"
          onPointerDown={startResize}
          onDoubleClick={() => setKey(WIDTH_KEY, undefined)}
          className={cn(
            "absolute inset-y-0 -left-1 z-10 w-2 cursor-col-resize touch-none",
            "after:absolute after:inset-y-0 after:left-[3px] after:w-0.5 after:transition-colors hover:after:bg-primary",
            dragWidth !== null && "after:bg-primary",
          )}
        />
      )}
      <div className="flex h-11 shrink-0 items-center gap-1 border-b border-divider pr-2 pl-4">
        {entityIcon && (
          <span className="inline-flex shrink-0 text-fg-muted [&_svg]:text-base">
            {entityIcon}
          </span>
        )}
        <span className="min-w-0 flex-1 truncate text-(length:--text-body2) font-medium text-fg-muted">
          {entityLabel}
        </span>
        {meta && (
          <span className="mr-1 shrink-0 text-caption whitespace-nowrap text-fg-muted">
            {meta}
          </span>
        )}
        <Tooltip title="Open full page">
          <Link
            to={fullPageHref}
            aria-label="Open full page"
            className={linkButtonClass}
          >
            <HeroArrowTopRightOnSquareIcon />
          </Link>
        </Tooltip>
        <Tooltip title="Close">
          <IconButton aria-label="Close preview" onClick={onClose}>
            <HeroXMarkIcon />
          </IconButton>
        </Tooltip>
      </div>
      <div className="@container min-h-0 flex-1 overflow-y-auto">
        <Suspense
          fallback={
            <div className="flex h-75 items-center justify-center">
              <Spinner />
            </div>
          }
        >
          {children}
        </Suspense>
      </div>
    </aside>
  );

  return createPortal(panel, slot);
};
