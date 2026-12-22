"""``renderer: burns``: a shot of an ``an`` scene filmed as one still and one camera move (burns#24).

:mod:`burns.an_engine` films a given image along a given path. This module lets a **scene** say which:
the picture is the shot's entity, the move is in its options.

.. code-block:: markdown

    ## Shot harbour (burns)

    ```yaml shot
    duration: 6
    options: {move: push_in, zoom: 1.3, focus: [0.4, 0.2, 0.3, 0.4]}
    ```

    ```yaml entities
    - {kind: environment, id: harbour, store: environments, ref: harbour}
    ```

**The still** is the one picture file the entity's document names (an environment with one image plane, say).
A shot with several entities says which it films with ``options.still: <entity id>``.

**The move** is burns' own (:data:`burns.MOVES`, or a :meth:`burns.BurnsPath.to_dict` document), resolved
against the still at the film's aspect each time the shot is rendered, so replacing the picture frames the
move again. It defaults to ``"auto"``, which ``seed`` picks. The other options are the arguments of
:func:`burns.resolve_move` (:data:`OPTIONS`).

**What it does not read is refused**, rather than filmed without a word: every field of the shot and of the
filmed entity outside :data:`SHOT_FIELDS` and :data:`ENTITY_FIELDS` (``Shot.camera`` is ``an``'s own
vocabulary, which burns does not lower yet; a still plays no actions), and an option the move would ignore.
A misspelt key in a ``yaml shot`` block is out of its reach: ``an`` drops it while reading ``scene.md``.
The scene's own settings are not the shot's: ``Meta.step_hz`` steps tweens, and a camera move is not one.

Importing this module registers the renderer and its ``an validate`` check. ``an`` does that by itself, through
the ``an.renderers`` entry point, when burns is installed beside it. No shot keyer is registered, so ``an``
renders a burns shot every time and never serves an old one from its cache.
"""

from __future__ import annotations

import inspect
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from an.adapters import register_renderer
from an.engines import frame_stage_renderer
from an.engines.capture import FrameStageError
from an.genres.registry import SemanticCheck, check_names, register_check
from an.stores import asset_references, inside_folder
from PIL import Image as PIL_Image

from burns.an_engine import BurnsEngine
from burns.moves import resolve_move
from burns.path import BurnsPath

__all__ = [
    "ENTITY_FIELDS",
    "OPTIONS",
    "SHOT_FIELDS",
    "BurnsShotError",
    "ShotEngine",
    "bind_shot",
]

#: The ``Shot.renderer`` value.
RENDERER_NAME: str = "burns"
#: The move of a shot that names none.
DFLT_MOVE: str = "auto"
#: Picture files burns can open (an environment may also name an SVG, which it cannot).
PICTURE_SUFFIXES: frozenset[str] = frozenset({".png", ".jpg", ".jpeg", ".webp"})

#: The arguments of :func:`burns.resolve_move` a shot may set: all but the two the shot itself decides.
_MOVE_OPTIONS: tuple[str, ...] = tuple(
    name
    for name in inspect.signature(resolve_move).parameters
    if name not in ("move", "image", "aspect")
)
#: Every option a burns shot reads.
OPTIONS: tuple[str, ...] = ("still", "move", *_MOVE_OPTIONS)
#: The options a stored path has no use for (it is geometry already), and the one only ``"auto"`` reads.
_NAMED_MOVE_OPTIONS: frozenset[str] = frozenset(
    {"zoom", "focus", "easing", "seed", "content_box", "keep_inside_content_box"}
)
_AUTO_OPTIONS: frozenset[str] = frozenset({"seed"})
#: The option only a stored path has a use for: a named move is made for the film's shape.
_PATH_OPTIONS: frozenset[str] = frozenset({"on_aspect_mismatch"})

#: The fields of a shot that show in a burns film: what burns reads, then what ``an`` does around any
#: renderer (the cut into the shot, and the sound over it).
SHOT_FIELDS: frozenset[str] = frozenset(
    {"id", "renderer", "duration", "entities", "options"}
    | {"transition", "sounds", "dialogue", "narration"}
)
#: The fields of the filmed entity that say which picture it is.
ENTITY_FIELDS: frozenset[str] = frozenset({"kind", "id", "store", "ref", "library"})
#: The order of the check: after ``an``'s own, which name a scene's more basic mistakes.
_CHECK_ORDER: float = 100.0


#: What a bad move, value or picture raises.
_BAD_VALUES: tuple[type[Exception], ...] = (
    TypeError,
    ValueError,
    OSError,
    ArithmeticError,
    PIL_Image.DecompressionBombError,
)


class BurnsShotError(FrameStageError):
    """A burns shot that does not say one still and one move; the message says what to write."""


def _set_beyond(model: Any, fields: frozenset[str]) -> list[str]:
    """The fields of an ``an`` document outside ``fields`` that say something, misspelt ones included."""
    declared = type(model).model_fields
    said = [
        name
        for name, field in declared.items()
        if name not in fields
        and getattr(model, name)
        not in (field.get_default(call_default_factory=True), {}, [])
    ]
    return sorted([*said, *(model.model_extra or {})])


