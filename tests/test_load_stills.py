"""A still is filmed as a viewer shows it (burns#56): upright, 16-bit grey scaled, transparency
over white, whichever way it reaches a renderer or a planner."""

import subprocess
import sys

import numpy as np
import pytest
from PIL import Image

from burns import BurnsPath, Rect, ken_burns_film, ken_burns_video, render, resolve_move
from burns.content import MATTE, as_pil, salient_box

W, H = 64, 40
RED, BLUE = (200, 30, 30), (30, 30, 200)
HOLD = BurnsPath.from_start_end(Rect(0, 0, 1, 1), Rect(0, 0, 1, 1))
ORIENTATION = 0x0112


def two_halves(size=(W, H)) -> Image.Image:
    """Red above blue."""
    img = Image.new("RGB", size, RED)
    img.paste(BLUE, (0, size[1] // 2, *size))
    return img


UNDO = {
    2: Image.Transpose.FLIP_LEFT_RIGHT,
    3: Image.Transpose.ROTATE_180,
    4: Image.Transpose.FLIP_TOP_BOTTOM,
    5: Image.Transpose.TRANSPOSE,
    6: Image.Transpose.ROTATE_90,
    7: Image.Transpose.TRANSVERSE,
    8: Image.Transpose.ROTATE_270,
}


def turned(path, orientation, img=None):
    """A picture as a camera held another way stores it: other pixels, and the tag."""
    exif = Image.Exif()
    exif[ORIENTATION] = orientation
    (img or two_halves()).transpose(UNDO[orientation]).save(path, exif=exif)
    return path


def grey16(path):
    Image.fromarray(np.full((H, W), 20000, dtype="uint16")).save(path)
    return path


def clear_right_half(path):
    """Opaque red on the left; on the right, green nobody should see."""
    rgba = np.full((H, W, 4), (0, 255, 0, 0), dtype="uint8")
    rgba[:, : W // 2] = (*RED, 255)
    Image.fromarray(rgba).save(path)
    return path


def first_frame(video) -> np.ndarray:
    import moviepy as mp

    with mp.VideoFileClip(str(video)) as clip:
        return clip.get_frame(0).astype(int)


def near(pixels, colour) -> bool:
    return np.abs(pixels.reshape(-1, 3).mean(axis=0) - colour).max() < 12


def looks_right(kind, frame) -> bool:
    if kind == "turned":
        return near(frame[4 : H // 2 - 4], RED) and near(frame[H // 2 + 4 : -4], BLUE)
    if kind == "grey16":
        return near(frame, (78, 78, 78))
    return near(frame[:, : W // 2 - 4], RED) and near(frame[:, W // 2 + 4 :], MATTE)


STILLS = {
    "turned": lambda d: turned(d / "a.png", 6),
    "grey16": lambda d: grey16(d / "a.png"),
    "clear": lambda d: clear_right_half(d / "a.png"),
}


@pytest.mark.parametrize("backend", ["pillow", "ffmpeg"])
@pytest.mark.parametrize("kind", STILLS)
def test_a_video_shows_the_picture_a_viewer_shows(tmp_path, kind, backend):
    out = ken_burns_video(
        STILLS[kind](tmp_path), HOLD, duration=0.2, fps=10, saveas=tmp_path / "o.mp4", backend=backend
    )
    frame = first_frame(out)
    assert frame.shape == (H, W, 3)
    assert looks_right(kind, frame)


@pytest.mark.parametrize("kind", STILLS)
def test_so_does_a_film_and_a_shot_of_an(tmp_path, kind):
    still = STILLS[kind](tmp_path)
    film = ken_burns_film([(still, HOLD, 0.2)], saveas=str(tmp_path / "f.mp4"), fps=10)
    assert looks_right(kind, first_frame(film))

    pytest.importorskip("an")
    from burns.an_engine import BurnsEngine

    assert looks_right(kind, BurnsEngine(still, HOLD)._still.astype(int))


@pytest.mark.parametrize("orientation", UNDO)
@pytest.mark.parametrize("name", ["a.png", "a.tif"])
@pytest.mark.parametrize("given", [str, Image.open])
def test_a_photo_is_turned_upright_however_it_is_given(tmp_path, orientation, name, given):
    stored = two_halves()
    stored.paste((250, 250, 0), (0, 0, 9, 9))  # one corner, so that a mirrored one shows
    img = as_pil(given(turned(tmp_path / name, orientation, stored)))
    for loaded in (img, as_pil(img)):  # turned once: what is loaded can be loaded again
        assert np.array_equal(np.asarray(loaded), np.asarray(stored))


def test_a_malformed_tag_beside_the_orientation_does_not_stop_the_turn(tmp_path):
    ascii_72 = b"\x1a\x01\x02\x00\x03\x00\x00\x0072\x00\x00"  # XResolution, as text
    orientation_6 = b"\x12\x01\x03\x00\x01\x00\x00\x00\x06\x00\x00\x00"
    exif = b"Exif\0\0II*\0\x08\0\0\0\x02\x00" + orientation_6 + ascii_72 + b"\0" * 4
    for name in ("a.jpg", "a.png", "a.webp"):
        two_halves().transpose(UNDO[6]).save(tmp_path / name, exif=exif)
        img = as_pil(tmp_path / name)
        assert (img.size, as_pil(img).size) == ((W, H), (W, H)), name


def test_a_turned_grey_photo_is_as_dark_as_an_upright_one(tmp_path):
    dark = Image.fromarray(np.full((H, W), 250, dtype="uint16"))
    img = as_pil(turned(tmp_path / "a.png", 6, dark))
    assert (img.size, img.getpixel((0, 0))) == ((W, H), 1)


def test_a_move_is_planned_on_the_picture_that_is_filmed(tmp_path):
    """Upright, the picture is wide: a path planned on the stored pixels would be a tall one's."""
    upright = tmp_path / "upright.png"
    two_halves().save(upright)
    paths = [
        resolve_move("push_in", image=still, aspect=16 / 9)
        for still in (turned(tmp_path / "a.png", 6), upright)
    ]
    assert paths[0] == paths[1]


def test_what_is_hidden_under_transparency_is_not_salient(tmp_path):
    noise = np.random.default_rng(0).integers(0, 255, (120, 160, 4), dtype="uint8")
    noise[..., 3] = 0
    seen = noise.copy()
    seen[30:60, 20:60, 3] = 255
    x, y, w, h = salient_box(seen, min_size=0.1)
    assert x + w < 0.6 and y + h < 0.75


@pytest.mark.parametrize(
    "array, value",
    [
        (np.full((2, 2), 65535, dtype="uint16"), 255),
        (np.full((2, 2), 20000, dtype="int32"), 78),
        (np.full((2, 2), 200, dtype="int32"), 200),  # 8 bits in a wide type
        (np.full((2, 2), 200, dtype="uint8"), 200),
        (np.full((2, 2), 200, dtype="uint16"), 1),  # always full range
        (np.full((2, 2), 1_000_000, dtype="int32"), 255),
        (np.full((2, 2), -5, dtype="int32"), 0),
    ],
)
def test_grey_is_scaled_only_from_sixteen_bits(array, value):
    assert as_pil(array).getpixel((0, 0)) == value
    pixels, w, h, _ = render._load_image(array, where="t")
    assert (pixels == value).all() and pixels.shape == (2, 2, 3)


def test_a_palette_picture_with_a_clear_colour_is_laid_on_white(tmp_path):
    img = Image.new("P", (4, 4), 0)
    img.putpalette([*BLUE, *RED])
    img.save(tmp_path / "a.gif", transparency=0)
    assert as_pil(tmp_path / "a.gif").convert("RGB").getpixel((1, 1)) == MATTE


def test_half_clear_is_half_white():
    half = np.full((2, 2, 4), (0, 0, 0, 128), dtype="uint8")
    assert as_pil(half).getpixel((0, 0)) == (127, 127, 127)
    assert as_pil(Image.new("LA", (2, 2), (0, 128))).getpixel((0, 0)) == (127, 127, 127)


def test_sixteen_bit_grey_is_as_dark_in_any_file_and_can_have_a_clear_value(tmp_path):
    values = np.array([[250, 40000]], dtype="uint16")
    for name in ("a.png", "a.pgm", "a.tif"):
        Image.fromarray(values).save(tmp_path / name)
        assert list(np.asarray(as_pil(tmp_path / name)).ravel()) == [1, 156], name
    Image.fromarray(values).save(tmp_path / "clear.png", transparency=250)
    assert as_pil(tmp_path / "clear.png").convert("L").getpixel((0, 0)) == 255


@pytest.mark.parametrize("exif", [b"Exif\0\0garbage", b"\0" * 20, b"II", b"II*\0\x08"])
@pytest.mark.parametrize("name", ["a.png", "a.webp", "a.jpg"])
def test_a_picture_with_an_unreadable_exif_is_filmed_as_stored(tmp_path, name, exif):
    two_halves().save(tmp_path / name, exif=exif, dpi=(72, 72))
    assert as_pil(tmp_path / name).size == (W, H)


def test_an_ordinary_picture_is_left_alone():
    img = two_halves()
    assert as_pil(img) is img


def test_moviepy_is_imported_only_to_render():
    code = "import sys, burns, burns.moves, burns.render; sys.exit('moviepy' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code]).returncode == 0
