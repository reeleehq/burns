"""Demo for ``ken_burns_path(style="wander")`` (burns#52): three images, 60 s each.

    python misc/demo_wander.py [--out wander_demo.mp4] [--seed 11]

Checks, at every frame of a 30 fps film, that the window never leaves its image
and keeps the output aspect, then renders the film (sized from the first image, 15 fps). The images are procedural, so nothing is read from
elsewhere.
"""

import argparse
from pathlib import Path

import numpy as np
from PIL import Image

from burns import ken_burns_film, ken_burns_path

IMAGE_SIZES = (
    (640, 480),
    (640, 360),
    (400, 600),
)  # 4:3, 16:9, portrait (small: a demo)
DURATION_S = 60.0
CHECK_FPS = 30


def make_image(size: tuple[int, int], k: int) -> Image.Image:
    """A smooth coloured field with a grid, so motion reads in a render."""
    w, h = size
    y, x = np.mgrid[0:h, 0:w]
    rgb = np.stack(
        [
            127 + 127 * np.sin(x / w * 6 + k),
            127 + 127 * np.sin(y / h * 5 + 2 * k),
            127 + 127 * np.cos((x + y) / (w + h) * 8 + k),
        ],
        axis=-1,
    )
    rgb[(x % 100 < 3) | (y % 100 < 3)] = 255
    return Image.fromarray(rgb.astype("uint8"))


def main(argv=None) -> Path:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default="wander_demo.mp4")
    ap.add_argument("--seed", type=int, default=11)
    args = ap.parse_args(argv)
    out_ar = 16 / 9
    panels = []
    for i, size in enumerate(IMAGE_SIZES, start=1):
        path = ken_burns_path(
            i,
            style="wander",
            seed=args.seed,
            zoom_max=1.8,
            output_aspect=out_ar,
            image_aspect=size,
        )
        want = out_ar / (size[0] / size[1])
        for f in range(int(DURATION_S * CHECK_FPS) + 1):
            r = path.evaluate(f / (DURATION_S * CHECK_FPS))
            assert r.is_contained and abs(r.aspect - want) < 1e-9, (i, f, r)
        print(f"image {i} {size}: window stayed inside for {DURATION_S:.0f} s")
        panels.append((make_image(size, i), path, DURATION_S))
    out = ken_burns_film(
        panels,
        saveas=args.out,
        fps=15,
    )
    print("wrote", out)
    return Path(out)


if __name__ == "__main__":
    main()
