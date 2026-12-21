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


def _rect_at(timeline, t) -> list[float]:
    return [getattr(rect_from_state(evaluate_timeline(timeline, t)), p) for p in RECT_PROPERTIES]


def _want(path, t, duration) -> list[float]:
    return [getattr(path.evaluate(t / duration), p) for p in RECT_PROPERTIES]


@pytest.mark.parametrize("easing", ["ease-in-out", "linear", "cubic-bezier(0.1, 0.9, 0.2, 1)"])
def test_the_timeline_gives_the_path_s_rectangle_at_every_asked_instant(easing):
    path = _path(easing=easing)
    asked = [k / FPS for k in range(int(DURATION * FPS) + 1)]
    timeline = path_timeline(path, DURATION, instants=asked)
    for t in asked:
        assert _rect_at(timeline, t) == pytest.approx(_want(path, t, DURATION), abs=1e-9)


@pytest.mark.parametrize("duration, fps", [(1.1, 10), (1.05, 10), (3.3, 30), (2.0, 29.97)])
def test_every_frame_is_exact_on_durations_and_rates_that_miss_a_round_grid(tmp_path, duration, fps):
    """Float error in ``duration * fps`` must not move keyframes off the frames."""
    from an.adapters._base import RenderContext

    path = _path()
    ctx = RenderContext(mall={}, work_dir=tmp_path, fps=fps, resolution=SIZE)
    n = max(1, round(duration * fps))
    job = FrameJob(Shot(id="s", duration=duration), ctx, tmp_path, tmp_path / "f", total_frames=n, supersample=1)
    with BurnsEngine(_still(), path).open(job) as session:
        for request in job.requests():
            for t in request.times:
                assert _rect_at(session.timeline, t) == pytest.approx(_want(path, t, duration), abs=1e-9)


def test_w_and_h_move_between_keyframes_not_only_x_and_y():
    """The kernel's default space would hold an undeclared property until the next key."""
    path = _path(easing="linear")
    timeline = path_timeline(path, 4.0, samples=3)  # keys at 0, 2, 4
    got = _rect_at(timeline, 1.0)
    assert got == pytest.approx(_want(path, 1.0, 4.0), abs=1e-9)
    assert got[2] < 1.0 and got[3] < 1.0  # the window has already shrunk halfway


def test_shutter_instants_between_frames_are_exact_too(tmp_path):
    from an.adapters._base import RenderContext

    path = _path()
    ctx = RenderContext(mall={}, work_dir=tmp_path, fps=FPS, resolution=SIZE)
    samples = tuple((k / FPS, k / FPS + 0.037) for k in range(int(DURATION * FPS)))
    job = FrameJob(
        Shot(id="s", duration=DURATION), ctx, tmp_path, tmp_path / "f",
        total_frames=len(samples), supersample=1, frame_samples=samples,
    )
    with BurnsEngine(_still(), path).open(job) as session:
        for times in samples:
            for t in times:
                assert _rect_at(session.timeline, t) == pytest.approx(_want(path, t, DURATION), abs=1e-9)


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


def test_an_empty_rectangle_is_refused_by_name(tmp_path):
    with BurnsEngine(_still(), _path()).open(_job(tmp_path)) as session:
        with pytest.raises(ValueError, match="empty crop rectangle"):
            session.render({(VIEW, "w"): 0.0})


def test_the_renderer_is_named_for_the_engine_and_a_bad_duration_is_refused():
    assert burns_renderer(_still(), _path()).name == "burns"
    with pytest.raises(ValueError, match="duration must be positive"):
        path_timeline(_path(), 0.0)
