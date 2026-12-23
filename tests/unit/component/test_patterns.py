"""Every pattern fills a shape with what its parameters say, seen through resvg."""

import pytest

np = pytest.importorskip("numpy")
skia = pytest.importorskip("skia")
pytest.importorskip("resvg_py")

from svan2d.converter.resvg_svg_converter import ResvgSvgConverter
from svan2d.core import Color
from svan2d.core.point2d import Point2D
from svan2d.primitive import CircleRenderer
from svan2d.primitive.effect.pattern import (
    CheckerboardPattern,
    CustomPattern,
    DotsPattern,
    GridPattern,
    StripesPattern,
)
from svan2d.primitive.state.circle import CircleState
from svan2d.primitive.state.rectangle import RectangleState
from svan2d.velement import VElement
from svan2d.vscene import VScene

SIZE = 160
RED, BLUE = Color("#ff0000"), Color("#0000ff")


def _pixels(pattern, tmp_path):
    """A square of SIZE filled with the pattern: H x W x RGBA."""
    scene = VScene(width=SIZE, height=SIZE).add_element(
        VElement(state=RectangleState(width=SIZE, height=SIZE, fill_pattern=pattern))
    )
    out = str(tmp_path / "pattern.png")
    result = ResvgSvgConverter()._convert_to_png(scene, out, 0.0, SIZE, SIZE)
    assert result["success"], result
    return skia.Image.open(out).toarray(colorType=skia.kRGBA_8888_ColorType)


def _share(pixels, color):
    """How much of the picture is mostly this color."""
    return (np.abs(pixels[:, :, :3].astype(int) - color.to_tuple()).max(axis=2) < 100).mean()


def _runs_along(pixels, axis):
    """True if the picture doesn't change along the axis (0 down, 1 across)."""
    return np.ptp(pixels.astype(int), axis=axis).max() < 10


def test_checkerboard(tmp_path):
    pixels = _pixels(CheckerboardPattern(square_size=20, color1=RED, color2=BLUE), tmp_path)
    assert _share(pixels, RED) == pytest.approx(0.5, abs=0.02)
    assert _share(pixels, BLUE) == pytest.approx(0.5, abs=0.02)
    assert not _runs_along(pixels, 0) and not _runs_along(pixels, 1)


def test_dots(tmp_path):
    pixels = _pixels(
        DotsPattern(spacing=40, dot_radius=10, dot_color=RED, background=BLUE), tmp_path
    )
    dots = np.pi * 10**2 / 40**2
    assert _share(pixels, RED) == pytest.approx(dots, abs=0.03)
    assert _share(pixels, BLUE) == pytest.approx(1 - dots, abs=0.03)


def test_dots_without_background_are_see_through(tmp_path):
    pixels = _pixels(DotsPattern(spacing=40, dot_radius=10, dot_color=RED), tmp_path)
    assert (pixels[:, :, 3] == 0).mean() == pytest.approx(1 - np.pi / 16, abs=0.03)


def test_grid(tmp_path):
    pixels = _pixels(
        GridPattern(spacing=40, line_width=8, line_color=RED, background=BLUE), tmp_path
    )
    lines = 1 - (32 / 40) ** 2
    assert _share(pixels, RED) == pytest.approx(lines, abs=0.03)
    assert _share(pixels, BLUE) == pytest.approx(1 - lines, abs=0.03)


@pytest.mark.parametrize("angle", [0, 30, 45, 90])
def test_stripes(tmp_path, angle):
    pixels = _pixels(
        StripesPattern(stripe_width=20, color1=RED, color2=BLUE, angle=angle), tmp_path
    )
    assert _share(pixels, RED) == pytest.approx(0.5, abs=0.07)
    assert _share(pixels, BLUE) == pytest.approx(0.5, abs=0.07)
    # 0 = horizontal, 90 = vertical
    assert _runs_along(pixels, 1) == (angle == 0)
    assert _runs_along(pixels, 0) == (angle == 90)


def test_stripes_lean_counter_clockwise(tmp_path):
    # At 45 degrees a stripe runs up to the right, as rotation does everywhere
    pixels = _pixels(
        StripesPattern(stripe_width=20, color1=RED, color2=BLUE, angle=45), tmp_path
    ).astype(int)
    up_right = np.abs(pixels[10:, :-10] - pixels[:-10, 10:]).mean()
    down_right = np.abs(pixels[:-10, :-10] - pixels[10:, 10:]).mean()
    assert up_right < down_right / 5


def test_custom_content_is_placed_from_the_tiles_lower_left(tmp_path):
    dot = CircleState(pos=Point2D(10, 30), radius=8, fill_color=RED)
    pixels = _pixels(
        CustomPattern(width=40, height=40, content=((dot, CircleRenderer()),)), tmp_path
    )
    # The scene's origin is a tile corner: 10 right of it and 30 up
    assert tuple(pixels[SIZE // 2 - 30, SIZE // 2 + 10]) == (255, 0, 0, 255)
    assert _share(pixels, RED) == pytest.approx(np.pi * 8**2 / 40**2, abs=0.03)
