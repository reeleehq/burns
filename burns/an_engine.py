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
instant, so the path is lowered to linear keyframes sampled from ``path.evaluate``,
in a property space that declares all four properties as plain numbers (:func:`view_space`;
the kernel's default space would hold ``w`` and ``h`` until the next key). The engine puts a
keyframe on every instant the core will ask (each frame and each shutter sample), so every
frame is exact whatever the frame rate; ``samples=`` overrides with an even grid, exact at
its keys and linear between. Lowering to the path's own easing as a segment easing, exact
between samples, waits for a view space that declares CSS easings (burns#24).

What this slice does not do: bind a shot's entities to a still and a path (a shot
names its image and move; today the engine is constructed with them), and register
the camera moves in ``an``'s vocabulary. Both are the issue's later steps.
"""

from __future__ import annotations

import io
from collections.abc import Iterable, Mapping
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
    "VIEW_SPACE",
    "burns_renderer",
    "path_timeline",
    "rect_from_state",
    "view_space",
]

#: The timeline target the crop rectangle lives on, and its four properties.
VIEW: str = "view"
RECT_PROPERTIES: tuple[str, ...] = ("x", "y", "w", "h")
#: The name of the crop rectangle's property space.
VIEW_SPACE: str = "burns.view"
#: Instants closer than this (as seconds, in decimals) are one keyframe.
_TIME_DIGITS: int = 9
#: Samples of a path when no frame rate is known.
DFLT_SAMPLES: int = 241


def view_space():
    """The property space of the crop rectangle: four plain numbers (fractions of the image).

    Registered under :data:`VIEW_SPACE` (owner ``burns``) and carried by the timeline and the
    session, so the core interpolates ``w`` and ``h`` as it does ``x`` and ``y``; without it
    the kernel's default space holds an undeclared property until the next key.
    """
    from an.timing.spaces import FieldDecl, PropertySpace, register_space
    from an.timing.kinds import NumberKind

    return register_space(
        PropertySpace(
            VIEW_SPACE,
            tuple(FieldDecl(p, NumberKind(), unit="fraction") for p in RECT_PROPERTIES),
            description="a crop rectangle over a still: x, y, w, h as fractions of the image",
        ),
        replace=True,
        owner="burns",
    )


def path_timeline(
    path: BurnsPath,
    duration: float,
    *,
    instants: Iterable[float] | None = None,
    samples: int | None = None,
):
    """The ``an.timing`` timeline of ``path`` over ``duration`` seconds.

    Four channels (:data:`RECT_PROPERTIES` on :data:`VIEW`) of linear keyframes, in the
    :func:`view_space`, sampled from ``path.evaluate`` (the path's easing is in the values). Where:

    - ``instants``: exactly these times (plus 0 and ``duration``): pass every instant that will be
      asked (:meth:`~an.engines.FrameJob.requests`, shutter samples included) and each is exact;
    - ``samples``: that many evenly spaced instants, exact at them and linear between;
    - neither: :data:`DFLT_SAMPLES` evenly spaced.
    """
    from an.timing.channel import Channel, Keyframe
    from an.timing.clip import Clip
    from an.timing.timeline import PlacedClip, Timeline, Track

    if duration <= 0:
        raise ValueError(f"path_timeline: duration must be positive, got {duration}")
    if instants is not None:
        grid = sorted(
            {round(min(max(float(t), 0.0), duration), _TIME_DIGITS) for t in instants}
            | {0.0, duration}
        )
    else:
        n = max(2, int(samples if samples is not None else DFLT_SAMPLES))
        grid = [duration * i / (n - 1) for i in range(n)]
    rects = [path.evaluate(t / duration) for t in grid]
    channels = [
        Channel(
            VIEW, prop, [Keyframe(t, getattr(r, prop)) for t, r in zip(grid, rects)]
        )
        for prop in RECT_PROPERTIES
    ]
    return Timeline(
        duration,
        [Track(VIEW, [PlacedClip(Clip("burns", duration, channels), 0.0)])],
        space=view_space(),
    )


def rect_from_state(state: Mapping[Any, Any]) -> Rect:
    """The crop rectangle of an evaluated state; a property the state lacks is the whole image's."""
    whole = {"x": 0.0, "y": 0.0, "w": 1.0, "h": 1.0}
    return Rect(**{p: float(state.get((VIEW, p), whole[p])) for p in RECT_PROPERTIES})


class _Session:
    """The loaded view: a still, its timeline, and ``render(state)``."""

    def __init__(self, still: np.ndarray, timeline: Any, size: tuple[int, int]):
        self.still = still
        self.timeline = timeline
        self.space = timeline.space  # the core evaluates ``at(t)`` in it
        self.size = size

    def render(self, state: Mapping[Any, Any]) -> bytes:
        """PNG bytes of the crop ``state`` names, at the session's size."""
        height, width = self.still.shape[:2]
        rect = rect_from_state(state)
        if rect.w <= 0 or rect.h <= 0:
            raise ValueError(f"burns: an empty crop rectangle in the state: {rect}")
        hold = BurnsPath.from_start_end(rect, rect)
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
        """Load ``job.shot``: the timeline is the path over the shot's duration.

        Keyframes sit on every instant the core will ask (each frame, each shutter sample), so
        every frame is exact whatever the frame rate; ``samples=`` overrides with an even grid.
        The output size is the job's: a path's ``output_aspect`` is not consulted (the shot's
        resolution decides, and the crop is cover-trimmed to it, as ``ken_burns_video`` does
        for an explicit ``output_size``).
        """
        duration = float(job.shot.duration)
        if self.samples is not None:
            timeline = path_timeline(self.path, duration, samples=self.samples)
        else:
            instants = (t for request in job.requests() for t in request.times)
            timeline = path_timeline(self.path, duration, instants=instants)
        width, height = job.size
        yield _Session(
            self._still, timeline, (width * job.supersample, height * job.supersample)
        )


def burns_renderer(
    image: Any, path: BurnsPath, *, samples: int | None = None, **options: Any
):
    """An ``an`` ``Renderer`` that films ``image`` along ``path``: the core's clock, capture and mp4 sink.

    ``options`` go to :func:`an.engines.frame_stage_renderer` (``name``, ``renderers``, ``error``).
    """
    from an.engines import frame_stage_renderer

    return frame_stage_renderer(BurnsEngine(image, path, samples=samples), **options)
