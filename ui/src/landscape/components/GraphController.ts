import {
  Application,
  Container,
  Graphics,
  Sprite,
  Text,
  Texture,
} from "pixi.js";

import { isPlainClick } from "../../utils/clicks";
import { cssColor, toHex } from "../../utils/cssColor";

import type { GraphLink, GraphNode, GraphProps } from "./graphTypes";
import { nodeIconSvg } from "./nodeIcons";

type Callbacks = Pick<
  GraphProps,
  "onHover" | "onSelect" | "onExpand" | "onZoomChange" | "minZoom" | "maxZoom"
>;

export interface ViewState {
  activeId: string | null;
  neighbours: Set<string>;
  matches: Set<string> | null;
  highlight: Set<string> | null;
  hiddenCategories: Set<string>;
  showText: boolean;
}

/** A node is labelled once its on-screen radius reaches this, so hubs show first. */
const LABEL_MIN_SCREEN_RADIUS = 7;
const MAX_LABELS = 400;
/** Icons appear once a node is this big on screen. */
const ICON_MIN_SCREEN_RADIUS = 10;
const MAX_ICONS = 600;
const DIMMED_ALPHA = 0.15;
const CLICK_SLOP = 4;

export class GraphController {
  private app = new Application();
  private world = new Container();
  private edgeLayer = new Graphics();
  private nodeLayer = new Graphics();
  private highlightLayer = new Graphics();
  private labelLayer = new Container();
  private labels = new Map<string, Text>();
  private iconLayer = new Container();
  private alertLayer = new Graphics();
  private icons = new Map<string, Sprite>();
  /** Member counts drawn inside cluster nodes. */
  private badges = new Map<string, Text>();
  // A texture per icon and ink colour; null while loading or if it failed
  private textures = new Map<string, Texture | null>();

  private items: GraphNode[] = [];
  private indexById = new Map<string, number>();
  private edges: [number, number][] = [];
  private colors: number[] = [];
  private visible: boolean[] = [];

  private view: ViewState = {
    activeId: null,
    neighbours: new Set(),
    matches: null,
    highlight: null,
    hiddenCategories: new Set(),
    showText: false,
  };

  private palette = {
    link: 0,
    info: 0,
    paper: 0,
    fg: 0,
    canvas: 0,
    warning: 0,
    error: 0,
  };
  private fontFamily = "sans-serif";
  private ready = false;
  private destroyed = false;
  private needsFit = true;
  private ringedCount = 0;
  private dirtyDraw = true;
  private dirtyLabels = true;
  private dirtyRender = true;
  private raf = 0;
  private lastZoomPercent = -1;
  private hoverId: string | null = null;
  private drag: {
    x: number;
    y: number;
    startX: number;
    startY: number;
    moved: boolean;
  } | null = null;
  private resizeObserver?: ResizeObserver;

  constructor(
    private host: HTMLElement,
    private callbacks: Callbacks,
  ) {}

  async init() {
    const { host, app } = this;
    await app.init({
      width: host.clientWidth || 1,
      height: host.clientHeight || 1,
      backgroundAlpha: 0,
      antialias: true,
      autoDensity: true,
      resolution: window.devicePixelRatio || 1,
      autoStart: false,
    });
    // Frames are drawn on demand, so an idle graph costs nothing
    app.stop();
    if (this.destroyed) {
      app.destroy(true, { children: true });
      return;
    }

    this.fontFamily = getComputedStyle(host).fontFamily;
    this.palette = {
      link: cssColor("var(--color-grey-500)"),
      info: cssColor("var(--color-info)"),
      paper: cssColor("var(--color-paper)"),
      fg: cssColor("var(--color-fg)"),
      canvas: cssColor("var(--color-canvas)"),
      warning: cssColor("var(--color-tint-orange-500)"),
      error: cssColor("var(--color-tint-red-500)"),
    };
    this.colors = this.items.map((n) => cssColor(n.color));

    this.world.addChild(
      this.edgeLayer,
      this.nodeLayer,
      this.highlightLayer,
      this.iconLayer,
      this.alertLayer,
      this.labelLayer,
    );
    app.stage.addChild(this.world);
    host.appendChild(app.canvas);
    app.canvas.style.display = "block";
    app.canvas.style.touchAction = "none";
    app.canvas.style.cursor = "grab";
    this.bindEvents(app.canvas);

    this.resizeObserver = new ResizeObserver(() => {
      app.renderer.resize(host.clientWidth || 1, host.clientHeight || 1);
      this.dirtyRender = true;
    });
    this.resizeObserver.observe(host);

    this.ready = true;
    this.loop();
  }

