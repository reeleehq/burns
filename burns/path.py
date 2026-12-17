"""The render-agnostic Ken Burns motion spec: :class:`BurnsPath`.

A :class:`BurnsPath` is the single source of truth for *how the virtual camera
moves over a still image* — pure data, no image, no encoder, no frame count.
Its one job is :meth:`BurnsPath.evaluate`: given a normalized clock time
``t in [0, 1]`` it returns the :class:`~burns.rect.Rect` viewport at that
instant. That pure ``t -> Rect`` primitive is what makes the motion unit-
testable without rendering, serializable across the wire as JSON, and
re-implementable identically in JS/TS for an in-browser preview.

The model mirrors the professional NLE consensus and Remotion's
``interpolate``:

- **Keyframes** are ``(t, Rect)`` waypoints with ``t in [0, 1]``. Two keyframes
  is the canonical Start/End Ken Burns case; N keyframes is the strict
  generalization (a hold is two keyframes with equal rects; a single keyframe is
  also valid and means a static framing).
- **Easing** (a CSS timing function) is composed *over* the geometry —
  ``evaluate(t) == geometry(easing(t))`` — keeping motion *shape* orthogonal to
  motion *speed*. Default ``"ease-in-out"`` (the cinematic norm).
- **output_aspect** is metadata: the aspect ratio the render should fill. When
  it differs from the source image's AR the renderer cover-crops; when ``None``
  the output AR equals the image's. :meth:`evaluate` never reads it: it only
  travels with the path. The *constructors* (:meth:`BurnsPath.push_in`,
  :func:`ken_burns_path`) do read it, to shape the rectangles they build, and a
  rect's ``w / h`` is in image-normalised units, so they also need the source's
  aspect (``image_aspect``) to get a window that really has the output's shape.

:func:`ken_burns_path` is a convenience generator: it maps a small intent
vocabulary (a sequence index, a style, a zoom, a pan) to a cohesive, fully
deterministic :class:`BurnsPath`, so callers animating a sequence of images get
non-repetitive motion without hand-authoring rectangles.
"""

from __future__ import annotations

import math
import warnings
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Sequence, Union

from burns.easing import DFLT_EASING, EasingLike, parse_easing
from burns.rect import Rect

# A keyframe: a normalized time in [0, 1] paired with the viewport at that time.
Keyframe = tuple[float, Rect]

SPEC_VERSION = 1

_VALID_STYLES = ("push", "drift", "wander")

#: Per-style default easing. ``wander`` is one continuous route, so it defaults to
#: constant-speed ``"linear"`` (no ease-in/out stop at each end); the other
#: styles keep the cinematic :data:`~burns.easing.DFLT_EASING`.
_STYLE_EASING = {"wander": "linear"}

#: ``style="wander"`` defaults (a keyword of :func:`ken_burns_path` each).
WANDER_ZOOM_MAX = 1.4
WANDER_POINTS = 4
#: Keyframes per leg between two points of interest: the smoothness of the route.
WANDER_STEPS = 8


#: A source's shape: its ``width / height``, or its ``(width, height)`` size.
ImageAspect = Union[float, tuple[float, float]]


def window_aspect(
    output_aspect: Union[float, None],
    image_aspect: Union[ImageAspect, None] = None,
) -> float:
    """The ``w / h`` a rect needs, in image-normalised units, to show ``output_aspect``.

    A rect's sides are fractions of the image's own sides, so a window that is
    16:9 on screen over a 16:9 image is the *square* ``w == h == 1`` in these
    units. The ratio is ``output_aspect / image_aspect``.

    ``image_aspect=None`` keeps the original behaviour, which treats the source
    as square and is only right for a square source; it emits a
    :class:`FutureWarning`. Non-positive or non-finite aspects raise.
    ``image_aspect`` may also be the image's ``(width, height)`` size, i.e. PIL's
    ``.size``; **not** NumPy's ``.shape``, which is ``(height, width)``.

    Examples:
        >>> window_aspect(16 / 9, 16 / 9)  # same shape: the full frame
        1.0
        >>> round(window_aspect(16 / 9, 4 / 3), 4)  # 4:3 source, 16:9 delivery
        1.3333
        >>> window_aspect(None, 4 / 3)
        1.0
        >>> round(window_aspect(16 / 9, (1600, 1200)), 4)  # the size works too
        1.3333
    """
    if isinstance(image_aspect, Sequence) and not isinstance(image_aspect, str):
        if len(image_aspect) != 2 or not all(v > 0 for v in image_aspect):
            raise ValueError(
                "image_aspect size must be (width, height) with both > 0, "
                f"got {image_aspect!r}"
            )
        image_aspect = image_aspect[0] / image_aspect[1]
    for name, value in (
        ("output_aspect", output_aspect),
        ("image_aspect", image_aspect),
    ):
        if value is not None and not (0 < value < math.inf):
            raise ValueError(f"{name} must be a positive finite number, got {value!r}")
    if output_aspect is None:
        return 1.0
    if image_aspect is None:
        warnings.warn(
            "output_aspect without image_aspect treats the source as square, so a "
            "non-square image is cropped at zoom 1.0 (burns#30). Pass "
            "image_aspect=width / height; omitting it will become an error.",
            FutureWarning,
            stacklevel=4,
        )
        return output_aspect
    return output_aspect / image_aspect


