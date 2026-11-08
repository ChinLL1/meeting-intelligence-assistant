/*!
 * Liquid glass refraction: bends the page behind a panel through the panel's edge.
 *
 * Ported to plain TypeScript from the Angular directive in stormaref/LiquidGlassSkill
 * (https://github.com/stormaref/LiquidGlassSkill), MIT, Copyright (c) 2026 Aref Azizian.
 *
 * The refraction field is a port of the fragment shader in liquid-glass-js
 * (https://github.com/dashersw/liquid-glass-js) — Copyright (c) 2025 Armagan
 * Amcalar, MIT. Permission is hereby granted, free of charge, to any person
 * obtaining a copy of that software to deal in it without restriction,
 * provided this notice travels with it; it is provided "as is", without
 * warranty of any kind. Keep this header on any copy or port.
 *
 * How it works: for each glass element a displacement map is baked into a canvas, wrapped
 * in an SVG filter (feImage -> feDisplacementMap -> feGaussianBlur) and applied as
 * `backdrop-filter: url(#id)`. Only Chromium renders that, so other browsers are left on
 * the stylesheet's plain blur. Same-size elements share one filter.
 */

interface GlassConfig {
  edgeIntensity: number;
  rimIntensity: number;
  baseIntensity: number;
  edgeDistance: number;
  rimDistance: number;
  baseDistance: number;
  cornerBoost: number;
  rippleEffect: number;
  blurRadius: number;
  /** Distortion across the middle of the panel; off keeps the text legible. */
  warp: boolean;
}

/** The repo's tuned preset. */
const PRESET: GlassConfig = {
  edgeIntensity: 0.015,
  rimIntensity: 0.028,
  baseIntensity: 0.05,
  edgeDistance: 0.5,
  rimDistance: 1.7,
  baseDistance: 0.2,
  cornerBoost: 0.06,
  rippleEffect: 0.26,
  blurRadius: 2,
  warp: false,
};

/** The rim bends light in a 1-2 px band; a 2x map keeps that band crisp. */
const SUPERSAMPLE = 2;
/** Caps the baked map's longest edge so big panels stay cheap to bake. */
const MAX_MAP_EDGE = 1400;
/** feGaussianBlur stdDeviation per unit of blurRadius, fitted upstream. */
const BLUR_STD_PER_RADIUS = 0.35;
const SVG_NS = 'http://www.w3.org/2000/svg';

interface FilterEntry {
  id: string;
  node: SVGFilterElement;
  refs: number;
}

interface Attached {
  observer: ResizeObserver;
  key: string | null;
}

const filters = new Map<string, FilterEntry>();
const attached = new Map<HTMLElement, Attached>();
let defs: SVGSVGElement | null = null;
let nextId = 0;
let frame = 0;
const pending = new Set<HTMLElement>();

/** SVG backdrop filters render in Chromium only, and Safari passes @supports while painting
 *  nothing, so this checks the engine instead. */
function isSupported(): boolean {
  if (matchMedia('(prefers-reduced-transparency: reduce)').matches) return false;
  const brands = (navigator as Navigator & { userAgentData?: { brands: { brand: string }[] } }).userAgentData?.brands;
  if (brands) return brands.some((b) => /Chromium|Google Chrome|Microsoft Edge/i.test(b.brand));
  return /Chrome\//.test(navigator.userAgent);
}

/**
 * Attaches refraction to every element matching `selector`, now and as React renders more.
 * Returns a function that detaches everything.
 */
export function startLiquidGlass(selector: string): () => void {
  if (!isSupported()) return () => undefined;

  // Each call looks after only the elements it attached, so two calls never undo each other.
  const mine = new Set<HTMLElement>();
  const scan = () => {
    document.querySelectorAll<HTMLElement>(selector).forEach((element) => {
      if (attached.has(element)) return;
      attach(element);
      mine.add(element);
    });
    for (const element of [...mine]) {
      if (!element.isConnected || !element.matches(selector)) {
        detach(element);
        mine.delete(element);
      }
    }
  };
  const mutations = new MutationObserver(scan);
  mutations.observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['class'] });

  // A viewport resize changes the displacement of every panel; wait for it to settle.
  let debounce: ReturnType<typeof setTimeout> | undefined;
  const onResize = () => {
    clearTimeout(debounce);
    debounce = setTimeout(() => mine.forEach(schedule), 180);
  };
  window.addEventListener('resize', onResize, { passive: true });
  scan();

  return () => {
    mutations.disconnect();
    window.removeEventListener('resize', onResize);
    clearTimeout(debounce);
    mine.forEach(detach);
    mine.clear();
  };
}

