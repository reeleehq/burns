/** The keyframes must show, at every moment, the window the renderers cut (within a pixel). */
import { describe, expect, it } from 'vitest';

import { burnsKeyframes, coverSize, DFLT_KEYFRAME_STEPS } from '../src/css-keyframes.js';
import { coverCropWindow } from '../src/css-preview.js';
import { BurnsPath, kenBurnsPath } from '../src/path.js';
import { Rect } from '../src/rect.js';

const VIEWPORT = 1000; // px, the longer check below is in these
const NUM = '(-?[\\d.]+)';
const SHAPE = new RegExp(`^scale\\(${NUM}, ${NUM}\\) translate\\(${NUM}%, ${NUM}%\\)$`);

function parse(transform: string): number[] {
  const m = SHAPE.exec(transform);
  if (!m) throw new Error(`not a scale + translate: ${transform}`);
  return m.slice(1).map(Number);
}
const fraction = (percent: string) => parseFloat(percent) / 100;

/** Where the viewport's edges fall in the picture (0..1) under a transform of an element of `size`. */
function windowOf([sx, sy, tx, ty]: number[], size: { width: string; height: string }) {
  const w = 1 / (sx! * fraction(size.width));
  const h = 1 / (sy! * fraction(size.height));
  return { x: -tx! / 100, y: -ty! / 100, w, h };
}

const CASES = [
  ['wide picture, upright output', 3 / 2, 9 / 16],
  ['upright picture, wide output', 2 / 3, 16 / 9],
  ['same shape', 16 / 9, 16 / 9],
] as const;
const PATHS = [
  ['push', kenBurnsPath(3)],
  ['drift', kenBurnsPath(4, { style: 'drift' })],
  ['wander', kenBurnsPath(5, { style: 'wander' })],
] as const;

describe('burnsKeyframes', () => {
  for (const [shape, imageAspect, outputAspect] of CASES) {
    for (const [style, path] of PATHS) {
      it(`${style}, ${shape}: follows the renderer's window, between keyframes too`, () => {
        const size = coverSize(imageAspect, outputAspect);
        const frames = burnsKeyframes(path, { imageAspect, outputAspect });
        expect(frames).toHaveLength(DFLT_KEYFRAME_STEPS + 1);
        const numbers = frames.map((f) => parse(f.transform));
        let worst = 0;
        for (let i = 0; i < DFLT_KEYFRAME_STEPS; i++) {
          for (const part of [0, 0.5]) {
            // the browser interpolates each number of the list on its own
            const now = numbers[i]!.map((v, k) => v + (numbers[i + 1]![k]! - v) * part);
            const got = windowOf(now, size);
            const { x, y, w, h } = path.evaluate((i + part) / DFLT_KEYFRAME_STEPS);
            const want = coverCropWindow({ x, y, w, h }, imageAspect, outputAspect);
            const px = (d: number, side: number) => (Math.abs(d) / side) * VIEWPORT;
            worst = Math.max(worst, px(got.x - want.x, want.w), px(got.y - want.y, want.h), px(got.w - want.w, want.w), px(got.h - want.h, want.h));
          }
        }
        expect(worst).toBeLessThan(1);
      });
    }
  }

  it('keeps the shape of the picture: both scales are the same with the aspects given', () => {
    for (const f of burnsKeyframes(kenBurnsPath(1), { imageAspect: 1.5, outputAspect: 0.5625 })) {
      const [sx, sy] = parse(f.transform);
      expect(sx).toBeCloseTo(sy!, 4);
    }
  });

  it('without aspects, takes the rects relative to an element that fills its box', () => {
    const path = BurnsPath.fromStartEnd(new Rect(0, 0, 1, 1), new Rect(0.25, 0.25, 0.5, 0.5), { easing: 'linear' });
    const frames = burnsKeyframes(path, { steps: 2 });
    expect(frames.map((f) => f.offset)).toEqual([0, 0.5, 1]);
    expect(parse(frames[0]!.transform).map((v) => v + 0)).toEqual([1, 1, 0, 0]);
    expect(parse(frames[2]!.transform)).toEqual([2, 2, -25, -25]);
  });

  it('refuses one aspect alone, a bad aspect and a bad number of steps', () => {
    const path = kenBurnsPath(1);
    expect(() => burnsKeyframes(path, { imageAspect: 1 })).toThrow(/together/);
    expect(() => burnsKeyframes(path, { imageAspect: 0, outputAspect: 1 })).toThrow(/imageAspect/);
    expect(() => burnsKeyframes(path, { steps: 0 })).toThrow(/steps/);
    expect(() => coverSize(1, Number.NaN)).toThrow(/outputAspect/);
  });
});
