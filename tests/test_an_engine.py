"""burns as a state-driven engine for ``an`` shots (burns#24): lowering, rendering, the renderer."""

from __future__ import annotations

import numpy as np
import pytest

pytest.importorskip("an")

from an.engines import StateDrivenAdapter, describe  # noqa: E402
from an.engines.protocol import DRIVE_STATE, FrameJob  # noqa: E402
from an.ir.schema import Shot  # noqa: E402
from an.timing.timeline import evaluate_timeline  # noqa: E402

from burns import BurnsPath, Rect  # noqa: E402
from burns._frame import sample_frame  # noqa: E402
from burns.an_engine import (  # noqa: E402
    RECT_PROPERTIES,
    VIEW,
    BurnsEngine,
    burns_renderer,
    path_timeline,
    rect_from_state,
)

FPS, DURATION, SIZE = 10, 1.0, (32, 24)


def _still() -> np.ndarray:
    yy, xx = np.mgrid[0:96, 0:128]
    return np.stack([xx * 2 % 256, yy * 2 % 256, (xx + yy) % 256], axis=-1).astype(np.uint8)


def _path(**kw) -> BurnsPath:
    return BurnsPath.from_start_end(Rect(0, 0, 1, 1), Rect.from_center_zoom(0.3, 0.6, 2.0), **kw)


def _job(tmp_path, *, supersample=1):
    from an.adapters._base import RenderContext

    ctx = RenderContext(mall={}, work_dir=tmp_path, fps=FPS, resolution=SIZE)
    return FrameJob(
        Shot(id="s", duration=DURATION), ctx, tmp_path, tmp_path / "frames",
        total_frames=int(DURATION * FPS), supersample=supersample,
    )


@pytest.mark.parametrize("easing", ["ease-in-out", "linear", "cubic-bezier(0.1, 0.9, 0.2, 1)"])
def test_the_timeline_gives_the_path_s_rectangle_at_every_frame_instant(easing):
    path = _path(easing=easing)
    timeline = path_timeline(path, DURATION, fps=FPS)
    for k in range(int(DURATION * FPS) + 1):
        t = k / FPS
        got = rect_from_state(evaluate_timeline(timeline, t))
        want = path.evaluate(t / DURATION)
        assert [getattr(got, p) for p in RECT_PROPERTIES] == pytest.approx(
            [getattr(want, p) for p in RECT_PROPERTIES], abs=1e-9
        )


def test_a_session_is_state_driven_and_renders_what_sample_frame_renders(tmp_path):
    path, still = _path(), _still()
    engine = BurnsEngine(still, path)
    with engine.open(_job(tmp_path)) as session:
        assert describe(session).drive == DRIVE_STATE
        adapter = StateDrivenAdapter(session)
        assert set(adapter.state(0.5)) == {(VIEW, p) for p in RECT_PROPERTIES}
        for t in (0.0, 0.3, 1.0):
            from io import BytesIO

            from PIL import Image

            got = np.asarray(Image.open(BytesIO(adapter.frame(t))).convert("RGB"))
            want = sample_frame(path, t / DURATION, still, 128, 96, *SIZE)
            assert got.shape == want.shape
            assert np.abs(got.astype(int) - want.astype(int)).max() <= 1


def test_supersample_draws_at_k_times_the_declared_size(tmp_path):
    from io import BytesIO

    from PIL import Image

    with BurnsEngine(_still(), _path()).open(_job(tmp_path, supersample=2)) as session:
        assert Image.open(BytesIO(session.render({}))).size == (SIZE[0] * 2, SIZE[1] * 2)


def test_a_state_without_a_rectangle_is_the_whole_image():
    assert rect_from_state({}) == Rect(0, 0, 1, 1)


def test_the_renderer_is_named_for_the_engine_and_a_bad_duration_is_refused():
    assert burns_renderer(_still(), _path()).name == "burns"
    with pytest.raises(ValueError, match="duration must be positive"):
        path_timeline(_path(), 0.0)
