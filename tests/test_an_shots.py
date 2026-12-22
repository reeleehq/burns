"""``renderer: burns`` in an ``an`` scene (burns#24): binding, validation, registration, a render."""

from __future__ import annotations

import inspect
import re
import shutil
import struct
import textwrap
import zlib
from importlib import import_module
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("an")

from an.adapters import get_renderer  # noqa: E402
from an.adapters._base import RENDERER_ENTRY_POINT_GROUP, RenderContext  # noqa: E402
from an.ir.schema import AssetRef, Camera, Meta, SceneIR, Shot  # noqa: E402
from an.ir.validate import validate_semantic  # noqa: E402
from an.stores import build_project_mall  # noqa: E402
from PIL import Image  # noqa: E402

import burns  # noqa: E402
from burns import BurnsPath, Rect, an_shots, resolve_move  # noqa: E402
from burns.an_shots import OPTIONS, BurnsShotError, bind_shot  # noqa: E402

SIZE = (64, 48)
ASPECT = SIZE[0] / SIZE[1]


def _picture(mall, ref, *names, store="environments"):
    """An environment (or prop) whose document names ``names``, each a red left half and a blue right one."""
    planes = [{"name": n, "art": {"kind": "image", "src": n}, "depth": 0.0} for n in names]
    mall[store][ref] = {"name": ref, "planes": planes}
    pixels = np.zeros((96, 128, 3), np.uint8)
    pixels[:, :64, 0] = pixels[:, 64:, 2] = 220
    for n in names:
        path = mall[store].sidecar_path(ref, n)
        path.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray(pixels).save(path)


def _entity(ref, *, store="environments", kind="environment", **kw):
    return AssetRef(kind=kind, id=ref, store=store, ref=ref, **kw)


AUTHORED = BurnsPath.from_start_end(Rect(0, 0, 1, 1), Rect(0.5, 0.5, 0.5, 0.5))


def _shot(*refs, entity=None, **kw):
    options = kw.pop("options", {"move": "drift_right"})
    return Shot(id="s", renderer="burns", duration=1.0, options=options,
                entities=[_entity(r, **(entity or {})) for r in refs or ("harbour",)], **kw)


@pytest.fixture
def mall(tmp_path):
    mall = build_project_mall(tmp_path / "project")
    _picture(mall, "harbour", "plates/harbour.png")
    return mall


def _bound(shot, mall):
    return bind_shot(shot, mall, aspect=ASPECT)


def test_the_entity_s_picture_and_the_options_make_the_path(mall):
    options = dict(move="push_in", zoom=1.4, focus=[0.6, 0.3, 0.2, 0.2], easing="linear")
    still, path = _bound(_shot(options=options), mall)
    assert still == mall["environments"].sidecar_path("harbour", "plates/harbour.png")
    move = options.pop("move")
    assert path == resolve_move(move, image=still, aspect=ASPECT, **options)
    assert path != _bound(_shot(options={"move": "push_in"}), mall)[1]


def test_a_stored_path_is_the_move_and_no_move_is_the_seed_s(mall):
    assert _bound(_shot(options={"move": AUTHORED.to_dict()}), mall)[1] == AUTHORED
    auto = {seed: _bound(_shot(options={"seed": seed}), mall)[1] for seed in range(12)}
    still = _bound(_shot(), mall)[0]
    assert auto[3] == resolve_move("auto", image=still, aspect=ASPECT, seed=3)
    assert len({str(p.to_dict()) for p in auto.values()}) > 1


def test_among_several_entities_the_shot_says_which(mall):
    _picture(mall, "alley", "alley.jpg")
    shot = _shot("harbour", "alley", options={"still": "alley"})
    assert _bound(shot, mall)[0].name == "alley.jpg"


def test_a_voice_is_not_a_picture_to_choose_from(mall):
    shot = _shot()
    shot.entities.append(_entity("teller", store="voices", kind="voice"))
    assert _bound(shot, mall)[0].name == "harbour.png"


