import { MouseEvent, useCallback, useState } from "react";

import { HeroChevronDownIcon, HeroPlusCircleIcon } from "../../../icons";
import {
  IconButton,
  ListItemIcon,
  ListItemText,
  Menu,
  MenuItem,
  Tooltip,
} from "../../../ui";

import { useAllowedCreateEntityTypes } from "./createEntityTypes";
import { GlobalCreateDialog } from "./GlobalCreateDialog";

const QUICK_TYPE_KEYS = ["resource", "template", "project", "service"];

/** Icon-only header button: quick-create menu plus "More" for the full dialog. */
export function GlobalCreateButton() {
  const types = useAllowedCreateEntityTypes();
  const [anchorEl, setAnchorEl] = useState<HTMLElement | null>(null);
  const [dialog, setDialog] = useState<{ typeKey?: string } | null>(null);

  const handleMenuOpen = useCallback(
    (event: MouseEvent<HTMLElement>) => setAnchorEl(event.currentTarget),
    [],
  );
  const handleMenuClose = useCallback(() => setAnchorEl(null), []);
  // The dialog also closes itself when the user navigates away from the page.
  const handleClose = useCallback(() => setDialog(null), []);

  if (types.length === 0) return null;

  const quickTypes = QUICK_TYPE_KEYS.flatMap((key) => {
    const type = types.find((t) => t.key === key);
    return type ? [type] : [];
  });

  const openDialog = (typeKey?: string) => {
    setAnchorEl(null);
    setDialog({ typeKey });
  };

  return (
    <>
      <Tooltip title="Create" enterDelay={1000}>
        <IconButton
          size="small"
          className="w-auto gap-0 border border-solid border-divider px-2"
          aria-label="Create"
          aria-haspopup="menu"
          aria-expanded={Boolean(anchorEl)}
          onClick={handleMenuOpen}
        >
          <HeroPlusCircleIcon />
          <HeroChevronDownIcon className="ml-1 size-2.5!" />
        </IconButton>
      </Tooltip>
      <div
        role="separator"
        aria-orientation="vertical"
        className="ml-2.5 h-5 w-px bg-divider"
      />
      <Menu
        anchorEl={anchorEl}
        open={Boolean(anchorEl)}
        onClose={handleMenuClose}
        className="min-w-50 p-0"
        listClassName="p-0.5"
        anchorOrigin={{ vertical: "bottom", horizontal: "right" }}
        transformOrigin={{ vertical: "top", horizontal: "right" }}
      >
        {quickTypes.map((t) => (
          <MenuItem
            key={t.key}
            className="min-h-8 py-0.5"
            onClick={() => openDialog(t.key)}
          >
            <ListItemIcon className="w-4 [&_svg]:size-4">{t.icon}</ListItemIcon>
            <ListItemText className="my-0" primaryClassName="font-normal">
              {t.label}
            </ListItemText>
          </MenuItem>
        ))}
        <MenuItem className="min-h-8 py-0.5" onClick={() => openDialog()}>
          <ListItemText className="my-0" primaryClassName="font-normal">
            More...
          </ListItemText>
        </MenuItem>
      </Menu>
      {dialog && (
        <GlobalCreateDialog
          types={types}
          initialTypeKey={dialog.typeKey}
          onClose={handleClose}
        />
      )}
    </>
  );
}
