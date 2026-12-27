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

/** Keyframes per path: the browser moves in a straight line between two of them. */
export const DFLT_KEYFRAME_STEPS = 48;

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

/**
 * `steps + 1` evenly spaced keyframes along `path`, its easing included, so animate them with
 * the default linear timing.
 *
 * With `imageAspect` and `outputAspect`, for an element sized by {@link coverSize}: each window is
 * cover-cropped to the output, as the renderers do. With neither, for an element that already
 * fills its box (`object-fit: cover`): the path's rects are taken relative to that box.
 */
export function burnsKeyframes(
  path: Pick<BurnsPath, 'evaluate'>,
  {
    steps = DFLT_KEYFRAME_STEPS,
    imageAspect,
    outputAspect,
  }: { steps?: number; imageAspect?: number; outputAspect?: number } = {},
): TransformKeyframe[] {
  if (!(Number.isInteger(steps) && steps >= 1)) {
    throw new Error(`steps must be a positive integer, got ${steps}`);
  }
  if ((imageAspect === undefined) !== (outputAspect === undefined)) {
    throw new Error('burnsKeyframes: give imageAspect and outputAspect together, or neither');
  }
  const aspects =
    imageAspect !== undefined && outputAspect !== undefined
      ? { image: imageAspect, output: outputAspect }
      : null;
  const [baseW, baseH] = aspects ? coverFractions(aspects.image, aspects.output) : [1, 1];
  return Array.from({ length: steps + 1 }, (_, i) => {
    const offset = i / steps;
    const { x, y, w, h } = path.evaluate(offset);
    const win = aspects
      ? coverCropWindow({ x, y, w, h }, aspects.image, aspects.output)
      : { x, y, w, h };
    const scale = `scale(${num(1 / (win.w * baseW))}, ${num(1 / (win.h * baseH))})`;
    const shift = `translate(${num(-win.x * 100)}%, ${num(-win.y * 100)}%)`;
    return { offset, transformOrigin: '0 0', transform: `${scale} ${shift}` };
  });
}