@pytest.mark.parametrize(
    "shot, said",
    [
        (_shot("harbour", "alley"), "options.still"),
        (_shot("harbour", options={"still": "quay"}), "'quay'"),
        (Shot(id="s", renderer="burns", duration=1.0), "no entity"),
        (_shot("nowhere"), "not in the project"),
        (_shot("two"), "names 2 pictures"),
        (_shot("drawn"), "names 0 pictures"),
        (_shot("gone"), "not a file"),
        (_shot("outside"), "not a file"),
        (_shot("broken"), "cannot identify"),
        (_shot(options={"move": "whip"}), "unknown camera move"),
        (_shot(options={"move": "hold", "zoom": "big"}), "shot 's'"),
        (_shot(options={"mvoe": "hold"}), "mvoe"),
        (_shot("broken", options={"move": AUTHORED.to_dict()}), "cannot identify"),
        (_shot("huge", options={"move": AUTHORED.to_dict()}), "decompression bomb"),
        (_shot(options={"seed": float("inf")}), "infinity"),
        (_shot(options={"move": AUTHORED.to_dict(), "zoom": 2}), "does not use \\['zoom'\\]"),
        (_shot(options={"move": "hold", "seed": 3}), "does not use \\['seed'\\]"),
        (_shot(camera=Camera(move="push_in")), "options.move"),
        (_shot(options={"move": "hold", "on_aspect_mismatch": "refit"}), "on_aspect_mismatch"),
        (_shot(options={"focus": [0, 0, 0.5, 0.5], "content_box": [0, 0, 1, 1]}), "content_box"),
        (_shot("cut_short", options={"move": AUTHORED.to_dict()}), "truncated"),
        (_shot(move="push_in"), "does not read \\['move'\\]"),  # it belongs in the options
        (_shot(entity=dict(overides={"mood": "dusk"})), "overides"),
        (_shot(step_hz=12), "step_hz"),
        (_shot(policy={"locomotion": ["loco.glide"]}), "policy"),
        (_shot(entity=dict(overrides={"mood": "dusk"})), "overrides"),
        (_shot(entity=dict(stage={"x": 10})), "stage"),
        (_shot(actions=[{"kind": "tween", "target": "harbour", "property": "x", "to_value": 1.0, "duration": 1.0}]), "actions"),
    ],
)
def test_what_a_shot_does_not_say_clearly_is_refused_and_an_validate_says_so_too(mall, shot, said):
    _picture(mall, "alley", "alley.jpg")
    _picture(mall, "two", "a.png", "b.png")
    _picture(mall, "gone", "gone.png")
    mall["environments"].sidecar_path("gone", "gone.png").unlink()
    _picture(mall, "broken", "broken.png")
    mall["environments"].sidecar_path("broken", "broken.png").write_bytes(b"not a picture")
    _picture(mall, "cut_short", "cut_short.png")
    whole = mall["environments"].sidecar_path("cut_short", "cut_short.png")
    whole.write_bytes(whole.read_bytes()[:-60])
    _picture(mall, "huge", "huge.png")
    size = b"IHDR" + struct.pack(">IIBBBBB", 20_000, 20_000, 1, 0, 0, 0, 0)  # it says so, and stops there
    header = b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + size + struct.pack(">I", zlib.crc32(size))
    mall["environments"].sidecar_path("huge", "huge.png").write_bytes(header + struct.pack(">I", 0) + b"IDAT")
    for ref, src in {"drawn": "a.svg", "outside": "../harbour/plates/harbour.png"}.items():
        mall["environments"][ref] = {"name": ref, "planes": [{"name": "p", "art": {"kind": "image", "src": src}}]}
    with pytest.raises(BurnsShotError, match=said):
        _bound(shot, mall)
    assert any(re.search(said, f) for f in _findings(shot, mall))


def _findings(shot, mall, *, size=SIZE):
    """What ``an validate`` refuses of the shot under burns' own check."""
    scene = SceneIR(meta=Meta(title="t", resolution=dict(width=size[0], height=size[1])), timeline=[shot])
    report = validate_semantic(
        scene, available_environments=mall and mall["environments"], available_props=mall and mall["props"]
    )
    return [
        f.description for f in report.findings if f.severity == "error" and f.description.startswith("shot 's'")
    ]


def test_a_good_shot_validates_and_without_stores_only_the_shot_is_read(mall):
    assert _findings(_shot(), mall) == []
    assert _findings(_shot("nowhere"), None) == []
    assert _findings(_shot(options={"mvoe": 1}), None)


