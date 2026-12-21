import {
  HeroArrowUturnLeftIcon,
  HeroBookmarkIcon,
  HeroBookmarkSolidIcon,
} from "../../../icons";
import { IconButton, Tooltip } from "../../../ui";
import { notify } from "../../hooks/useNotification";

/**
 * Bookmark toggle for a page's saved view: outline saves the current view,
 * solid (the current view is the saved one) unsaves it, and the undo arrow
 * goes back to the saved view once the current one has moved away from it.
 */
export const SavedViewToggle = ({
  hasSaved,
  isSaved,
  hasUnsaved,
  saveTitle = "Save as default view",
  onSave,
  onUnsave,
  onRestore,
}: {
  hasSaved: boolean;
  isSaved: boolean;
  hasUnsaved: boolean;
  saveTitle?: string;
  onSave: () => void;
  onUnsave: () => void;
  onRestore: () => void;
}) => (
  <div className="flex items-center">
    {hasSaved && !isSaved ? (
      <Tooltip title="Back to saved view">
        <IconButton aria-label="Back to saved view" onClick={onRestore}>
          <HeroArrowUturnLeftIcon />
        </IconButton>
      </Tooltip>
    ) : null}
    {isSaved ? (
      <Tooltip title="Saved as default view. Click to unsave">
        <IconButton
          aria-label="Unsave view"
          onClick={() => {
            onUnsave();
            notify("View unsaved", "success");
          }}
        >
          <HeroBookmarkSolidIcon />
        </IconButton>
      </Tooltip>
    ) : hasUnsaved ? (
      <Tooltip title={saveTitle}>
        <IconButton
          aria-label="Save view"
          onClick={() => {
            onSave();
            notify("View saved", "success");
          }}
        >
          <HeroBookmarkIcon />
        </IconButton>
      </Tooltip>
    ) : null}
  </div>
);
