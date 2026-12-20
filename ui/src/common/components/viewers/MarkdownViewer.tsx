import { FC, MouseEvent, ReactNode } from "react";

import ReactMarkdown from "react-markdown";
import { useNavigate } from "react-router";

import remarkGfm from "remark-gfm";

import {
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Link,
} from "../../../ui";
import { isPlainClick } from "../../../utils/clicks";
import { cn } from "../../../utils/cn";
import { useConfig } from "../../context/ConfigContext";
import { InlineCode } from "../code/InlineCode";
import { useEntityLinkNavigation } from "../entities/EntityLink";

interface MarkdownViewerProps {
  content: string;
  className?: string;
  /** Hide the copy affordance on inline code (e.g. read-only contexts). */
  disableInlineCodeCopy?: boolean;
  /**
   * Open links to a path of this site (`/…`, relative to the link prefix)
   * inside the app instead of in a new tab, e.g. entity links written by AI
   * chat.
   */
  internalLinks?: boolean;
  /**
   * Load images. Turn off for untrusted content (e.g. AI answers): an image
   * loads without a click, so its URL could carry data out of the page.
   * Images are then shown as links.
   */
  allowImages?: boolean;
}

/**
 * The path of a link to this site, or null for any other link. Browsers read
 * `/\host` (and `/<tab>/host`) as `//host`, another site, so the link is
 * resolved the way the browser would before it is trusted.
 */
const internalPath = (href?: string): string | null => {
  if (!href?.startsWith("/")) return null;
  try {
    const url = new URL(href, window.location.origin);
    if (url.origin !== window.location.origin) return null;
    return `${url.pathname}${url.search}${url.hash}`;
  } catch {
    return null;
  }
};

/**
 * The entity a link points to, from its detail page path `/<type>s/<id>`,
 * e.g. `/resources/0b6f…`. Longer paths (a tab, or pages such as
 * `/blueprints/<id>/use`) are not entities and navigate instead.
 */
const entityOfPath = (path: string): { type: string; id: string } | null => {
  if (/[?#]/.test(path)) return null;
  const segments = path.slice(1).split("/");
  if (segments.length !== 2) return null;
  const [plural, encodedId] = segments;
  if (!plural.endsWith("s") || !encodedId) return null;
  try {
    return { type: plural.slice(0, -1), id: decodeURIComponent(encodedId) };
  } catch {
    return null;
  }
};

/**
 * A link inside the app. A link to an entity opens it in the preview panel,
 * like other entity links, when the page hosts one; other links navigate.
 */
const InternalLink: FC<{ path: string; children?: ReactNode }> = ({
  path: sitePath,
  children,
}) => {
  const { linkPrefix } = useConfig();
  const navigate = useNavigate();
  const path = `${linkPrefix}${sitePath.slice(1)}`;
  const entity = entityOfPath(sitePath);
  const { canPeek, onClick: openEntity } = useEntityLinkNavigation(
    entity?.type,
    entity?.id,
  );
  const handleClick = (event: MouseEvent<HTMLAnchorElement>) => {
    if (canPeek) {
      openEntity(event);
      return;
    }
    // modified clicks keep the browser's open-in-new-tab behavior
    if (!isPlainClick(event)) return;
    event.preventDefault();
    navigate(path);
  };
  return (
    <Link href={path} onClick={handleClick}>
      {children}
    </Link>
  );
};

/**
 * Renders Markdown content with the app's typography styles.
 * Supports tables, strikethrough and task-list syntax (GFM-style).
 */
export const MarkdownViewer: FC<MarkdownViewerProps> = ({
  content,
  className,
  disableInlineCodeCopy = false,
  internalLinks = false,
  allowImages = true,
}) => {
  return (
    <div
      className={cn(
        "[&>*:first-of-type]:mt-0 [&>*:last-child]:mb-0",
        className,
      )}
    >
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          h1: ({ children }) => (
            <h1 className="m-0 mt-6 mb-3 text-h5">{children}</h1>
          ),
          h2: ({ children }) => (
            <h2 className="m-0 mt-6 mb-2.5 text-h6">{children}</h2>
          ),
          h3: ({ children }) => (
            <h3 className="m-0 mt-5 mb-2 text-subtitle1 font-semibold text-grey-500">
              {children}
            </h3>
          ),
          h4: ({ children }) => (
            <h4 className="m-0 mt-4 mb-1.5 text-subtitle2 font-semibold text-grey-500">
              {children}
            </h4>
          ),
          h5: ({ children }) => (
            <h5 className="m-0 mt-4 mb-1.5 text-subtitle2 font-semibold text-grey-500">
              {children}
            </h5>
          ),
          h6: ({ children }) => (
            <h6 className="m-0 mt-4 mb-1.5 text-subtitle2 font-semibold text-grey-500">
              {children}
            </h6>
          ),
          p: ({ children }) => (
            <p className="m-0 mb-3 text-body2 leading-[1.7]">{children}</p>
          ),
          a: ({ href, children }) => {
            const path = internalLinks ? internalPath(href) : null;
            return path !== null ? (
              <InternalLink path={path}>{children}</InternalLink>
            ) : (
              <Link href={href} target="_blank" rel="noopener noreferrer">
                {children}
              </Link>
            );
          },
          ul: ({ children }) => <ul className="mb-3 pl-6">{children}</ul>,
          ol: ({ children }) => <ol className="mb-3 pl-6">{children}</ol>,
          li: ({ children }) => (
            <li className="mb-1 leading-[1.7]">{children}</li>
          ),
          blockquote: ({ children }) => (
            <blockquote className="my-3 ml-0 border-l-4 border-divider pl-4 text-fg-muted italic">
              {children}
            </blockquote>
          ),
          code: ({ className, children }) => {
            const isBlock = /language-/.test(className || "");
            if (isBlock) {
              return (
                <pre className="mb-3 overflow-auto rounded-code bg-hover p-3 font-mono text-[0.85em]">
                  <code className="font-[inherit]">{children}</code>
                </pre>
              );
            }
            return (
              <InlineCode disableCopy={disableInlineCodeCopy}>
                {children}
              </InlineCode>
            );
          },
          pre: ({ children }) => <>{children}</>,
          table: ({ children }) => (
            <TableContainer className="my-3">
              <Table size="small">{children}</Table>
            </TableContainer>
          ),
          thead: ({ children }) => <TableHead>{children}</TableHead>,
          tbody: ({ children }) => <TableBody>{children}</TableBody>,
          tr: ({ children }) => <TableRow>{children}</TableRow>,
          th: ({ children }) => (
            <TableCell className="font-semibold">{children}</TableCell>
          ),
          td: ({ children }) => <TableCell>{children}</TableCell>,
          hr: () => <hr className="my-4 border-0 border-t border-divider" />,
          img: ({ src, alt }) =>
            allowImages ? (
              <img
                className="h-auto max-w-full rounded-surface"
                src={src}
                alt={alt}
              />
            ) : (
              <Link href={src} target="_blank" rel="noopener noreferrer">
                {alt || "image"}
              </Link>
            ),
        }}
      >
        {content}
      </ReactMarkdown>
    </div>
  );
};