  destroy() {
    this.destroyed = true;
    cancelAnimationFrame(this.raf);
    this.resizeObserver?.disconnect();
    if (this.ready) {
      this.app.canvas.remove();
      this.app.destroy(true, { children: true });
    }
    for (const texture of this.textures.values()) texture?.destroy(true);
    this.textures.clear();
  }

  setCallbacks(callbacks: Callbacks) {
    this.callbacks = callbacks;
  }

  setData(nodes: GraphNode[], links: GraphLink[]) {
    // Smaller nodes first, so hubs are drawn over them and picked first
    this.items = nodes
      .map((n) => ({ ...n }))
      .sort((a, b) => a.radius - b.radius);
    this.indexById = new Map(this.items.map((n, i) => [n.id, i]));
    this.edges = links.flatMap((l) => {
      const s = this.indexById.get(l.source);
      const t = this.indexById.get(l.target);
      return s === undefined || t === undefined
        ? []
        : [[s, t] as [number, number]];
    });
    if (this.ready) this.colors = this.items.map((n) => cssColor(n.color));
    for (const label of this.labels.values()) label.destroy();
    this.labels.clear();
    for (const icon of this.icons.values()) icon.destroy();
    this.icons.clear();
    for (const badge of this.badges.values()) badge.destroy();
    this.badges.clear();
    this.refreshVisibility();
    this.invalidate();
  }

  setView(view: ViewState) {
    this.view = view;
    this.refreshVisibility();
    this.invalidate();
  }

  private refreshVisibility() {
    this.visible = this.items.map(
      (n) => !this.view.hiddenCategories.has(n.category),
    );
  }

  private invalidate() {
    this.dirtyDraw = true;
    this.dirtyLabels = true;
    this.dirtyRender = true;
  }

  private get zoom() {
    return this.world.scale.x;
  }

  fit() {
    if (!this.ready) return;
    let x0 = Infinity;
    let y0 = Infinity;
    let x1 = -Infinity;
    let y1 = -Infinity;
    this.items.forEach((n, i) => {
      if (!this.visible[i]) return;
      x0 = Math.min(x0, n.x - n.radius);
      y0 = Math.min(y0, n.y - n.radius);
      x1 = Math.max(x1, n.x + n.radius);
      y1 = Math.max(y1, n.y + n.radius);
    });
    if (x0 === Infinity) return;
    const { width, height } = this.app.screen;
    const zoom = this.clamp(
      Math.min(width / (x1 - x0 || 1), height / (y1 - y0 || 1)) * 0.92,
      Math.min(2.5, this.callbacks.maxZoom),
    );
    this.world.scale.set(zoom);
    this.world.position.set(
      width / 2 - ((x0 + x1) / 2) * zoom,
      height / 2 - ((y0 + y1) / 2) * zoom,
    );
    this.viewChanged();
  }

  zoomBy(factor: number) {
    if (!this.ready) return;
    const { width, height } = this.app.screen;
    this.zoomAt(width / 2, height / 2, factor);
  }

  private clamp(zoom: number, max = this.callbacks.maxZoom) {
    return Math.min(max, Math.max(this.callbacks.minZoom, zoom));
  }

