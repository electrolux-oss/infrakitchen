import { renderToStaticMarkup } from "react-dom/server";

import {
  HeroCircleStackIcon,
  HeroFolderIcon,
  HeroRectangleStackIcon,
  HeroSquare3Stack3DIcon,
} from "../../icons";
import { getProviderIcon } from "../../icons/Icons";

const SIZE = 128;

const KIND_ICON: Record<string, typeof HeroFolderIcon> = {
  project: HeroFolderIcon,
  resource: HeroCircleStackIcon,
  service: HeroRectangleStackIcon,
  template: HeroSquare3Stack3DIcon,
};

/**
 * Standalone SVG for a node's icon: the provider's brand icon when it has
 * one, else the icon of its kind. Paints with `currentColor`, which the
 * caller swaps for a real colour since the SVG is drawn outside the DOM.
 */
export function nodeIconSvg(
  category: string,
  provider?: string,
): string | undefined {
  let icon;
  if (provider) {
    const Provider = getProviderIcon(provider);
    icon = <Provider width={SIZE} height={SIZE} />;
  } else {
    const Kind = KIND_ICON[category];
    if (!Kind) return undefined;
    icon = <Kind width={SIZE} height={SIZE} fill="currentColor" />;
  }
  const svg = renderToStaticMarkup(icon);
  return svg.includes("xmlns=")
    ? svg
    : svg.replace("<svg", '<svg xmlns="http://www.w3.org/2000/svg"');
}
