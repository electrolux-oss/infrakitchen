import { ReactNode, useState } from "react";

import { useNavigate } from "react-router";

import { HeroChevronDownIcon, HeroPlusCircleIcon } from "../../../icons";
import {
  Button,
  ListItemIcon,
  ListItemText,
  Menu,
  MenuItem,
} from "../../../ui";
import { useConfig } from "../../context/ConfigContext";
import { useRegisterCreatePrefill } from "../../context/CreateDialogContext";
import { usePermissionProvider } from "../../context/PermissionContext";
import { CreatePrefillState } from "../../hooks/useCreatePrefill";
import { useEntityPreview } from "../entity_preview/EntityPreviewContext";

export interface CreateMenuOption {
  /** Name of what gets created, e.g. "Resource". */
  label: string;
  /** Button text when this is the only option; defaults to "Create <label>". */
  buttonLabel?: string;
  icon?: ReactNode;
  /** Create page path, relative to the link prefix. */
  path: string;
  /** Navigation state the create page reads to prefill its form. */
  state?: CreatePrefillState;
  /** Shown only with access to this permission resource. */
  permission: string;
  /** Required action level for `permission`; defaults to `"write"`. */
  permissionAction?: "read" | "write" | "admin";
}

/**
 * Shortcut for creating entities from an entity (its page header, a table row
 * or card footer). Only options the user can write are kept: one becomes a
 * "Create <label>" button, several are grouped under a "Create" dropdown.
 * With `registerPrefill`, the options' prefill is also offered to the
 * header's global Create dialog while mounted.
 */
export const CreateMenuButton = ({
  options,
  className,
  registerPrefill = true,
}: {
  options: CreateMenuOption[];
  /** Forwarded to the button, e.g. `w-full` in a card footer. */
  className?: string;
  /**
   * Offer the prefill to the global Create dialog. Off for per-row buttons:
   * every row would register, and the last one would win.
   */
  registerPrefill?: boolean;
}) => {
  const { linkPrefix } = useConfig();
  const { checkActionPermission } = usePermissionProvider();
  const navigate = useNavigate();
  const [anchor, setAnchor] = useState<HTMLElement | null>(null);
  // The header's Create dialog follows the page, not the preview panel.
  const inPreview = useEntityPreview() !== null;

  // The header's global Create dialog prefills these create pages the same way.
  useRegisterCreatePrefill(
    registerPrefill && !inPreview
      ? Object.fromEntries(
          options.map((option) => [option.path, option.state ?? {}]),
        )
      : null,
  );

  const allowed = options.filter((option) =>
    checkActionPermission(
      option.permission,
      option.permissionAction ?? "write",
    ),
  );
  if (allowed.length === 0) return null;

  const open = (option: CreateMenuOption) => {
    setAnchor(null);
    navigate(`${linkPrefix}${option.path}`, { state: option.state });
  };

  if (allowed.length === 1) {
    const [option] = allowed;
    return (
      <Button
        className={className}
        startIcon={<HeroPlusCircleIcon />}
        onClick={() => open(option)}
      >
        {option.buttonLabel ?? `Create ${option.label}`}
      </Button>
    );
  }

  return (
    <>
      <Button
        className={className}
        aria-haspopup="menu"
        aria-expanded={Boolean(anchor)}
        startIcon={<HeroPlusCircleIcon />}
        endIcon={<HeroChevronDownIcon />}
        onClick={(event) => setAnchor(event.currentTarget)}
      >
        Create
      </Button>
      <Menu
        anchorEl={anchor}
        open={Boolean(anchor)}
        onClose={() => setAnchor(null)}
        anchorOrigin={{ vertical: "bottom", horizontal: "right" }}
        transformOrigin={{ vertical: "top", horizontal: "right" }}
      >
        {allowed.map((option) => (
          <MenuItem
            key={option.path}
            className="min-h-8 py-0.5"
            onClick={() => open(option)}
          >
            {option.icon && (
              <ListItemIcon className="w-4 [&_svg]:size-4">
                {option.icon}
              </ListItemIcon>
            )}
            <ListItemText className="my-0" primaryClassName="font-normal">
              {option.label}
            </ListItemText>
          </MenuItem>
        ))}
      </Menu>
    </>
  );
};
