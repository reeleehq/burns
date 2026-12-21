"""burns as a state-driven engine for ``an`` shots (burns#24, first slice).

``an`` splits a renderer into a clock the core owns and an **engine** that draws
what it is handed (``an.engines``). A burns engine is *state-driven*: its state is
a crop rectangle over a still (``view:x``, ``view:y``, ``view:w``, ``view:h``, the
normalised window of :class:`burns.Rect`), the core evaluates the timeline at each
frame's instant, and the engine only crops and resamples. ``an`` imports nothing of
burns; this module imports ``an`` (the optional ``an`` extra), so the dependency
points one way.

>>> from burns import BurnsPath, Rect
>>> path = BurnsPath.from_start_end(Rect(0, 0, 1, 1), Rect.from_center_zoom(0.5, 0.5, 2))
>>> timeline = path_timeline(path, 1.0, samples=5)
>>> from an.timing.timeline import evaluate_timeline
>>> state = evaluate_timeline(timeline, 1.0)
>>> [round(state[(VIEW, p)], 3) for p in RECT_PROPERTIES]
[0.25, 0.25, 0.5, 0.5]

**Lowering a path.** A :class:`~burns.BurnsPath` puts one easing over the whole
clock; ``an``'s kernel puts easings on segments. They agree on every sampled
instant, so the path is lowered to linear keyframes sampled from ``path.evaluate``
(one per output frame by default, so every frame is exact; ``samples=`` overrides).
Lowering to the path's own easing as a segment easing, exact between samples, waits
for a view space that declares CSS easings (burns#24).

What this slice does not do: bind a shot's entities to a still and a path (a shot
names its image and move; today the engine is constructed with them), and register
the camera moves in ``an``'s vocabulary. Both are the issue's later steps.
"""

from __future__ import annotations

import io
import math
from collections.abc import Mapping
from contextlib import contextmanager
from typing import Any

import numpy as np
from PIL import Image as PIL_Image

from burns._frame import sample_frame
from burns.content import as_pil
from burns.path import BurnsPath
from burns.rect import Rect

__all__ = [
    "BurnsEngine",
    "RECT_PROPERTIES",
    "VIEW",
    "burns_renderer",
    "path_timeline",
    "rect_from_state",
]

#: The timeline target the crop rectangle lives on, and its four properties.
VIEW: str = "view"
RECT_PROPERTIES: tuple[str, ...] = ("x", "y", "w", "h")
#: Samples of a path when no frame rate is known.
DFLT_SAMPLES: int = 241


def path_timeline(
    path: BurnsPath, duration: float, *, samples: int | None = None, fps: float | None = None
):
    """The ``an.timing`` timeline of ``path`` over ``duration`` seconds.

    Four channels (:data:`RECT_PROPERTIES` on :data:`VIEW`), linear keyframes at
    ``samples`` evenly spaced instants (default: one per output frame at ``fps``,
    ``ceil(duration * fps) + 1``, else 241). The path's easing is already in the
    sampled values.
    """
    from an.timing.channel import Channel, Keyframe
    from an.timing.clip import Clip
    from an.timing.timeline import PlacedClip, Timeline, Track

    if duration <= 0:
        raise ValueError(f"path_timeline: duration must be positive, got {duration}")
    if samples is None:
        samples = math.ceil(duration * fps) + 1 if fps else DFLT_SAMPLES
    samples = max(2, int(samples))
    instants = [duration * i / (samples - 1) for i in range(samples)]
    rects = [path.evaluate(t / duration) for t in instants]
    channels = [
        Channel(
            VIEW,
            prop,
            [Keyframe(t, getattr(r, prop)) for t, r in zip(instants, rects)],
        )
        for prop in RECT_PROPERTIES
    ]
    return Timeline(duration, [Track(VIEW, [PlacedClip(Clip("burns", duration, channels), 0.0)])])


def rect_from_state(state: Mapping[Any, Any]) -> Rect:
    """The crop rectangle of an evaluated state; a property the state lacks is the whole image's."""
    whole = {"x": 0.0, "y": 0.0, "w": 1.0, "h": 1.0}
    return Rect(**{p: float(state.get((VIEW, p), whole[p])) for p in RECT_PROPERTIES})


class _Session:
    """The loaded view: a still, its timeline, and ``render(state)``."""

    def __init__(self, still: np.ndarray, timeline: Any, size: tuple[int, int]):
        self.still = still
        self.timeline = timeline
        self.size = size

    def render(self, state: Mapping[Any, Any]) -> bytes:
        """PNG bytes of the crop ``state`` names, at the session's size."""
        height, width = self.still.shape[:2]
        hold = BurnsPath.from_start_end(rect_from_state(state), rect_from_state(state))
        frame = sample_frame(hold, 0.0, self.still, width, height, *self.size)
        out = io.BytesIO()
        PIL_Image.fromarray(frame).save(out, format="PNG")
        return out.getvalue()


class BurnsEngine:
    """A stateless factory of crop sessions over one still, moved along one path.

    >>> BurnsEngine.name
    'burns'
    """

    name = "burns"

    def __init__(self, image: Any, path: BurnsPath, *, samples: int | None = None):
        self.path = path
        self.samples = samples
        self._still = np.asarray(as_pil(image).convert("RGB"))

    @contextmanager
    def open(self, job: Any):
        """Load ``job.shot``: the timeline is the path over the shot's duration."""
        fps = float(job.ctx.fps)
        duration = float(job.shot.duration or job.total_frames / fps)
        timeline = path_timeline(self.path, duration, samples=self.samples, fps=fps)
        width, height = job.size
        yield _Session(
            self._still, timeline, (width * job.supersample, height * job.supersample)
        )


def burns_renderer(image: Any, path: BurnsPath, *, samples: int | None = None, **options: Any):
    """An ``an`` ``Renderer`` that films ``image`` along ``path``: the core's clock, capture and mp4 sink.

    ``options`` go to :func:`an.engines.frame_stage_renderer` (``name``, ``renderers``, ``error``).
    """
    from an.engines import frame_stage_renderer

    return frame_stage_renderer(BurnsEngine(image, path, samples=samples), **options)
