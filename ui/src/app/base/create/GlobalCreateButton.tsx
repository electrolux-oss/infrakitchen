import { useCallback, useState } from "react";

import { HeroPlusCircleIcon } from "../../../icons";
import { Button, IconButton, Tooltip } from "../../../ui";

import { useAllowedCreateEntityTypes } from "./createEntityTypes";
import { GlobalCreateDialog } from "./GlobalCreateDialog";

/** Header "Create" button opening the global Create dialog. */
export function GlobalCreateButton() {
  const types = useAllowedCreateEntityTypes();
  const [open, setOpen] = useState(false);

  const handleOpen = useCallback(() => setOpen(true), []);
  // The dialog also closes itself when the user navigates away from the page.
  const handleClose = useCallback(() => setOpen(false), []);

  if (types.length === 0) return null;

  return (
    <>
      <Button
        startIcon={<HeroPlusCircleIcon />}
        onClick={handleOpen}
        className="mr-2 hidden sm:inline-flex"
      >
        Create
      </Button>
      <Tooltip title="Create" enterDelay={1000}>
        <IconButton
          className="mr-1 sm:hidden"
          size="small"
          aria-label="Create"
          onClick={handleOpen}
        >
          <HeroPlusCircleIcon />
        </IconButton>
      </Tooltip>
      {open && <GlobalCreateDialog types={types} onClose={handleClose} />}
    </>
  );
}
