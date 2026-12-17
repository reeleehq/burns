"""``ken_burns_path(style="wander")``: a seeded travelling path (burns#52).

The cross-language half (same seed, same route in TypeScript) is pinned by the
golden vectors; this file pins the properties of the route itself.
"""

import pytest

from burns import Rect, ken_burns_path
from burns.path import WANDER_POINTS, WANDER_STEPS

ASPECTS = [
    (16 / 9, 4 / 3),
    (16 / 9, 16 / 9),
    (9 / 16, 16 / 9),
    (1.0, 4 / 3),
    (None, None),
]


def _wander(index=1, **kw):
    return ken_burns_path(index, style="wander", **kw)


@pytest.mark.parametrize("out_ar,img_ar", ASPECTS)
@pytest.mark.parametrize("seed", [0, 1, 7, 123456789])
def test_window_never_leaves_the_image_and_keeps_the_aspect(out_ar, img_ar, seed):
    p = _wander(seed=seed, zoom_max=2.0, output_aspect=out_ar, image_aspect=img_ar)
    want = 1.0 if out_ar is None else out_ar / img_ar
    for i in range(0, 1001):
        r = p.evaluate(i / 1000)
        assert r.is_contained
        assert r.aspect == pytest.approx(want)
        assert 1.0 <= r.zoom <= 2.0 + 1e-9


def test_deterministic_and_seed_and_index_matter():
    assert _wander(seed=5) == _wander(seed=5)
    assert _wander(seed=5) != _wander(seed=6)
    assert _wander(1, seed=5) != _wander(2, seed=5)


def test_route_is_smooth_not_stop_and_go():
    p = _wander(seed=3, output_aspect=16 / 9, image_aspect=16 / 9, zoom_max=1.6)
    assert (
        p.easing == "linear"
        and len(p.keyframes) == (WANDER_POINTS - 1) * WANDER_STEPS + 1
    )
    # Per-keyframe step sizes: no jump dwarfing its neighbours (no sudden turns).
    rects = [r for _, r in p.keyframes]
    steps = [
        abs(b.x - a.x) + abs(b.y - a.y) + abs(b.w - a.w)
        for a, b in zip(rects, rects[1:])
    ]
    assert max(steps) < 0.2 and min(steps) > 0.0


def test_focals_are_visited():
    f = Rect(0.7, 0.1, 0.2, 0.2)
    p = _wander(seed=1, zoom_max=1.5, focals=[f], output_aspect=1.0, image_aspect=1.0)
    stops = [p.keyframes[k * WANDER_STEPS][1] for k in range(WANDER_POINTS)]
    cx, cy = stops[1].center  # points 1, 3 aim at a focal
    assert 0.6 < cx and cy < 0.4


@pytest.mark.parametrize(
    "kw", [dict(zoom_max=0.9), dict(points=1), dict(seed=-1), dict(seed=1.5), dict(seed=2**32), dict(points=3.5)]
)
def test_bad_arguments_raise(kw):
    with pytest.raises(ValueError):
        _wander(**kw)


def test_other_styles_keep_their_default_easing():
    assert ken_burns_path(1).easing == "ease-in-out"
    assert ken_burns_path(1, style="drift").easing == "ease-in-out"
