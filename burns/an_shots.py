"""``renderer: burns``: a shot of an ``an`` scene filmed as one still and one camera move (burns#24).

:mod:`burns.an_engine` films a given image along a given path. This module lets a **scene** say which:
the picture is the shot's entity, the move is in its options.

.. code-block:: yaml

    renderer: burns
    duration: 6
    entities:
      - {kind: environment, id: harbour, store: environments, ref: harbour}
    options: {move: push_in, zoom: 1.3, focus: [0.4, 0.2, 0.3, 0.4]}

**The still** is the one picture file the entity's document names (an environment with one image plane, say).
A shot with several entities says which it films with ``options.still: <entity id>``.

**The move** is burns' own (:data:`burns.MOVES`, or a :meth:`burns.BurnsPath.to_dict` document), resolved
against the still at the film's aspect each time the shot is rendered, so replacing the picture frames the
move again. It defaults to ``"auto"``, which ``seed`` picks. The other options are the arguments of
:func:`burns.resolve_move` (:data:`OPTIONS`). ``Shot.camera`` is ``an``'s own vocabulary, which burns does
not lower yet, and a still plays no actions: a shot that sets either is refused, rather than filmed without it.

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
from an.stores._common import asset_references, inside_folder

from burns.an_engine import BurnsEngine
from burns.moves import resolve_move
from burns.path import BurnsPath

__all__ = ["OPTIONS", "BurnsShotError", "ShotEngine", "bind_shot"]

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


class BurnsShotError(FrameStageError):
    """A burns shot that does not say one still and one move; the message says what to write."""


def _refuse_what_is_not_read(shot: Any) -> None:
    """A field burns would drop is refused: the film would differ from the scene without a word."""
    unknown = sorted(set(shot.options) - set(OPTIONS))
    if unknown:
        raise BurnsShotError(
            f"shot {shot.id!r}: a burns shot does not read option(s) {unknown}; it reads {list(OPTIONS)}"
        )
    if shot.camera is not None:
        raise BurnsShotError(
            f"shot {shot.id!r}: a burns shot does not read `camera`; say the move in options.move"
        )
    if shot.actions:
        raise BurnsShotError(
            f"shot {shot.id!r}: a burns shot films a still, so it plays no actions"
        )


def _still_entity(shot: Any) -> Any:
    """The entity the shot films: ``options.still``, else its only one."""
    wanted = shot.options.get("still")
    ids = [entity.id for entity in shot.entities]
    if wanted is None and len(ids) == 1:
        return shot.entities[0]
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
    return shot.entities[ids.index(wanted)]


def _still_path(shot: Any, mall: Mapping[str, Any]) -> Path:
    """The picture file of the entity the shot films."""
    entity = _still_entity(shot)
    where = f"shot {shot.id!r}: {entity.id!r} ({entity.store}/{entity.ref})"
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

    Raises :class:`BurnsShotError` when the shot does not name one still in ``mall``, sets an option or a
    camera burns does not read, or asks for a move :func:`burns.resolve_move` refuses.
    """
    _refuse_what_is_not_read(shot)
    still = _still_path(shot, mall)
    options = {k: v for k, v in shot.options.items() if k in _MOVE_OPTIONS}
    try:
        path = resolve_move(
            shot.options.get("move", DFLT_MOVE), image=still, aspect=aspect, **options
        )
    except (TypeError, ValueError, OSError) as error:  # a bad move, value or picture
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
            description="a burns shot names one still and one move",
        )
    )