  private zoomAt(px: number, py: number, factor: number) {
    const before = this.zoom;
    const after = this.clamp(before * factor);
    if (after === before) return;
    const ratio = after / before;
    this.world.scale.set(after);
    this.world.position.set(
      px - (px - this.world.x) * ratio,
      py - (py - this.world.y) * ratio,
    );
    this.viewChanged();
  }

  private viewChanged() {
    this.dirtyLabels = true;
    this.dirtyRender = true;
    // The active ring keeps a constant on-screen width
    if (this.view.activeId !== null) this.dirtyDraw = true;
    // Provider nodes switch between filled and ringed as their icon appears
    const ringed = this.items.reduce(
      (sum, n) =>
        sum +
        (n.provider && n.radius * this.zoom >= ICON_MIN_SCREEN_RADIUS ? 1 : 0),
      0,
    );
    if (ringed !== this.ringedCount) {
      this.ringedCount = ringed;
      this.dirtyDraw = true;
    }
  }

  private bindEvents(canvas: HTMLCanvasElement) {
    const local = (e: MouseEvent) => {
      const rect = canvas.getBoundingClientRect();
      return { x: e.clientX - rect.left, y: e.clientY - rect.top };
    };

    canvas.addEventListener(
      "wheel",
      (e) => {
        e.preventDefault();
        const { x, y } = local(e);
        const speed = e.ctrlKey ? 0.01 : 0.0015;
        this.zoomAt(x, y, Math.exp(-e.deltaY * speed));
      },
      { passive: false },
    );

    canvas.addEventListener("pointerdown", (e) => {
      if (e.button !== 0) return;
      const { x, y } = local(e);
      this.drag = {
        x,
        y,
        startX: x,
        startY: y,
        moved: false,
      };
      canvas.setPointerCapture(e.pointerId);
    });

    canvas.addEventListener("pointermove", (e) => {
      const { x, y } = local(e);
      const drag = this.drag;
      if (drag) {
        if (
          !drag.moved &&
          Math.hypot(x - drag.startX, y - drag.startY) < CLICK_SLOP
        ) {
          return;
        }
        drag.moved = true;
        this.world.x += x - drag.x;
        this.world.y += y - drag.y;
        this.viewChanged();
        drag.x = x;
        drag.y = y;
        canvas.style.cursor = "grabbing";
        return;
      }
      const id = this.pick(x, y);
      if (id !== this.hoverId) {
        this.hoverId = id;
        canvas.style.cursor = id ? "pointer" : "grab";
        this.callbacks.onHover(id);
      }
    });

    const release = (e: PointerEvent, cancelled: boolean) => {
      const drag = this.drag;
      this.drag = null;
      if (canvas.hasPointerCapture(e.pointerId)) {
        canvas.releasePointerCapture(e.pointerId);
      }
      canvas.style.cursor = this.hoverId ? "pointer" : "grab";
      if (drag && !drag.moved && !cancelled) {
        const { x, y } = local(e);
        this.callbacks.onSelect(this.pick(x, y), { newTab: !isPlainClick(e) });
      }
    };
    canvas.addEventListener("pointerup", (e) => release(e, false));
    canvas.addEventListener("pointercancel", (e) => release(e, true));
    canvas.addEventListener("dblclick", (e) => {
      const { x, y } = local(e);
      const id = this.pick(x, y);
      if (id) this.callbacks.onExpand?.(id);
    });
    canvas.addEventListener("pointerleave", () => {
      if (this.drag || this.hoverId === null) return;
      this.hoverId = null;
      this.callbacks.onHover(null);
    });
  }

  /** The topmost visible node under a screen point. */
  private pick(sx: number, sy: number): string | null {
    const i = this.pickIndex(sx, sy);
    return i < 0 ? null : this.items[i].id;
  }