@dataclass(frozen=True)
class BurnsPath:
    """A time-parameterized pan/zoom motion over a still image.

    Construct it directly from keyframes, or via :meth:`from_start_end` /
    :meth:`push_in` for the common cases, or via :func:`ken_burns_path` for
    deterministic per-index motion across a sequence.

    Args:
        keyframes: a sequence of ``(t, Rect)`` waypoints, ``t in [0, 1]``,
            strictly increasing in ``t``. Must have at least one entry; the
            first ``t`` should be ``0.0`` and the last ``1.0`` for the whole
            clock to be covered (out-of-range ``t`` clamps to the ends).
        easing: a CSS timing-function spec (name / ``cubic-bezier(...)`` /
            4-tuple) or a callable ``[0,1] -> [0,1]``. Default ``"ease-in-out"``.
        interp: geometry interpolation between keyframes. Only ``"linear"`` is
            implemented; the field exists so the spec can carry richer schemes
            (``"catmull-rom"``, ``"bezier"``) without a format change.
        output_aspect: the aspect ratio (``width / height``) the render should
            fill. ``None`` means "match the source image".
        version: spec schema version (for forward-compatible serialization).

    Examples:
        >>> p = BurnsPath.from_start_end(
        ...     Rect(0, 0, 1, 1), Rect.from_center_zoom(0.5, 0.5, 1.3)
        ... )
        >>> p.evaluate(0.0)
        Rect(x=0.0, y=0.0, w=1.0, h=1.0)
        >>> round(p.evaluate(1.0).zoom, 4)
        1.3
        >>> p.duration_keyframes  # number of waypoints
        2
    """

    keyframes: tuple[Keyframe, ...]
    easing: EasingLike = DFLT_EASING
    interp: str = "linear"
    output_aspect: Union[float, None] = None
    version: int = SPEC_VERSION
    _ease: Callable[[float], float] = field(
        default=None,
        init=False,
        repr=False,
        compare=False,  # type: ignore[assignment]
    )

    def __post_init__(self) -> None:
        kfs = tuple((float(t), r) for t, r in self.keyframes)
        if not kfs:
            raise ValueError("BurnsPath: keyframes must be non-empty")
        times = [t for t, _ in kfs]
        if any(b <= a for a, b in zip(times, times[1:])):
            raise ValueError(
                f"BurnsPath: keyframe times must strictly increase, got {times}"
            )
        if times[0] < 0.0 or times[-1] > 1.0:
            raise ValueError(
                f"BurnsPath: keyframe times must lie in [0, 1], got {times}"
            )
        if self.interp != "linear":
            raise ValueError(
                f"BurnsPath: only interp='linear' is implemented, got {self.interp!r}"
            )
        object.__setattr__(self, "keyframes", kfs)
        object.__setattr__(self, "_ease", parse_easing(self.easing))

    @property
    def duration_keyframes(self) -> int:
        """Number of keyframe waypoints (``2`` for the canonical Start/End)."""
        return len(self.keyframes)

    def evaluate(self, t: float) -> Rect:
        """The viewport :class:`Rect` at normalized clock time ``t in [0, 1]``.

        Applies easing to the clock, then linearly interpolates the geometry at
        the eased progress. Pure and deterministic: no image, no I/O, no frame
        count. ``t`` outside ``[0, 1]`` clamps to the nearest end.

        Examples:
            >>> p = BurnsPath.from_start_end(
            ...     Rect(0, 0, 1, 1), Rect(0, 0, 0.5, 0.5), easing="linear"
            ... )
            >>> p.evaluate(0.5)
            Rect(x=0.0, y=0.0, w=0.75, h=0.75)
        """
        u = self._ease(t)
        kfs = self.keyframes
        if u <= kfs[0][0]:
            return kfs[0][1]
        if u >= kfs[-1][0]:
            return kfs[-1][1]
        for (t0, r0), (t1, r1) in zip(kfs, kfs[1:]):
            if t0 <= u <= t1:
                local = (u - t0) / (t1 - t0) if t1 > t0 else 0.0
                return r0.lerp(r1, local)
        return kfs[-1][1]  # pragma: no cover — covered by the u >= end branch

    def reversed(self) -> "BurnsPath":
        """Swap start and end (the NLE "Swap Start and End Areas" button).

        Mirrors every keyframe's time about ``0.5`` and re-sorts, so the motion
        plays back-to-front. Easing/interp/output_aspect are preserved.

        Examples:
            >>> p = BurnsPath.from_start_end(Rect(0, 0, 1, 1), Rect(0, 0, .5, .5))
            >>> p.reversed().evaluate(0.0)
            Rect(x=0.0, y=0.0, w=0.5, h=0.5)
        """
        flipped = tuple(sorted((1.0 - t, r) for t, r in self.keyframes))
        return BurnsPath(
            keyframes=flipped,
            easing=self.easing,
            interp=self.interp,
            output_aspect=self.output_aspect,
            version=self.version,
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the versioned JSON wire format (the cross-language SSOT).

        Easing is stored as the original CSS string / 4-tuple. A callable easing
        cannot be serialized and raises — use a CSS spec for paths that travel.

        Examples:
            >>> p = BurnsPath.from_start_end(Rect(0, 0, 1, 1), Rect(0, 0, .5, .5))
            >>> d = p.to_dict()
            >>> d["version"], d["easing"], len(d["keyframes"])
            (1, 'ease-in-out', 2)
        """
        if callable(self.easing):
            raise ValueError(
                "BurnsPath.to_dict: a callable easing is not serializable; "
                "use a CSS easing string/tuple for paths that cross the wire."
            )
        easing = self.easing
        if isinstance(easing, Sequence) and not isinstance(easing, str):
            easing = list(easing)
        return {
            "version": self.version,
            "keyframes": [
                {"t": t, "rect": {"x": r.x, "y": r.y, "w": r.w, "h": r.h}}
                for t, r in self.keyframes
            ],
            "interp": self.interp,
            "easing": easing,
            "output_aspect": self.output_aspect,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "BurnsPath":
        """Rebuild a :class:`BurnsPath` from :meth:`to_dict` output.

        Examples:
            >>> p = BurnsPath.from_start_end(Rect(0, 0, 1, 1), Rect(0, 0, .5, .5))
            >>> BurnsPath.from_dict(p.to_dict()) == p
            True
        """
        keyframes = tuple(
            (
                kf["t"],
                Rect(
                    kf["rect"]["x"], kf["rect"]["y"], kf["rect"]["w"], kf["rect"]["h"]
                ),
            )
            for kf in d["keyframes"]
        )
        easing = d.get("easing", DFLT_EASING)
        if isinstance(easing, list):
            easing = tuple(easing)
        return cls(
            keyframes=keyframes,
            easing=easing,
            interp=d.get("interp", "linear"),
            output_aspect=d.get("output_aspect"),
            version=d.get("version", SPEC_VERSION),
        )

    @classmethod
    def from_start_end(
        cls,
        start: Rect,
        end: Rect,
        *,
        easing: EasingLike = DFLT_EASING,
        output_aspect: Union[float, None] = None,
    ) -> "BurnsPath":
        """The canonical two-rectangle Ken Burns case (Start frame -> End frame).

        Examples:
            >>> BurnsPath.from_start_end(Rect(0, 0, 1, 1), Rect(0, 0, .5, .5))
            ... # doctest: +ELLIPSIS
            BurnsPath(keyframes=((0.0, Rect(...)), (1.0, Rect(...))), ...)
        """
        return cls(
            keyframes=((0.0, start), (1.0, end)),
            easing=easing,
            output_aspect=output_aspect,
        )

    @classmethod
    def push_in(
        cls,
        zoom: float = 1.3,
        *,
        to: tuple[float, float] = (0.5, 0.5),
        easing: EasingLike = DFLT_EASING,
        output_aspect: Union[float, None] = None,
        image_aspect: Union[ImageAspect, None] = None,
    ) -> "BurnsPath":
        """The 90%-case constructor: a slow push from the full image toward
        ``to`` at ``zoom``.

        Args:
            output_aspect: the delivery's ``width / height`` (see :class:`BurnsPath`).
            image_aspect: the source's ``width / height`` (or its PIL ``(width, height)`` size, not NumPy's ``.shape``). **Pass it whenever
                ``output_aspect`` is set**; without it the source is treated as
                square, and on any other shape the zoom-1.0 window already
                crops the image (a 16:9 source loses ~44% of its height).

        Examples:
            >>> round(BurnsPath.push_in().evaluate(1.0).zoom, 4)
            1.3
            >>> BurnsPath.push_in(output_aspect=16 / 9, image_aspect=16 / 9).evaluate(0.0)
            Rect(x=0.0, y=0.0, w=1.0, h=1.0)
        """
        cx, cy = to
        aspect = window_aspect(output_aspect, image_aspect)
        return cls.from_start_end(
            Rect(0.0, 0.0, 1.0, 1.0)
            if output_aspect is None
            else Rect.from_center_zoom(0.5, 0.5, 1.0, aspect=aspect),
            Rect.from_center_zoom(cx, cy, zoom, aspect=aspect),
            easing=easing,
            output_aspect=output_aspect,
        )


# A single panel of a multi-image film: the still to animate, the motion path
# over it, and how long (seconds) it occupies the film. Audio is supplied
# separately as one combined track for the whole film (renderer stays pure
# visual), so it is not part of a panel.
PanelInput = tuple[Union[str, Path, Any], BurnsPath, float]


def ken_burns_path(
    index: int,
    *,
    style: str = "push",
    zoom: float = 1.18,
    pan: float = 0.06,
    easing: Union[EasingLike, None] = None,
    output_aspect: Union[float, None] = None,
    image_aspect: Union[ImageAspect, None] = None,
    focus: Union[tuple[float, float], None] = None,
    seed: int = 0,
    zoom_max: float = WANDER_ZOOM_MAX,
    points: int = WANDER_POINTS,
    focals: Sequence[Rect] = (),
) -> BurnsPath:
    """A deterministic :class:`BurnsPath` for the ``index``-th image of a sequence.

    Maps intent to geometry so a sequence of images gets cohesive, non-repetitive
    motion without hand-authoring rectangles. Per-index deterministic: identical
    args always return an identical path. Duration is *not* part of the path — it
    is a render-time parameter (pass it to :func:`burns.ken_burns_video` /
    :func:`burns.ken_burns_film`).

    Three styles:

    - ``style="push"`` (default) — the "cinematic push": one slow zoom toward an
      off-center focal point. **Odd indices push in, even indices pull out**, so a
      sequence has visual rhythm without changing direction *within* a shot. The
      focal direction rotates through compass octants per index.
    - ``style="drift"`` — pure horizontal pan at a constant zoom, alternating
      direction per index (odd drifts right, even left). ``zoom`` is ignored;
      drift derives its own zoom from ``pan`` so the slide is visible.
    - ``style="wander"`` — a travelling path for long backgrounds: the window
      visits ``points`` random points of interest, zooming anywhere in
      ``[1, zoom_max]``, along one smooth (Catmull-Rom) route with no stops and
      no sudden turns. It is a pure function of ``(seed, index, aspect, zoom_max,
      points, focals)`` — the TypeScript ``kenBurnsPath`` returns the same path
      (held by the golden vectors), so a browser preview and a server render
      draw the same motion. The window never leaves the image and keeps the
      output aspect. ``zoom``, ``pan`` and ``focus`` are ignored.

    Args:
        index: the image's 1-based position in the sequence.
        style: ``"push"`` (default), ``"drift"`` or ``"wander"``.
        zoom: the zoomed-end magnification (> 1.0) for ``"push"``.
        pan: focal-point offset (``"push"``) or total horizontal travel
            (``"drift"``), in ``[0, 1]`` image units.
        easing: CSS timing function or callable. ``None`` (default) means the
            style's own: ``"ease-in-out"`` (the cinematic slow-in/slow-out) for
            push and drift, ``"linear"`` (one continuous route) for wander.
        output_aspect: aspect ratio the render should fill (``None`` = match image).
        image_aspect: the source's ``width / height``. Pass it whenever
            ``output_aspect`` is set (see :meth:`BurnsPath.push_in`); without it
            the source is treated as square.
        focus: optional normalised ``(cx, cy)`` in the image that ``"push"``
            zooms toward (a face, the open side of a landscape) instead of the
            index's compass octant; ``pan`` is then ignored. Odd-in/even-out
            is unchanged. ``None`` (default) gives exactly the index-based
            path. ``"drift"`` and ``"wander"`` ignore it.
        seed: ``"wander"`` only: the route's seed, an integer in ``[0, 2**32)``;
            each ``index`` gets its own route from the same seed.
        zoom_max: ``"wander"`` only: the largest magnification (>= 1.0).
        points: ``"wander"`` only: how many points of interest per image (>= 2).
        focals: ``"wander"`` only: normalised :class:`~burns.rect.Rect` regions
            (faces, a subject) the route prefers: every second point lands
            inside one, cycling through the list. Empty (default): none.

    Returns:
        A :class:`BurnsPath`: two keyframes (Start and End) for push and drift;
        ``(points - 1) * WANDER_STEPS + 1`` for wander.

    Examples:
        >>> ken_burns_path(1).evaluate(0.0)  # odd: push in, starts full
        Rect(x=0.0, y=0.0, w=1.0, h=1.0)
        >>> ken_burns_path(2).evaluate(1.0)  # even: pull out, ends full
        Rect(x=0.0, y=0.0, w=1.0, h=1.0)
        >>> ken_burns_path(3) == ken_burns_path(3)  # deterministic
        True
        >>> ken_burns_path(1, focus=(0.25, 0.4), zoom=2.0).evaluate(1.0).center
        (0.25, 0.4)
        >>> w = ken_burns_path(1, style="wander", seed=7)
        >>> w == ken_burns_path(1, style="wander", seed=7)
        True
        >>> w == ken_burns_path(1, style="wander", seed=8)
        False
    """
    if style not in _VALID_STYLES:
        raise ValueError(
            f"ken_burns_path: style must be one of {_VALID_STYLES}, got {style!r}"
        )
    if focus is not None and not all(0.0 <= v <= 1.0 for v in focus):
        raise ValueError(f"ken_burns_path: focus must be within [0, 1], got {focus!r}")
    if style == "wander":
        return BurnsPath(
            keyframes=_wander_keyframes(
                index,
                seed=seed,
                zoom_max=zoom_max,
                points=points,
                aspect=window_aspect(output_aspect, image_aspect),
                focals=focals,
            ),
            easing=_STYLE_EASING["wander"] if easing is None else easing,
            output_aspect=output_aspect,
        )
    easing = DFLT_EASING if easing is None else easing
    start, end = _endpoints_for_style(
        style,
        index,
        zoom=zoom,
        pan=pan,
        aspect=window_aspect(output_aspect, image_aspect),
        focus=focus,
    )
    return BurnsPath.from_start_end(
        start, end, easing=easing, output_aspect=output_aspect
    )


_U32 = 0xFFFFFFFF


def _imul(a: int, b: int) -> int:
    """32-bit integer product, as JavaScript's ``Math.imul`` (unsigned here)."""
    return (a * b) & _U32


