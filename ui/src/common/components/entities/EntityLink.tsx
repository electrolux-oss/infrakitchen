import React, { FC, useCallback } from "react";

import { useNavigate } from "react-router";

import { HeroArrowTopRightOnSquareIcon } from "../../../icons";
import { Link, Tooltip } from "../../../ui";
import { isInOverlay } from "../../../ui/overlayStack";
import { isPlainClick } from "../../../utils/clicks";
import { cn } from "../../../utils/cn";
import { useConfig } from "../../context";
import { useEntityPreviewPage } from "../entity_preview/EntityPreviewSlot";
import { useOpenEntityPeek } from "../entity_preview/useEntityPeek";

import { entityPath } from "./entityPath";

/** Group class to put on the element wrapping an entity link and its icon. */
export const ENTITY_LINK_GROUP = "group/entity-link";

/**
 * Click behaviour shared by entity links. Inside the dashboard (which hosts
 * the preview panel) a plain click opens the entity in the right-hand panel;
 * elsewhere, for entity types without a preview, or inside a dialog or
 * popover (the panel would open beneath it), it navigates to the detail page.
 * `openFullPage` always navigates, for the trailing icon; `onDoubleClick`
 * does the same for the link itself, so a double click opens the full page.
 */
export function useEntityLinkNavigation(entityName?: string, id?: string) {
  const { linkPrefix } = useConfig();
  const navigate = useNavigate();
  // Stable across navigations: links don't re-render on URL changes.
  const openPeek = useOpenEntityPeek();
  const getPreviewPage = useEntityPreviewPage();

  // Plain clicks stay in the app; modified and middle clicks keep the
  // browser's default (new tab or window) on the real href.
  const fullPath = entityPath(linkPrefix, entityName ?? "", id ?? "");
  // Only inside the dashboard, which hosts the panel.
  const canPeek = !!openPeek && !!id && getPreviewPage(entityName) !== null;

  const onClick = useCallback(
    (e: React.MouseEvent<HTMLElement>) => {
      if (!isPlainClick(e)) return;
      e.preventDefault();
      if (canPeek && openPeek && entityName && id && !isInOverlay(e.target)) {
        // Don't also trigger a clickable row or card around the link.
        e.stopPropagation();
        openPeek(entityName, id);
      } else {
        navigate(fullPath);
      }
    },
    [canPeek, entityName, id, openPeek, navigate, fullPath],
  );

  const openFullPage = useCallback(
    (e: React.MouseEvent<HTMLElement>) => {
      e.stopPropagation();
      if (!isPlainClick(e)) return;
      e.preventDefault();
      navigate(fullPath);
    },
    [navigate, fullPath],
  );

  const onDoubleClick = useCallback(
    (e: React.MouseEvent<HTMLElement>) => {
      e.stopPropagation();
      if (!isPlainClick(e)) return;
      e.preventDefault();
      navigate(fullPath);
    },
    [navigate, fullPath],
  );

  return { fullPath, canPeek, onClick, onDoubleClick, openFullPage };
}

interface OpenFullPageIconProps {
  href: string;
  onClick: (e: React.MouseEvent<HTMLElement>) => void;
  /** Entity name, for the accessible label. */
  label?: string;
}

/**
 * Icon link to an entity's full page, placed after an entity link that opens
 * the preview panel. Always visible.
 */
export const OpenFullPageIcon: FC<OpenFullPageIconProps> = ({
  href,
  onClick,
  label,
}) => (
  <Tooltip title="Open full page">
    <Link
      href={href}
      onClick={onClick}
      aria-label={label ? `Open ${label} full page` : "Open full page"}
      underline="none"
      color="inherit"
      className={cn(
        "inline-flex size-5 shrink-0 items-center justify-center rounded text-fg-muted",
        "hover:bg-hover hover:text-primary focus-visible:outline-2 focus-visible:outline-primary",
      )}
    >
      <HeroArrowTopRightOnSquareIcon className="text-[14px]" />
    </Link>
  </Tooltip>
);

interface EntityLinkProps {
  id: string;
  entityName?: string;
  name?: string;
  identifier?: string;
  className?: string;
  /** Truncate the link text on a single line with an ellipsis (full text in a tooltip). */
  noWrap?: boolean;
}

/**
 * Renders a link to an entity. Inside the dashboard, a plain click opens the
 * entity in the right-hand preview panel; a double click, or the icon after
 * it, opens the full detail page. Modified clicks on either keep
 * the browser's default on the detail page URL.
 * Used internally by Entity and CodeRepository — render those instead.
 */
export const EntityLink: FC<EntityLinkProps> = ({
  id,
  entityName,
  name,
  identifier,
  className,
  noWrap = false,
}) => {
  const displayText = name || identifier;
  const { fullPath, canPeek, onClick, onDoubleClick, openFullPage } =
    useEntityLinkNavigation(entityName, id);

  return (
    <div
      className={cn(
        ENTITY_LINK_GROUP,
        "inline-flex items-center gap-1",
        noWrap && "flex min-w-0 shrink overflow-hidden",
      )}
    >
      <Link
        className={cn(noWrap && "min-w-0 flex-1", className)}
        href={fullPath}
        onClick={onClick}
        onDoubleClick={onDoubleClick}
        title={noWrap ? displayText : undefined}
        style={{
          cursor: "pointer",
          ...(noWrap
            ? {
                whiteSpace: "nowrap",
                overflow: "hidden",
                textOverflow: "ellipsis",
              }
            : { whiteSpace: "normal" }),
        }}
      >
        {displayText}
      </Link>
      {canPeek && (
        <OpenFullPageIcon
          href={fullPath}
          onClick={openFullPage}
          label={displayText}
        />
      )}
    </div>
  );
};