  private pickIndex(sx: number, sy: number): number {
    const z = this.zoom;
    const x = (sx - this.world.x) / z;
    const y = (sy - this.world.y) / z;
    const slop = 2 / z;
    for (let i = this.items.length - 1; i >= 0; i--) {
      if (!this.visible[i]) continue;
      const n = this.items[i];
      const reach = n.radius + slop;
      const dx = n.x - x;
      const dy = n.y - y;
      if (dx * dx + dy * dy <= reach * reach) return i;
    }
    return -1;
  }

  private isDimmed(id: string) {
    const { activeId, neighbours, matches, highlight } = this.view;
    return (
      (activeId !== null && !neighbours.has(id)) ||
      (matches !== null && !matches.has(id)) ||
      (highlight !== null && !highlight.has(id))
    );
  }

  private loop = () => {
    if (this.destroyed) return;
    if (this.needsFit && this.items.length) {
      this.needsFit = false;
      this.fit();
    }
    if (this.dirtyDraw) {
      this.dirtyDraw = false;
      this.draw();
    }
    if (this.dirtyLabels) {
      this.dirtyLabels = false;
      this.updateLabels();
      this.updateIcons();
    }
    if (this.dirtyRender) {
      this.dirtyRender = false;
      this.app.render();
      const percent = Math.round(this.zoom * 100);
      if (percent !== this.lastZoomPercent) {
        this.lastZoomPercent = percent;
        this.callbacks.onZoomChange(this.zoom);
      }
    }
    this.raf = requestAnimationFrame(this.loop);
  };

  private draw() {
    const { items, visible, colors, palette } = this;
    const { activeId, neighbours } = this.view;
    const z = this.zoom;

    const normal: number[] = [];
    const faded: number[] = [];
    const active: number[] = [];
    this.edges.forEach(([s, t], e) => {
      if (!visible[s] || !visible[t]) return;
      const a = items[s].id;
      const b = items[t].id;
      if (activeId !== null && (a === activeId || b === activeId)) {
        active.push(e);
      } else if (this.isDimmed(a) || this.isDimmed(b)) {
        faded.push(e);
      } else {
        normal.push(e);
      }
    });
    const edgeG = this.edgeLayer.clear();
    const stroke = (list: number[], color: number, alpha: number) => {
      if (!list.length) return;
      for (const e of list) {
        const [s, t] = this.edges[e];
        edgeG.moveTo(items[s].x, items[s].y).lineTo(items[t].x, items[t].y);
      }
      edgeG.stroke({ width: 1, color, alpha, pixelLine: true });
    };
    stroke(faded, palette.link, 0.06);
    // Thousands of edges at rest are noise; the active node's links stand out
    // Sparse graphs need visible links; dense ones turn into a solid mass
    const density = Math.min(1, 150 / Math.max(normal.length, 1));
    stroke(normal, palette.link, 0.06 + 0.3 * density);
    stroke(active, palette.info, 1);

    const nodeG = this.nodeLayer.clear();
    const highlightG = this.highlightLayer.clear();
    const paint = (g: Graphics, i: number, alpha: number) => {
      const n = items[i];
      if (n.inactive) {
        g.circle(n.x, n.y, n.radius).fill({
          color: palette.paper,
          alpha: alpha * 0.6,
        });
        // Dashed outline, as Pixi has no dashed stroke
        const dashes = Math.max(8, Math.min(36, Math.round(n.radius * z)));
        const step = (Math.PI * 2) / dashes;
        for (let d = 0; d < dashes; d++) {
          const a = d * step;
          g.moveTo(n.x + Math.cos(a) * n.radius, n.y + Math.sin(a) * n.radius);
          g.arc(n.x, n.y, n.radius, a, a + step * 0.55);
        }
        g.stroke({ width: 1.5, color: colors[i], alpha: alpha * 0.8 });
      } else if (n.provider && n.radius * z >= ICON_MIN_SCREEN_RADIUS) {
        g.circle(n.x, n.y, n.radius).fill({ color: palette.paper, alpha });
        g.circle(n.x, n.y, n.radius).stroke({
          width: 2,
          color: colors[i],
          alpha,
        });
      } else {
        g.circle(n.x, n.y, n.radius).fill({ color: colors[i], alpha });
        if (n.count) {
          g.circle(n.x, n.y, n.radius).stroke({
            width: 3,
            color: palette.paper,
            alpha,
          });
        }
      }
    };
    items.forEach((n, i) => {
      if (!visible[i]) return;
      if (activeId !== null && neighbours.has(n.id)) {
        paint(highlightG, i, 1);
      } else {
        paint(nodeG, i, this.isDimmed(n.id) ? DIMMED_ALPHA : 1);
      }
    });
    const activeIndex =
      activeId === null ? undefined : this.indexById.get(activeId);
    if (activeIndex !== undefined && visible[activeIndex]) {
      const n = items[activeIndex];
      highlightG
        .circle(n.x, n.y, n.radius + 2 / z)
        .stroke({ width: 2 / z, color: palette.info });
    }
  }