def _mulberry32(state: int) -> Callable[[], float]:
    """A 32-bit PRNG (mulberry32) returning floats in ``[0, 1)``.

    Chosen over :mod:`random` because it is a dozen integer operations that
    JavaScript reproduces exactly (``Math.imul``), so a seed means the same
    route in both languages.

    Examples:
        >>> r = _mulberry32(1)
        >>> [round(r(), 6) for _ in range(2)]
        [0.627074, 0.002736]
    """
    a = state & _U32

    def draw() -> float:
        nonlocal a
        a = (a + 0x6D2B79F5) & _U32
        t = _imul(a ^ (a >> 15), 1 | a)
        t = ((t + _imul(t ^ (t >> 7), 61 | t)) & _U32) ^ t
        return ((t ^ (t >> 14)) & _U32) / 4294967296.0

    return draw


def _catmull_rom(p0: float, p1: float, p2: float, p3: float, u: float) -> float:
    """Uniform Catmull-Rom between ``p1`` and ``p2`` at ``u in [0, 1]``.

    The operation order is fixed: the TypeScript twin repeats it verbatim so
    the two agree to the last bit.

    Examples:
        >>> _catmull_rom(0.0, 1.0, 2.0, 3.0, 0.5)  # a straight line stays straight
        1.5
    """
    return 0.5 * (
        (2.0 * p1)
        + (-p0 + p2) * u
        + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * u * u
        + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * u * u * u
    )


