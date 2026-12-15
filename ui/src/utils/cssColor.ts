let scratch: CanvasRenderingContext2D | undefined;

/** Resolves any CSS colour, variables and colour-mix() included, to 0xRRGGBB. */
export function cssColor(value: string): number {
  const probe = document.createElement("span");
  probe.style.color = value;
  document.body.appendChild(probe);
  const resolved = getComputedStyle(probe).color;
  probe.remove();
  scratch ??= document
    .createElement("canvas")
    .getContext("2d", { willReadFrequently: true })!;
  scratch.clearRect(0, 0, 1, 1);
  scratch.fillStyle = resolved;
  scratch.fillRect(0, 0, 1, 1);
  const [r, g, b] = scratch.getImageData(0, 0, 1, 1).data;
  return (r << 16) | (g << 8) | b;
}

export function toHex(color: number): string {
  return `#${color.toString(16).padStart(6, "0")}`;
}