  /** Icons on a ring are inked like text; those on a filled node are white. */
  private iconTexture(n: GraphNode): Texture | undefined {
    const inked = Boolean(n.provider) || Boolean(n.inactive);
    const key = `${n.provider ?? n.category}:${inked ? "ink" : "white"}`;
    const cached = this.textures.get(key);
    if (cached !== undefined) return cached ?? undefined;
    this.textures.set(key, null);
    const svg = nodeIconSvg(n.category, n.provider);
    if (!svg) return undefined;
    const ink = inked ? toHex(this.palette.fg) : "#ffffff";
    const image = new Image();
    image.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(
      svg.replaceAll("currentColor", ink),
    )}`;
    image
      .decode()
      .then(() => {
        if (this.destroyed) return;
        this.textures.set(key, Texture.from(image));
        this.dirtyLabels = true;
        this.dirtyRender = true;
      })
      .catch(() => undefined);
    return undefined;
  }

  /** Icons sit above every node, so one under a bigger node would show through it. */
  private isCovered(index: number) {
    const { items, visible } = this;
    const n = items[index];
    for (let j = index + 1; j < items.length; j++) {
      const other = items[j];
      if (!visible[j] || other.radius <= n.radius) continue;
      if (Math.hypot(other.x - n.x, other.y - n.y) < other.radius) return true;
    }
    return false;
  }

  private showBadge(index: number, count: number) {
    const n = this.items[index];
    let badge = this.badges.get(n.id);
    if (!badge) {
      badge = new Text({
        text: String(count),
        style: {
          fontFamily: this.fontFamily,
          fontSize: 14,
          fontWeight: "700",
          fill: "#ffffff",
        },
        resolution: Math.max(2, window.devicePixelRatio || 1),
      });
      badge.anchor.set(0.5);
      this.iconLayer.addChild(badge);
      this.badges.set(n.id, badge);
    }
    // Constant on-screen size, shrunk to fit inside the disc
    badge.scale.set(1 / this.zoom);
    const fit = Math.min(1, (n.radius * 1.5) / badge.width);
    badge.scale.set(fit / this.zoom);
    badge.position.set(n.x, n.y);
    badge.alpha = this.isDimmed(n.id) ? DIMMED_ALPHA : 1;
    badge.visible = !this.isCovered(index);
  }

  private updateIcons() {
    const { items, visible, icons } = this;
    const z = this.zoom;
    const { width, height } = this.app.screen;
    const x0 = -this.world.x / z;
    const y0 = -this.world.y / z;
    const x1 = x0 + width / z;
    const y1 = y0 + height / z;

    for (const icon of icons.values()) icon.visible = false;
    for (const badge of this.badges.values()) badge.visible = false;
    const alertG = this.alertLayer.clear();

    let shown = 0;
    for (let i = items.length - 1; i >= 0 && shown < MAX_ICONS; i--) {
      const n = items[i];
      if (!visible[i] || n.radius * z < ICON_MIN_SCREEN_RADIUS) continue;
      if (n.count) {
        this.showBadge(i, n.count);
        continue;
      }
      if (n.x < x0 || n.x > x1 || n.y + n.radius < y0 || n.y - n.radius > y1) {
        continue;
      }
      if (this.isCovered(i)) continue;
      if (n.alert) this.drawAlert(alertG, n);
      const texture = this.iconTexture(n);
      if (!texture) continue;
      let icon = icons.get(n.id);
      if (!icon) {
        icon = new Sprite({ anchor: 0.5 });
        this.iconLayer.addChild(icon);
        icons.set(n.id, icon);
      }
      icon.texture = texture;
      const size = n.radius * (n.provider ? 1.2 : 1.1);
      icon.width = size;
      icon.height = size;
      icon.position.set(n.x, n.y);
      icon.alpha = this.isDimmed(n.id) ? DIMMED_ALPHA : 1;
      icon.visible = true;
      shown++;
    }
  }

  /** A small "!" marker on the node's corner, a constant size on screen. */
  private drawAlert(g: Graphics, n: GraphNode) {
    // Sized from the node, so it grows and shrinks with it
    const r = n.radius * 0.38;
    const alpha = this.isDimmed(n.id) ? DIMMED_ALPHA : 1;
    const cx = n.x + n.radius * 0.72;
    const cy = n.y - n.radius * 0.72;
    const color =
      n.alert === "archived" ? this.palette.error : this.palette.warning;
    g.circle(cx, cy, r).fill({ color, alpha });
    g.circle(cx, cy, r).stroke({
      width: r * 0.25,
      color: this.palette.paper,
      alpha,
    });
    g.rect(cx - r * 0.13, cy - r * 0.53, r * 0.26, r * 0.6).fill({
      color: 0xffffff,
      alpha,
    });
    g.circle(cx, cy + r * 0.4, r * 0.17).fill({ color: 0xffffff, alpha });
  }

  private makeLabel(text: string): Text {
    const label = new Text({
      text,
      style: {
        fontFamily: this.fontFamily,
        fontSize: 12,
        fill: this.palette.fg,
        align: "center",
        stroke: { color: this.palette.canvas, width: 3 },
      },
      resolution: Math.max(2, window.devicePixelRatio || 1),
    });
    label.anchor.set(0.5, 0);
    this.labelLayer.addChild(label);
    return label;
  }

  private updateLabels() {
    const { items, visible, labels } = this;
    const { activeId, matches, showText } = this.view;
    const z = this.zoom;
    const { width, height } = this.app.screen;
    const x0 = -this.world.x / z;
    const y0 = -this.world.y / z;
    const x1 = x0 + width / z;
    const y1 = y0 + height / z;

    for (const label of labels.values()) label.visible = false;

    let shown = 0;
    // Biggest first, so hubs win the label budget
    for (let i = items.length - 1; i >= 0 && shown < MAX_LABELS; i--) {
      if (!visible[i]) continue;
      const n = items[i];
      const isActive = n.id === activeId;
      const matched = matches?.has(n.id) ?? false;
      const auto =
        showText &&
        n.radius * z >= LABEL_MIN_SCREEN_RADIUS &&
        !this.isDimmed(n.id);
      if (!isActive && !matched && !auto) continue;
      if (n.x < x0 || n.x > x1 || n.y + n.radius < y0 || n.y > y1) continue;

      const text = isActive && n.subtitle ? `${n.name}\n${n.subtitle}` : n.name;
      let label = labels.get(n.id);
      if (!label) {
        label = this.makeLabel(text);
        labels.set(n.id, label);
      } else if (label.text !== text) {
        label.text = text;
      }
      label.style.fontWeight = isActive || matched ? "600" : "400";
      label.scale.set(1 / z);
      label.position.set(n.x, n.y + n.radius + 3 / z);
      label.visible = true;
      shown++;
    }
  }
}