def test_the_documented_shot_is_what_an_reads_from_a_scene_file(mall):
    from an.ir.sync import markdown_to_ir

    documented = inspect.getdoc(an_shots).split(".. code-block:: markdown")[1]
    shot_md = textwrap.dedent(documented.split("**The still**")[0]).strip()
    assert shot_md in (Path(__file__).parent.parent / "README.md").read_text("utf-8")
    [shot] = markdown_to_ir(f"# Harbour\n\n{shot_md}\n").timeline
    assert (shot.renderer, shot.duration, len(shot.entities)) == ("burns", 6, 1)
    assert shot.options["move"] == "push_in"
    _bound(shot, mall)


def test_a_focus_of_none_is_no_focus(mall):
    _bound(_shot(options={"focus": None, "content_box": [0, 0, 1, 1]}), mall)


def test_what_an_does_around_any_shot_is_accepted(mall):
    shot = _shot(
        options={"focus": [0, 0, 0.5, 0.5], "content_box": [0, 0, 1, 1], "keep_inside_content_box": True},
        entity=dict(library="environment.harbour@v001", overrides={}),
        transition={"kind": "fade", "duration": 0.2},
        sounds=[{"sound": "bell", "at": 0.1}],
        dialogue=[{"speaker": "teller", "text": "Calm today."}],
        narration=[{"text": "A calm day."}],
        policy={},
    )
    assert _bound(shot, mall)[0].name == "harbour.png"


def test_only_burns_shots_are_checked(mall):
    other = _shot(options={"mvoe": 1}, camera=Camera(move="push_in"))
    assert _findings(other.model_copy(update={"renderer": "cutout"}), mall) == []


def test_a_stored_path_is_checked_against_the_film_s_own_shape(mall):
    wide = BurnsPath.from_start_end(Rect(0, 0, 1, 1), Rect(0, 0, 1, 1), output_aspect=2.0)
    shot = _shot(options={"move": wide.to_dict()})
    assert _findings(shot, mall, size=(100, 50)) == []
    assert _findings(shot, mall, size=(50, 100))
    assert _findings(_shot(), mall, size=(100, 0)) == []  # a mistake of the scene, not of the shot


def test_the_check_is_burns_own_and_comes_after_the_core_s():
    from an.genres.registry import check_names, checks

    assert check_names(owner="burns") == ("burns.shot",)
    order = [check.name for check in checks("shot")]
    assert order.index("burns.shot") > order.index("renderer")


def test_the_options_are_the_resolver_s_arguments():
    assert set(OPTIONS) >= {"still", "move", "zoom", "focus", "seed", "easing"}
    assert not {"image", "aspect"} & set(OPTIONS)


def test_the_package_declares_the_module_that_registers_the_renderer():
    tomllib = pytest.importorskip("tomllib")  # Python 3.11
    project = Path(burns.__file__).parents[1] / "pyproject.toml"
    if not project.is_file():
        pytest.skip("not a source checkout")
    declared = tomllib.loads(project.read_text(encoding="utf-8"))["project"]["entry-points"]
    module = declared[RENDERER_ENTRY_POINT_GROUP]["burns"]
    assert import_module(module) is an_shots
    assert isinstance(get_renderer("burns").engine, an_shots.ShotEngine)


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_a_scene_s_shot_is_filmed_and_a_new_picture_changes_the_film(mall, tmp_path):
    ctx = RenderContext(mall=mall, work_dir=tmp_path / "work", fps=5, resolution=SIZE)
    path = BurnsPath.from_start_end(Rect(0, 0, 0.5, 0.5), Rect(0.5, 0, 0.5, 0.5), easing="linear", output_aspect=ASPECT)
    shot = _shot(options={"move": path.to_dict()})

    def film():
        result = get_renderer("burns").render(shot, ctx)
        assert result.mp4_path.stat().st_size and len(result.frame_manifest) == 5
        ends = result.frame_manifest[0], result.frame_manifest[-1]
        return [np.asarray(Image.open(f).convert("RGB")).mean(axis=(0, 1)) for f in ends]

    first, last = film()
    assert first[0] > 200 and first[2] < 20  # all red, then most of the way to the blue half
    assert last[2] > 100 > last[0]
    still = mall["environments"].sidecar_path("harbour", "plates/harbour.png")
    Image.new("RGB", (128, 96), (0, 220, 0)).save(still)
    assert all(colour[1] > 200 for colour in film())
