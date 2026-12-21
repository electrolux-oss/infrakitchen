"use client";
import * as React from "react";

import { cn } from "../utils/cn";

import { useEntityPreview } from "./components/entity_preview/EntityPreviewContext";
import { useDocumentTitle } from "./hooks/useDocumentTitle";

export interface PageContainerProps {
  children?: React.ReactNode;
  title?: React.ReactNode;
  /** Icon rendered before the title, styled by the container */
  icon?: React.ReactNode;
  description?: React.ReactNode;
  /** Browser tab title; defaults to `title` when it is a string */
  documentTitle?: string;
  /** Page-level notice (e.g. an alert) rendered above the page header */
  banner?: React.ReactNode;
  /** Label/content rendered inline next to the title (e.g. entity status) */
  titleAdornment?: React.ReactNode;
  /** Actions/buttons to render at the right side of the page header */
  actions?: React.ReactNode;
  /** Actions/buttons to render at the bottom of the page, centered */
  bottomActions?: React.ReactNode;
  /** Stretch the content to the remaining height, e.g. for a full-page editor */
  fill?: boolean;
}

export default function PageContainer(props: PageContainerProps) {
  const {
    children,
    title,
    icon,
    description,
    documentTitle,
    titleAdornment = null,
    banner = null,
    actions = null,
    bottomActions = null,
    fill = false,
  } = props;

  // Inside the preview panel: compact, and the browser tab keeps the title of
  // the page underneath.
  const inPreview = useEntityPreview() !== null;

  useDocumentTitle(
    inPreview
      ? undefined
      : (documentTitle ?? (typeof title === "string" ? title : undefined)),
  );

  return (
    <div
      className={cn(
        "box-border flex w-full flex-1 flex-col",
        inPreview ? "px-4" : "px-4 sm:px-6",
      )}
    >
      <div
        className={cn(
          "flex min-h-0 flex-1 flex-col gap-4",
          inPreview ? "my-3" : "my-4",
        )}
      >
        <div className="flex flex-col">
          {banner}
          <div
            className={cn(
              "flex flex-row flex-wrap justify-between",
              inPreview ? "gap-3" : "mt-4 gap-4",
            )}
          >
            <div className="flex min-w-0 flex-col wrap-anywhere">
              {title ? (
                <h1
                  className={cn(
                    "m-0 text-h5 font-semibold",
                    // When the name and its labels (status chips) don't fit on
                    // one line, the labels move below the name instead of
                    // squeezing it into a sliver.
                    (icon || titleAdornment) &&
                      "flex flex-wrap items-center gap-x-2 gap-y-1.5",
                  )}
                >
                  {/* The icon stays next to the name. */}
                  <span
                    className={cn(
                      "min-w-0",
                      icon && "flex max-w-full items-center gap-2",
                    )}
                  >
                    {icon ? (
                      <span className="inline-flex shrink-0 text-[1.25em] text-primary">
                        {icon}
                      </span>
                    ) : null}
                    <span className="min-w-0">{title}</span>
                  </span>
                  {titleAdornment ? (
                    <span className="flex max-w-full flex-wrap items-center gap-2 empty:hidden">
                      {titleAdornment}
                    </span>
                  ) : null}
                </h1>
              ) : null}
              {description ? (
                <p className="m-0 mt-2 text-body2 text-fg-muted">
                  {description}
                </p>
              ) : null}
            </div>
            <div className="ml-auto flex flex-row flex-wrap gap-2">
              {actions}
            </div>
          </div>
        </div>
        <div
          className={cn(
            "flex min-h-0 min-w-0 flex-col",
            // The scroll box also clips sideways: the padding keeps focus
            // outlines at the content edge visible, the margin keeps alignment.
            fill ? "flex-1" : "-mx-1 items-center overflow-y-auto px-1",
          )}
        >
          {children}
        </div>
        {bottomActions ? (
          // Spans the page padding, so content scrolling underneath doesn't
          // show at its sides.
          <div
            className={cn(
              "sticky bottom-0 z-10 flex items-center justify-center gap-4 border-0 border-t border-solid border-divider bg-canvas py-3",
              inPreview ? "-mx-4 px-4" : "-mx-4 px-4 sm:-mx-6 sm:px-6",
            )}
          >
            {bottomActions}
          </div>
        ) : null}
      </div>
    </div>
  );
}
