"""The box around the ink of a line of text, compared to what Skia draws."""

import shutil

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("skia")
if shutil.which("fc-match") is None:
    pytest.skip("fontconfig not installed", allow_module_level=True)

from svan2d.converter.skia_svg_converter import SkiaSvgConverter
from svan2d.core import Color
from svan2d.font import text_box
from svan2d.primitive.state import TextState
from svan2d.velement import VElement
from svan2d.vscene import VScene

SIZE, SCALE = 300, 4


def _box(state):
    try:
        return text_box(
            state.text,
            state.font_family,
            state.font_size,
            letter_spacing=state.letter_spacing,
            font_weight=state.font_weight,
            text_anchor=state.text_anchor,
            dominant_baseline=state.dominant_baseline,
        )
    except RuntimeError as error:
        pytest.skip(str(error))


def _drawn_box(state):
    scene = VScene(width=SIZE, height=SIZE, background=Color.NONE)
    pixels = SkiaSvgConverter().frame_pixels(
        scene.add_element(VElement(state=state)), 0.0, SIZE * SCALE, SIZE * SCALE
    )
    image = np.frombuffer(pixels, np.uint8).reshape(SIZE * SCALE, SIZE * SCALE, 4)
    rows, columns = np.nonzero(image[..., 3] > 127)
    left, top = columns.min(), rows.min()
    right, bottom = columns.max() + 1, rows.max() + 1
    return tuple(edge / SCALE - SIZE / 2 for edge in (left, top, right, bottom))


@pytest.mark.unit
@pytest.mark.parametrize(
    "how",
    [
        {},
        {"text": "0.8"},
        {"text": "gypsy"},
        {"font_weight": "bold"},
        {"letter_spacing": 5},
        {"text_anchor": "start"},
        {"text_anchor": "end", "letter_spacing": 3},
        {"dominant_baseline": "alphabetic"},
        {"dominant_baseline": "hanging"},
    ],
)
def test_it_is_around_what_is_drawn(how):
    black = Color("#000000")
    state = TextState(**{"text": "svan2d", "font_size": 40, "fill_color": black} | how)
    assert _box(state) == pytest.approx(_drawn_box(state), abs=0.75)


@pytest.mark.unit
def test_there_is_none_around_nothing():
    assert _box(TextState(text="")) is None
    assert _box(TextState(text="  ")) is None
