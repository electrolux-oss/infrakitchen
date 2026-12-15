import {
  HeroArrowsPointingInIcon,
  HeroArrowsPointingOutIcon,
  HeroEyeIcon,
  HeroEyeSlashIcon,
  HeroViewfinderCircleIcon,
} from "../../icons";
import { IconButton, Tooltip } from "../../ui";

const BUTTON_CLASS = "border border-divider bg-paper hover:bg-hover";

export function CanvasToolbar({
  showText,
  onToggleText,
  onFit,
  fullscreen,
  onToggleFullscreen,
}: {
  showText: boolean;
  onToggleText: () => void;
  onFit: () => void;
  fullscreen: boolean;
  onToggleFullscreen: () => void;
}) {
  return (
    <div className="absolute top-2 right-2 z-10 flex gap-2">
      <Tooltip title={showText ? "Hide labels" : "Show labels"}>
        <IconButton
          className={BUTTON_CLASS}
          size="small"
          aria-label={showText ? "Hide labels" : "Show labels"}
          aria-pressed={showText}
          onClick={onToggleText}
        >
          {showText ? (
            <HeroEyeIcon fontSize="small" />
          ) : (
            <HeroEyeSlashIcon fontSize="small" />
          )}
        </IconButton>
      </Tooltip>
      <Tooltip title="Fit to view">
        <IconButton
          className={BUTTON_CLASS}
          size="small"
          aria-label="Fit to view"
          onClick={onFit}
        >
          <HeroViewfinderCircleIcon fontSize="small" />
        </IconButton>
      </Tooltip>
      <Tooltip title={fullscreen ? "Exit fullscreen" : "Fullscreen"}>
        <IconButton
          className={BUTTON_CLASS}
          size="small"
          aria-label={fullscreen ? "Exit fullscreen" : "Enter fullscreen"}
          onClick={onToggleFullscreen}
        >
          {fullscreen ? (
            <HeroArrowsPointingInIcon fontSize="small" />
          ) : (
            <HeroArrowsPointingOutIcon fontSize="small" />
          )}
        </IconButton>
      </Tooltip>
    </div>
  );
}
