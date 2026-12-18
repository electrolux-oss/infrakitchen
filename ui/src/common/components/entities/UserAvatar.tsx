import { CSSProperties } from "react";

import { Tooltip, Avatar, Link } from "../../../ui";
import { cn } from "../../../utils/cn";

import { useEntityLinkNavigation } from "./EntityLink";

// Extracts up to two initials from a user identifier by splitting on whitespace, underscores, hyphens, or dots, ignoring numeric-only segments.
// Strips Backstage entity ref prefix ([<kind>:][<namespace>/]) before extracting initials.
const getInitials = (identifier: string): string => {
  const name = identifier.replace(/^(?:[^:]*:)?(?:[^/]*\/)?/, "");
  return name
    .split(/[\s_\-.]+/)
    .filter((word) => !/^\d+$/.test(word))
    .slice(0, 2)
    .map((word) => word.charAt(0).toUpperCase())
    .join("");
};

// Derives a deterministic hue from the user identifier; the tinted background
// and text colors (Label-style) are built from it in the component.
const getAvatarHue = (identifier: string): number => {
  let hash = 0;
  for (let i = 0; i < identifier.length; i++) {
    hash = identifier.charCodeAt(i) + ((hash << 5) - hash);
  }
  return Math.abs(hash) % 360;
};

export const UserAvatar = ({
  id,
  identifier,
  deactivated = false,
  className,
}: {
  id?: string;
  identifier?: string;
  /** Greys the avatar out and notes the deactivation in the tooltip. */
  deactivated?: boolean;
  className?: string;
}) => {
  // Opens the user like an entity link does (the preview panel inside the
  // dashboard); a double click opens the user's page.
  const { fullPath, onClick, onDoubleClick } = useEntityLinkNavigation(
    "user",
    id,
  );

  if (!identifier) return null;

  const avatar = (
    <Tooltip title={deactivated ? `${identifier} · Deactivated` : identifier}>
      <Avatar
        className={cn(
          "size-[1.5em] shrink-0 cursor-pointer text-[length:inherit]",
          deactivated
            ? "bg-grey-300 text-grey-600 opacity-60 dark:bg-grey-700 dark:text-grey-400"
            : [
                "bg-[hsl(var(--avatar-hue)_70%_85%)] text-[hsl(var(--avatar-hue)_60%_28%)]",
                "dark:bg-[hsl(var(--avatar-hue)_75%_18%)] dark:text-[hsl(var(--avatar-hue)_65%_77%)]",
              ],
          className,
        )}
        aria-label={deactivated ? `${identifier} (deactivated)` : undefined}
        style={{ "--avatar-hue": getAvatarHue(identifier) } as CSSProperties}
      >
        <span className="text-[0.8em] font-semibold">
          {getInitials(identifier)}
        </span>
      </Avatar>
    </Tooltip>
  );

  if (!id) return avatar;

  return (
    <Link
      href={fullPath}
      onClick={onClick}
      onDoubleClick={onDoubleClick}
      style={{ textDecoration: "none", lineHeight: 0 }}
    >
      {avatar}
    </Link>
  );
};