function attach(element: HTMLElement): void {
  if (attached.has(element)) return;
  const observer = new ResizeObserver(() => schedule(element));
  observer.observe(element);
  attached.set(element, { observer, key: null });
  schedule(element);
}

function detach(element: HTMLElement): void {
  const state = attached.get(element);
  if (!state) return;
  state.observer.disconnect();
  release(state.key);
  attached.delete(element);
  pending.delete(element);
  element.style.removeProperty('backdrop-filter');
}

/** Coalesces bursts of resizes into one rebuild per frame. */
function schedule(element: HTMLElement): void {
  pending.add(element);
  if (frame) return;
  frame = requestAnimationFrame(() => {
    frame = 0;
    const batch = [...pending];
    pending.clear();
    batch.forEach(rebuild);
  });
}

function rebuild(element: HTMLElement): void {
  const state = attached.get(element);
  if (!state || !element.isConnected) return;
  const w = Math.round(element.offsetWidth);
  const h = Math.round(element.offsetHeight);
  if (w < 2 || h < 2) return;
  const radius = Math.min(resolveRadius(getComputedStyle(element).borderTopLeftRadius, w, h), Math.min(w, h) / 2);
  // Upstream displaces in fractions of a page snapshot; the live equivalent is the viewport.
  const pageW = window.innerWidth;
  const pageH = window.innerHeight;
  const key = [w, h, radius, pageW, pageH].join('|');
  if (key === state.key) return;
  release(state.key);
  const entry = acquire(key, w, h, radius, pageW, pageH, PRESET);
  state.key = key;
  element.style.backdropFilter = `url(#${entry.id})`;
}

function release(key: string | null): void {
  if (!key) return;
  const entry = filters.get(key);
  if (entry && --entry.refs <= 0) {
    filters.delete(key);
    entry.node.remove();
  }
}

function acquire(key: string, w: number, h: number, radius: number, pageW: number, pageH: number, cfg: GlassConfig): FilterEntry {
  let entry = filters.get(key);
  // Reuse only while the node is still in the document; a detached url(#id) paints nothing.
  if (entry && entry.node.isConnected) {
    entry.refs++;
    return entry;
  }
  if (entry) filters.delete(key);

  const { mapUrl, scale } = buildDisplacementMap(w, h, radius, pageW, pageH, cfg);
  const id = `liquid-glass-${nextId++}`;
  const filter = document.createElementNS(SVG_NS, 'filter');
  filter.setAttribute('id', id);
  // Edge pixels sample up to scale/2 away plus the blur spread; a tighter region clips the
  // refraction to transparent at the corners.
  const marginPx = scale / 2 + 3 * cfg.blurRadius * BLUR_STD_PER_RADIUS;
  const mx = (marginPx / w) * 100;
  const my = (marginPx / h) * 100;
  filter.setAttribute('x', `${-mx}%`);
  filter.setAttribute('y', `${-my}%`);
  filter.setAttribute('width', `${100 + 2 * mx}%`);
  filter.setAttribute('height', `${100 + 2 * my}%`);
  filter.setAttribute('color-interpolation-filters', 'sRGB');

  const image = document.createElementNS(SVG_NS, 'feImage');
  image.setAttribute('href', mapUrl);
  image.setAttribute('x', '0');
  image.setAttribute('y', '0');
  image.setAttribute('width', String(w));
  image.setAttribute('height', String(h));
  image.setAttribute('preserveAspectRatio', 'none');
  image.setAttribute('result', 'map');

  const displacement = document.createElementNS(SVG_NS, 'feDisplacementMap');
  displacement.setAttribute('in', 'SourceGraphic');
  displacement.setAttribute('in2', 'map');
  displacement.setAttribute('scale', String(scale));
  displacement.setAttribute('xChannelSelector', 'R');
  displacement.setAttribute('yChannelSelector', 'G');
  displacement.setAttribute('result', 'displaced');

  const blur = document.createElementNS(SVG_NS, 'feGaussianBlur');
  blur.setAttribute('in', 'displaced');
  blur.setAttribute('stdDeviation', String(cfg.blurRadius * BLUR_STD_PER_RADIUS));

  filter.append(image, displacement, blur);
  ensureDefs().querySelector('defs')!.appendChild(filter);
  entry = { id, node: filter, refs: 1 };
  filters.set(key, entry);
  return entry;
}

