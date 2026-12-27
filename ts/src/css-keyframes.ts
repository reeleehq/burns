/**
 * A {@link BurnsPath} as Web Animations keyframes that change `transform` only.
 *
 * {@link cssPreviewAt} is for scrubbing: it sets `width` and `height` as well, so a page that
 * plays a path with it is laid out again at every frame. These keyframes are worked out once and
 * handed to the browser, whose compositor plays them: nothing runs per frame, and pause, resume
 * and there-and-back come from the `Animation` object.
 *
 * ```ts
 * const { width, height } = coverSize(imageAspect, outputAspect);
 * Object.assign(img.style, { position: 'absolute', top: 0, left: 0, maxWidth: 'none', width, height });
 * img.animate(burnsKeyframes(path, { imageAspect, outputAspect }), { duration: 16_000, direction: 'alternate', iterations: Infinity });
 * ```
 *
 * The element sits in a clipping parent (`overflow: hidden`) of the output's shape. No DOM is
 * touched here, so the geometry is testable in Node.
 */

import { coverCropWindow } from './css-preview.js';
import type { BurnsPath } from './path.js';

/** The evenly spaced start; more keyframes are added only where the path bends between two. */
const START_STEPS = 24;
/** The most the browser's straight line between two keyframes may leave the path, in viewports. */
const TOLERANCE = 0.0005;
/** How often one step may be halved: a sudden turn is then met within 1/6000 of the path. */
const MAX_HALVINGS = 8;

/** A window this close to `w === h` stretches nothing that can be seen. */
const SQUARE_TOLERANCE = 1e-3;

const DECIMALS = 6;
const num = (v: number): number => Number(v.toFixed(DECIMALS));

/** One keyframe, assignable to the DOM's `Keyframe`. */
export type TransformKeyframe = {
  offset: number;
  transformOrigin: string;
  transform: string;
};

function checkAspect(name: string, value: number): void {
  if (!(value > 0 && Number.isFinite(value))) {
    throw new Error(`${name} must be a positive finite number, got ${value}`);
  }
}

/** The smallest size, as fractions of the viewport, at which the whole picture covers it. */
function coverFractions(imageAspect: number, outputAspect: number): [number, number] {
  checkAspect('imageAspect', imageAspect);
  checkAspect('outputAspect', outputAspect);
  const ratio = imageAspect / outputAspect;
  return [Math.max(1, ratio), Math.max(1, 1 / ratio)];
}

/**
 * The fixed CSS size of a picture played by {@link burnsKeyframes} with the same two aspects: the
 * whole picture at its own shape, just covering the viewport (one side overflows it).
 */
export function coverSize(
  imageAspect: number,
  outputAspect: number,
): { width: string; height: string } {
  const [w, h] = coverFractions(imageAspect, outputAspect);
  return { width: `${num(w * 100)}%`, height: `${num(h * 100)}%` };
}

type Numbers = [scaleX: number, scaleY: number, shiftX: number, shiftY: number];

const clamp01 = (v: number): number => Math.min(1, Math.max(0, v));

/** How far apart two transforms put the viewport's corners, in viewports. */
function apart(a: Numbers, b: Numbers): number {
  // a corner at fraction c of the picture's side lands at scale * (c + shift) of that side
  const side = (s1: number, t1: number, s2: number, t2: number) => {
    const from = -t1; // the picture's fraction at the viewport's near edge, and at its far edge
    const to = from + 1 / s1;
    return Math.max(Math.abs(s2 * (from + t2)), Math.abs(s2 * (to + t2) - 1));
  };
  return Math.max(side(a[0], a[2], b[0], b[2]), side(a[1], a[3], b[1], b[3]));
}

/**
 * Keyframes along `path`, its easing included, so animate them with the default linear timing.
 * They lie closer together where the path bends, and between them the picture stays within a
 * pixel in 1000 of the path. A sudden jump (a `steps()`-like easing) becomes a very short move.
 *
 * `imageAspect` is for an element sized by {@link coverSize}: each window is cover-cropped to
 * `outputAspect` (default: the path's own, else the image's), as the renderers do. Without it the
 * element must already fill its box (`object-fit: cover`) and the rects are taken relative to that
 * box; a window that is not as wide as it is high (`w !== h`) would stretch it, so that is an error.
 *
 * An animation that ends needs `fill: 'both'`, or the picture jumps back when it does.
 */
export function burnsKeyframes(
  path: Pick<BurnsPath, 'evaluate'> & Partial<Pick<BurnsPath, 'outputAspect'>>,
  { imageAspect, outputAspect }: { imageAspect?: number; outputAspect?: number } = {},
): TransformKeyframe[] {
  if (imageAspect === undefined && outputAspect !== undefined) {
    throw new Error('burnsKeyframes: outputAspect needs imageAspect');
  }
  const aspects =
    imageAspect === undefined
      ? null
      : { image: imageAspect, output: outputAspect ?? path.outputAspect ?? imageAspect };
  const [baseW, baseH] = aspects ? coverFractions(aspects.image, aspects.output) : [1, 1];

  const at = (t: number): Numbers => {
    const rect = path.evaluate(t);
    const x = clamp01(rect.x);
    const y = clamp01(rect.y);
    const inside = { x, y, w: clamp01(rect.x + rect.w) - x, h: clamp01(rect.y + rect.h) - y };
    if (!(inside.w > 0 && inside.h > 0)) {
      throw new Error(`burnsKeyframes: the window at ${t} shows nothing of the picture`);
    }
    if (!aspects && Math.abs(inside.w - inside.h) > SQUARE_TOLERANCE) {
      throw new Error(
        'burnsKeyframes: this path would stretch the picture; give imageAspect and size the element with coverSize',
      );
    }
    const win = aspects ? coverCropWindow(inside, aspects.image, aspects.output) : inside;
    return [1 / (win.w * baseW), 1 / (win.h * baseH), -win.x, -win.y];
  };
  // `apart` works in fractions of the element's side; these turn its scales into that
  const own = ([sx, sy, tx, ty]: Numbers): Numbers => [sx * baseW, sy * baseH, tx, ty];

  const frames: [number, Numbers][] = [];
  const between = (t0: number, a: Numbers, t1: number, b: Numbers, halvings: number): void => {
    const strays = [0.25, 0.5, 0.75].some((part) => {
      const line = a.map((v, k) => v + (b[k]! - v) * part) as Numbers;
      return apart(own(at(t0 + (t1 - t0) * part)), own(line)) > TOLERANCE;
    });
    if (strays && halvings > 0) {
      const middle = (t0 + t1) / 2;
      const m = at(middle);
      between(t0, a, middle, m, halvings - 1);
      between(middle, m, t1, b, halvings - 1);
    } else {
      frames.push([t1, b]);
    }
  };
  let last = at(0);
  frames.push([0, last]);
  for (let i = 0; i < START_STEPS; i++) {
    const next = at((i + 1) / START_STEPS);
    between(i / START_STEPS, last, (i + 1) / START_STEPS, next, MAX_HALVINGS);
    last = next;
  }
  return frames.map(([offset, [sx, sy, tx, ty]]) => ({
    offset,
    transformOrigin: '0 0',
    transform: `scale(${num(sx)}, ${num(sy)}) translate(${num(tx * 100)}%, ${num(ty * 100)}%)`,
  }));
}