def _wander_keyframes(
    index: int,
    *,
    seed: int,
    zoom_max: float,
    points: int,
    aspect: float,
    focals: Sequence[Rect],
) -> tuple[Keyframe, ...]:
    """Keyframes of one smooth random route (see ``ken_burns_path(style="wander")``)."""
    if not zoom_max >= 1.0:
        raise ValueError(f"ken_burns_path: zoom_max must be >= 1, got {zoom_max!r}")
    if int(points) != points or points < 2:
        raise ValueError(
            f"ken_burns_path: points must be an integer >= 2, got {points!r}"
        )
    if int(seed) != seed or not 0 <= seed <= _U32:
        raise ValueError(
            f"ken_burns_path: seed must be an integer in [0, 2**32), got {seed!r}"
        )
    if int(index) != index:
        raise ValueError(f"ken_burns_path: index must be an integer, got {index!r}")
    draw = _mulberry32(int(seed) + _imul(int(index) & _U32, 0x9E3779B1))
    stops: list[tuple[float, float, float]] = []  # (cx, cy, zoom)
    for k in range(points):
        ux, uy, uz = draw(), draw(), draw()  # always three draws: stable stream
        zoom = 1.0 + (zoom_max - 1.0) * uz
        win = Rect.from_center_zoom(0.5, 0.5, zoom, aspect=aspect)
        if focals and k % 2 == 1:
            f = focals[(k // 2) % len(focals)]
            cx, cy = f.x + f.w * ux, f.y + f.h * uy
        else:
            cx = _span(win.w, ux)
            cy = _span(win.h, uy)
        stops.append((cx, cy, zoom))
    ends = [
        stops[0],
        *stops,
        stops[-1],
    ]  # duplicate the ends: the route starts/ends at a stop
    n = (points - 1) * WANDER_STEPS + 1
    frames: list[Keyframe] = []
    for i in range(n):
        leg, step = divmod(i, WANDER_STEPS)
        if leg >= points - 1:
            leg, u = points - 2, 1.0
        else:
            u = step / WANDER_STEPS
        a, b, c, d = ends[leg : leg + 4]
        cx, cy, zoom = (_catmull_rom(a[j], b[j], c[j], d[j], u) for j in range(3))
        zoom = min(max(zoom, 1.0), zoom_max)  # the spline may overshoot
        frames.append((i / (n - 1), Rect.from_center_zoom(cx, cy, zoom, aspect=aspect)))
    return tuple(frames)


def _span(size: float, u: float) -> float:
    """A centre drawn uniformly so a window of ``size`` fits the unit interval."""
    lo, hi = size / 2.0, 1.0 - size / 2.0
    return lo + u * (hi - lo) if hi >= lo else 0.5


def _endpoints_for_style(
    style: str,
    index: int,
    *,
    zoom: float,
    pan: float,
    aspect: float,
    focus: Union[tuple[float, float], None] = None,
) -> tuple[Rect, Rect]:
    """The ``(start_rect, end_rect)`` for one image under one style.

    ``aspect`` is the window's image-normalised ``w / h`` (:func:`window_aspect`).
    """
    if style == "push":
        # Focal direction cycles through compass octants per index.
        angle = (index * 2 + 1) * (math.pi / 4)
        off_cx = round(0.5 + pan * math.cos(angle), 4)
        off_cy = round(0.5 + pan * math.sin(angle), 4)
        if focus is not None:
            off_cx, off_cy = focus
        full = Rect.from_center_zoom(0.5, 0.5, 1.0, aspect=aspect)
        offset = Rect.from_center_zoom(off_cx, off_cy, zoom, aspect=aspect)
        if index % 2 == 1:
            return full, offset  # push in
        return offset, full  # pull out

    # style == "drift": horizontal pan at a constant zoom.
    direction = 1 if index % 2 == 1 else -1
    half = min(pan, 0.45)  # pan must stay < 0.5
    start_cx = round(0.5 - direction * half, 4)
    end_cx = round(0.5 + direction * half, 4)
    # Smallest zoom whose window can reach 0.5 ± half, plus headroom so the
    # slide reads as motion rather than riding the edges.
    # A window narrower than the frame (aspect < 1) already spans only
    # ``aspect`` of the width at zoom 1.0, so it needs correspondingly less.
    drift_zoom = round(max(1.0, min(1.0, aspect) / (1.0 - 2.0 * half)) + 0.05, 4)
    return (
        Rect.from_center_zoom(start_cx, 0.5, drift_zoom, aspect=aspect),
        Rect.from_center_zoom(end_cx, 0.5, drift_zoom, aspect=aspect),
    )