function ensureDefs(): SVGSVGElement {
  if (!defs || !defs.isConnected) {
    const svg = document.createElementNS(SVG_NS, 'svg');
    svg.setAttribute('width', '0');
    svg.setAttribute('height', '0');
    svg.setAttribute('aria-hidden', 'true');
    svg.style.position = 'fixed';
    svg.appendChild(document.createElementNS(SVG_NS, 'defs'));
    document.body.appendChild(svg);
    defs = svg;
  }
  return defs;
}

/** Bakes the refraction field: R and G carry the x and y offsets around neutral. */
function buildDisplacementMap(w: number, h: number, radius: number, pageW: number, pageH: number, cfg: GlassConfig): { mapUrl: string; scale: number } {
  const ss = Math.max(0.25, Math.min(SUPERSAMPLE, MAX_MAP_EDGE / Math.max(w, h)));
  const bw = Math.max(1, Math.round(w * ss));
  const bh = Math.max(1, Math.round(h * ss));
  const r = radius * ss;
  const minDim = Math.min(w, h);
  const dx = new Float32Array(bw * bh);
  const dy = new Float32Array(bw * bh);
  let maxAbs = 0;

  for (let py = 0; py < bh; py++) {
    for (let px = 0; px < bw; px++) {
      const cx = (px + 0.5) / bw;
      const cy = (py + 0.5) / bh;

      // Distance inside the rounded-rect edge, in CSS pixels.
      const tx = Math.abs(px + 0.5 - bw / 2) - (bw / 2 - r);
      const ty = Math.abs(py + 0.5 - bh / 2) - (bh / 2 - r);
      const outside = Math.hypot(Math.max(tx, 0), Math.max(ty, 0));
      const inside = Math.min(Math.max(tx, ty), 0);
      const distPx = Math.max(-(outside + inside - r), 0) / ss;

      const edgeFall = Math.exp(-distPx * cfg.edgeDistance);
      const rimFall = Math.exp(-distPx * cfg.rimDistance);
      const baseFall = 1 - Math.exp(-distPx * cfg.baseDistance);
      const total = (cfg.warp ? baseFall * cfg.baseIntensity : 0) + edgeFall * cfg.edgeIntensity + rimFall * cfg.rimIntensity;

      let nx = cx - 0.5;
      let ny = cy - 0.5;
      const len = Math.hypot(nx, ny);
      if (len > 0) {
        nx /= len;
        ny /= len;
      }
      const cornerNorm = Math.max(Math.min(cx, 1 - cx), Math.min(cy, 1 - cy)) * minDim;
      const corner = Math.exp(-cornerNorm * 0.3) * cfg.cornerBoost;
      const ripple = Math.sin((distPx / minDim) * 25) * cfg.rippleEffect * rimFall;

      const fx = (nx * (total + corner) - ny * ripple) * pageW;
      const fy = (ny * (total + corner) + nx * ripple) * pageH;
      const i = py * bw + px;
      dx[i] = fx;
      dy[i] = fy;
      maxAbs = Math.max(maxAbs, Math.abs(fx), Math.abs(fy));
    }
  }

  const scale = Math.max(maxAbs * 2, 1e-4);
  // feDisplacementMap reads byte b as scale*(b/255 - 0.5), and 128/255 is not 0.5, so a
  // plain 128 would shift the whole middle. Subtract that bias so the middle stays put.
  const bias = scale * (128 / 255 - 0.5);
  const canvas = document.createElement('canvas');
  canvas.width = bw;
  canvas.height = bh;
  const ctx = canvas.getContext('2d')!;
  const pixels = ctx.createImageData(bw, bh);
  const data = pixels.data;
  for (let i = 0; i < bw * bh; i++) {
    data[i * 4] = clampByte(255 * (0.5 + (dx[i] - bias) / scale));
    data[i * 4 + 1] = clampByte(255 * (0.5 + (dy[i] - bias) / scale));
    data[i * 4 + 2] = 128;
    data[i * 4 + 3] = 255;
  }
  ctx.putImageData(pixels, 0, 0);
  return { mapUrl: canvas.toDataURL('image/png'), scale };
}

function resolveRadius(computed: string, w: number, h: number): number {
  const value = parseFloat(computed) || 0;
  return computed.trim().endsWith('%') ? (value / 100) * Math.min(w, h) : value;
}

function clampByte(v: number): number {
  return Math.max(0, Math.min(255, Math.round(v)));
}