def _refuse_what_is_not_read(shot: Any) -> None:
    """A field burns would drop is refused: the film would differ from the scene without a word."""
    unknown = sorted(set(shot.options) - set(OPTIONS))
    if unknown:
        raise BurnsShotError(
            f"shot {shot.id!r}: a burns shot does not read option(s) {unknown}; it reads {list(OPTIONS)}"
        )
    unread = _set_beyond(shot, SHOT_FIELDS)
    if unread:
        raise BurnsShotError(
            f"shot {shot.id!r}: a burns shot films a still along options.move, and does not read {unread}"
        )
    move = shot.options.get("move", DFLT_MOVE)
    if not isinstance(move, str):
        idle = _NAMED_MOVE_OPTIONS
    else:
        idle = _PATH_OPTIONS | (set() if move == "auto" else _AUTO_OPTIONS)
    if shot.options.get("focus") is not None and not shot.options.get(
        "keep_inside_content_box"
    ):
        idle = idle | {"content_box"}  # it says where to look for what `focus` names
    unused = sorted(idle & set(shot.options))
    if unused:
        raise BurnsShotError(
            f"shot {shot.id!r}: this options.move does not use {unused}"
        )


def _still_entity(shot: Any) -> Any:
    """The entity the shot films: ``options.still``, else its only one (a voice is not seen)."""
    wanted = shot.options.get("still")
    seen = [entity for entity in shot.entities if entity.kind != "voice"]
    ids = [entity.id for entity in seen]
    if wanted is None and len(ids) == 1:
        return seen[0]
    if wanted is None:
        raise BurnsShotError(
            f"shot {shot.id!r}: a burns shot films one entity's picture, and this one has "
            + (
                f"{len(ids)}: say which with options.still, one of {ids}"
                if ids
                else "no entity"
            )
        )
    if wanted not in ids:
        raise BurnsShotError(
            f"shot {shot.id!r}: options.still is {wanted!r}, and the shot's entities are {ids}"
        )
    return seen[ids.index(wanted)]


def _still_path(shot: Any, mall: Mapping[str, Any]) -> Path:
    """The picture file of the entity the shot films."""
    entity = _still_entity(shot)
    where = f"shot {shot.id!r}: {entity.id!r} ({entity.store}/{entity.ref})"
    unread = _set_beyond(entity, ENTITY_FIELDS)
    if unread:
        raise BurnsShotError(f"{where} sets {unread}, which a burns shot does not read")
    store = mall.get(entity.store)
    if store is None or entity.ref not in store:
        raise BurnsShotError(f"{where} is not in the project")
    if not hasattr(store, "sidecar_path"):
        raise BurnsShotError(
            f"{where} is in a store that keeps no files beside its entries"
        )
    named = {
        rel
        for _, rel in asset_references(store[entity.ref])
        if Path(rel).suffix.lower() in PICTURE_SUFFIXES
    }
    if len(named) != 1:
        raise BurnsShotError(
            f"{where} names {len(named)} pictures {sorted(named)}, and a burns shot films one "
            f"({', '.join(sorted(PICTURE_SUFFIXES))})"
        )
    (rel,) = named
    path = inside_folder(store.sidecar_path(entity.ref, "."), rel)
    if path is None or not path.is_file():
        raise BurnsShotError(
            f"{where} names {rel!r}, which is not a file in its folder"
        )
    return path


def bind_shot(
    shot: Any, mall: Mapping[str, Any], *, aspect: float
) -> tuple[Path, BurnsPath]:
    """The picture ``shot`` films and the path over it, for a film of ``aspect`` (width / height).

    Raises :class:`BurnsShotError` when the shot does not name one still in ``mall`` that opens, sets
    something burns does not read, or asks for a move :func:`burns.resolve_move` refuses.
    """
    _refuse_what_is_not_read(shot)
    still = _still_path(shot, mall)
    options = {k: v for k, v in shot.options.items() if k in _MOVE_OPTIONS}
    try:
        with PIL_Image.open(still) as picture:
            picture.load()  # a stored path never looks at the picture, and the film will
        path = resolve_move(
            shot.options.get("move", DFLT_MOVE), image=still, aspect=aspect, **options
        )
    except _BAD_VALUES as error:
        raise BurnsShotError(f"shot {shot.id!r}: {error}") from error
    return still, path


class ShotEngine:
    """The engine of ``renderer: burns``: each shot is a :class:`~burns.an_engine.BurnsEngine` of its own."""

    name = RENDERER_NAME

    def open(self, job: Any):
        """The session of ``job.shot``'s still, moved along its path."""
        width, height = job.size
        still, path = bind_shot(job.shot, job.ctx.mall, aspect=width / height)
        return BurnsEngine(still, path).open(job)


def _check_shot(ctx: Any) -> None:
    """``an validate``: a burns shot names one still and one move.

    Without the project's stores only what the shot itself says is checked.
    """
    shot = ctx.shot
    if shot.renderer != RENDERER_NAME:
        return
    film = ctx.scene.meta.resolution
    if film.width <= 0 or film.height <= 0:  # not this shot's mistake
        film = type(film)()
    try:
        _refuse_what_is_not_read(shot)
        if _still_entity(shot).store in ctx.stores:
            bind_shot(shot, ctx.stores, aspect=film.width / film.height)
    except BurnsShotError as error:
        ctx.report.add("error", ctx.path, str(error))


register_renderer(frame_stage_renderer(ShotEngine(), error=BurnsShotError))
if "burns.shot" not in check_names():  # a reload of this module registers nothing twice
    register_check(
        SemanticCheck(
            "burns.shot",
            _check_shot,
            order=_CHECK_ORDER,
            description="a burns shot names one still and one move",
        ),
        owner=RENDERER_NAME,
    )
