/** The keyframes must show, at every moment, the window the renderers cut (within a pixel). */
import { describe, expect, it } from 'vitest';

import { burnsKeyframes, coverSize } from '../src/css-keyframes.js';
import { coverCropWindow } from '../src/css-preview.js';
import { BurnsPath, kenBurnsPath } from '../src/path.js';
import { Rect } from '../src/rect.js';

const VIEWPORT = 1000; // px: the drift below is in these
const NUM = '(-?[\\d.]+)';
const SHAPE = new RegExp(`^scale\\(${NUM}, ${NUM}\\) translate\\(${NUM}%, ${NUM}%\\)$`);

function parse(transform: string): number[] {
  const m = SHAPE.exec(transform);
  if (!m) throw new Error(`not a scale + translate: ${transform}`);
  return m.slice(1).map(Number);
}
const fraction = (percent: string) => parseFloat(percent) / 100;

type Aspects = { imageAspect: number; outputAspect: number };

/** The furthest any viewport corner is from where the renderer's window puts it, px. */
function drift(path: BurnsPath, { imageAspect, outputAspect }: Aspects, samples = 997): number {
  const size = coverSize(imageAspect, outputAspect);
  const frames = burnsKeyframes(path, { imageAspect, outputAspect });
  const numbers = frames.map((f) => parse(f.transform));
  let worst = 0;
  let i = 0;
  for (let k = 0; k <= samples; k++) {
    const t = k / samples;
    while (i < frames.length - 2 && frames[i + 1]!.offset <= t) i++;
    const part = (t - frames[i]!.offset) / (frames[i + 1]!.offset - frames[i]!.offset);
    // the browser interpolates each number of the list on its own
    const [sx, sy, tx, ty] = numbers[i]!.map((v, j) => v + (numbers[i + 1]![j]! - v) * part);
    const { x, y, w, h } = path.evaluate(t);
    const want = coverCropWindow({ x, y, w, h }, imageAspect, outputAspect);
    const corner = (c: number, s: number, shift: number, side: number) => s * side * (c + shift / 100);
    worst = Math.max(
      worst,
      Math.abs(corner(want.x, sx!, tx!, fraction(size.width))),
      Math.abs(corner(want.x + want.w, sx!, tx!, fraction(size.width)) - 1),
      Math.abs(corner(want.y, sy!, ty!, fraction(size.height))),
      Math.abs(corner(want.y + want.h, sy!, ty!, fraction(size.height)) - 1),
    );
  }
  return worst * VIEWPORT;
}

const CASES: [string, Aspects][] = [
  ['wide picture, upright output', { imageAspect: 3 / 2, outputAspect: 9 / 16 }],
  ['upright picture, wide output', { imageAspect: 2 / 3, outputAspect: 16 / 9 }],
  ['same shape', { imageAspect: 16 / 9, outputAspect: 16 / 9 }],
];
const square = (x: number, y: number, s: number) => new Rect(x, y, s, s);
const PATHS: [string, BurnsPath][] = [
  ['push', kenBurnsPath(3)],
  ['drift', kenBurnsPath(4, { style: 'drift' })],
  ['wander', kenBurnsPath(5, { style: 'wander' })],
  ['wander over 12 points', kenBurnsPath(5, { style: 'wander', points: 12 })],
  ['a sharp easing', BurnsPath.fromStartEnd(square(0, 0, 1), square(0.1, 0.1, 0.75), { easing: [1, 0, 0, 1] })],
  ['a sudden turn between even steps', new BurnsPath([[0, square(0, 0, 1)], [0.45, square(0.5, 0, 0.5)], [1, square(0, 0.4, 0.6)]], { easing: 'linear' })],
  ['a tenfold zoom', BurnsPath.fromStartEnd(square(0, 0, 1), square(0.4, 0.4, 0.1), { easing: 'linear' })],
];

describe('burnsKeyframes', () => {
  for (const [shape, aspects] of CASES) {
    for (const [name, path] of PATHS) {
      it(`${name}, ${shape}: follows the renderer's window, between keyframes too`, () => {
        expect(drift(path, aspects)).toBeLessThan(1);
      });
    }
  }

  it('is a valid list of keyframes from 0 to 1, moved from the top left corner', () => {
    for (const [, path] of PATHS) {
      const frames = burnsKeyframes(path, CASES[0]![1]);
      expect(frames[0]!.offset).toBe(0);
      expect(frames.at(-1)!.offset).toBe(1);
      frames.slice(1).forEach((f, i) => expect(f.offset).toBeGreaterThan(frames[i]!.offset));
      expect(frames.every((f) => f.transformOrigin === '0 0')).toBe(true);
    }
  });

  it('adds keyframes only where the path bends', () => {
    const count = (path: BurnsPath) => burnsKeyframes(path, CASES[0]![1]).length;
    for (const style of ['push', 'drift', 'wander'] as const) expect(count(kenBurnsPath(3, { style }))).toBeLessThan(50);
    expect(count(kenBurnsPath(5, { style: 'wander', points: 12 }))).toBeLessThan(300);
  });

  it('keeps the shape of the picture', () => {
    for (const f of burnsKeyframes(kenBurnsPath(1), { imageAspect: 1.5, outputAspect: 0.5625 })) {
      const [sx, sy] = parse(f.transform);
      expect(sx).toBeCloseTo(sy!, 4);
    }
  });

  it("takes the path's own output shape when none is given", () => {
    const path = kenBurnsPath(3, { outputAspect: 9 / 16, imageAspect: 1.5 });
    expect(burnsKeyframes(path, { imageAspect: 1.5 })).toEqual(burnsKeyframes(path, { imageAspect: 1.5, outputAspect: 9 / 16 }));
  });

  it('without a picture shape, takes the rects relative to an element that fills its box', () => {
    const frames = burnsKeyframes(BurnsPath.fromStartEnd(square(0, 0, 1), square(0.25, 0.25, 0.5), { easing: 'linear' }));
    expect(parse(frames[0]!.transform).map((v) => v + 0)).toEqual([1, 1, 0, 0]);
    expect(parse(frames.at(-1)!.transform)).toEqual([2, 2, -25, -25]);
  });

  it('keeps a window that leaves the picture inside it, as the renderers do', () => {
    const outside = { evaluate: () => square(-0.1, 0, 0.9) };
    const [, , tx] = parse(burnsKeyframes(outside, { imageAspect: 1, outputAspect: 1 })[0]!.transform);
    expect(tx! + 0).toBeCloseTo(-0, 5);
  });

  it('refuses what it could only draw wrong', () => {
    const path = kenBurnsPath(1);
    expect(() => burnsKeyframes(path, { outputAspect: 1 })).toThrow(/imageAspect/);
    expect(() => burnsKeyframes(path, { imageAspect: 0, outputAspect: 1 })).toThrow(/imageAspect/);
    expect(() => burnsKeyframes(kenBurnsPath(3, { outputAspect: 9 / 16, imageAspect: 1.5 }))).toThrow(/stretch/);
  });
});

describe('coverSize', () => {
  it('just covers the viewport, at the shape of the picture', () => {
    for (const [, { imageAspect, outputAspect }] of CASES) {
      const { width, height } = coverSize(imageAspect, outputAspect);
      const [w, h] = [fraction(width), fraction(height)];
      expect(Math.min(w, h)).toBe(1);
      expect((w * outputAspect) / h).toBeCloseTo(imageAspect, 5);
    }
    expect(() => coverSize(1, Number.NaN)).toThrow(/outputAspect/);
  });
});
