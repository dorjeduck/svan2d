"""Skia draws a state only with the counterpart of the SVG renderer in use."""

from dataclasses import dataclass

import pytest

pytest.importorskip("skia")

import drawsvg as dw
import numpy as np
from PIL import Image

import svan2d.primitive.state  # noqa: F401  registers the states
from svan2d.converter.resvg_svg_converter import ResvgSvgConverter
from svan2d.converter.skia_svg_converter import SkiaSvgConverter
from svan2d.core.color import Color
from svan2d.primitive.registry import (
    SKIA_UNSUPPORTED,
    get_all_registered_state_renderer_pairs,
    get_skia_renderer_class_for_state,
    get_skia_renderer_for_state,
    renderer,
    skia_renderer,
)
from svan2d.primitive.renderer.base_vertex import VertexRenderer
from svan2d.primitive.renderer.circle import CircleRenderer
from svan2d.primitive.renderer.path import PathRenderer
from svan2d.primitive.renderer.skia import (
    CircleSkiaRenderer,
    PathSkiaRenderer,
    VertexSkiaRenderer,
)
from svan2d.primitive.state.circle import CircleState
from svan2d.primitive.state.path import PathState
from svan2d.primitive.state.perforated import PerforatedCircleState, PerforatedStarState
from svan2d.primitive.state.state_collection import StateCollectionState
from svan2d.skia import SkiaRenderer, SkiaUnsupported, check_scene
from svan2d.velement import VElement, VElementGroup, VElementGroupState
from svan2d.vscene import VScene

WHITE = Color("#ffffff")

# Bases whose subclasses bring the paths, and a Skia renderer with them
NEED_THEIR_OWN = {"PathVariantsState", "PathAndTextVariantsState"}
# A base without contours of its own, and a state that needs a font file
NOT_ALONE = {"VertexState", "TextPathState"}


class BarRenderer(CircleRenderer):
    """Draws a bar, whatever the circle says."""

    def _render_core(self, state, drawing=None):
        return dw.Rectangle(-40, -5, 80, 10, fill="#ffffff")


class BarSkiaRenderer(SkiaRenderer):
    def draw_core(self, canvas, state, ctx):
        import skia

        canvas.drawRect(skia.Rect.MakeXYWH(-40, -5, 80, 10), skia.Paint(Color=skia.ColorWHITE))


@dataclass(frozen=True)
class PlainSubclass(CircleState):
    pass


@renderer(BarRenderer)
@dataclass(frozen=True)
class SvgOnlyState(CircleState):
    pass


@dataclass(frozen=True)
class SvgOnlyByMethodState(CircleState):
    def get_renderer_class(self):
        return BarRenderer


@skia_renderer(f"{__name__}:BarSkiaRenderer")
@renderer(BarRenderer)
@dataclass(frozen=True)
class BothState(CircleState):
    pass


@dataclass(frozen=True)
class BothSubclass(BothState):
    pass


@renderer(PathRenderer)
@dataclass(frozen=True)
class SameRendererState(PathState):
    """Names the renderer its parent class has as well."""


@dataclass(frozen=True)
class SkiaByMethodState(CircleState):
    def get_skia_renderer_class(self):
        return BarSkiaRenderer


@renderer(BarRenderer)
@dataclass(frozen=True)
class SvgOnlyBelowSkiaByMethodState(SkiaByMethodState):
    pass


@dataclass(frozen=True)
class DeclinedState(CircleState):
    def get_skia_renderer_class(self):
        return SKIA_UNSUPPORTED


def _scene(*elements):
    scene = VScene(width=120, height=120, background=Color("#000000"))
    for element in elements:
        scene = scene.add_element(element)
    return scene


def _pixels(converter, scene, tmp_path):
    path = tmp_path / f"{converter.__name__}.png"
    result = converter()._convert_to_png(scene, str(path), 0.0, 120, 120)
    assert result["success"], result
    return np.asarray(Image.open(path).convert("RGB")).astype(int)


def _assert_same_picture(scene, tmp_path):
    got = _pixels(SkiaSvgConverter, scene, tmp_path)
    want = _pixels(ResvgSvgConverter, scene, tmp_path)
    assert (want > 200).any()
    assert (np.abs(got - want).max(axis=2) > 60).mean() < 0.01


@pytest.mark.unit
@pytest.mark.parametrize(
    "state, expected",
    [
        (CircleState(), CircleSkiaRenderer),
        (PlainSubclass(), CircleSkiaRenderer),
        (SvgOnlyState(), None),
        (SvgOnlyByMethodState(), None),
        (BothState(), BarSkiaRenderer),
        (BothSubclass(), BarSkiaRenderer),
        (SameRendererState(data="M 0 0 L 10 0"), PathSkiaRenderer),
        (SkiaByMethodState(), BarSkiaRenderer),
        (SvgOnlyBelowSkiaByMethodState(), None),
        (DeclinedState(), None),
        (PerforatedCircleState(), VertexSkiaRenderer),
        (PerforatedStarState(), VertexSkiaRenderer),
    ],
    ids=lambda v: getattr(v, "__name__", type(v).__name__),
)
def test_skia_renderer_class(state, expected):
    assert get_skia_renderer_class_for_state(state) is expected


@pytest.mark.unit
@pytest.mark.parametrize(
    "state, own, expected",
    [
        (CircleState(), CircleRenderer(), CircleSkiaRenderer),
        (CircleState(), VertexRenderer(), VertexSkiaRenderer),
        (PerforatedStarState(), VertexRenderer(), VertexSkiaRenderer),
        (CircleState(), BarRenderer(), None),
        # The element's renderer counts, not the one its state has
        (SvgOnlyState(), CircleRenderer(), CircleSkiaRenderer),
        (BothState(), CircleRenderer(), CircleSkiaRenderer),
    ],
)
def test_skia_renderer_class_with_the_elements_own_svg_renderer(state, own, expected):
    assert get_skia_renderer_class_for_state(state, own) is expected
    instance = get_skia_renderer_for_state(state, own)
    assert (instance is None) if expected is None else (type(instance) is expected)


def _builtin_states():
    for state_class, _ in get_all_registered_state_renderer_pairs():
        name = state_class.__name__
        if state_class.__module__.startswith("svan2d.") and name not in NEED_THEIR_OWN | NOT_ALONE:
            yield pytest.param(state_class, id=name)


@pytest.mark.unit
@pytest.mark.parametrize("state_class", _builtin_states())
def test_every_builtin_state_has_a_skia_renderer(state_class):
    assert get_skia_renderer_class_for_state(state_class()) is not None


SVG_ONLY = {
    "decorator": VElement(state=SvgOnlyState(radius=20)),
    "method": VElement(state=SvgOnlyByMethodState(radius=20)),
    "element": VElement(renderer=BarRenderer(), state=CircleState(radius=20)),
    "in a group": VElementGroup(
        state=VElementGroupState(), elements=[VElement(state=SvgOnlyState(radius=20))]
    ),
    "in a collection": VElement(
        state=StateCollectionState(states=[SvgOnlyState(radius=20)])
    ),
    "clip": VElement(state=CircleState(radius=20)).clip(
        VElement(state=SvgOnlyState(radius=20))
    ),
    "mask": VElement(state=CircleState(radius=20)).mask(
        VElement(state=SvgOnlyState(radius=20))
    ),
}


@pytest.mark.unit
@pytest.mark.parametrize("name", SVG_ONLY)
def test_check_scene_names_the_state_and_its_svg_renderer(name):
    reasons = check_scene(_scene(SVG_ONLY[name]))
    assert len(reasons) == 1
    assert "no Skia renderer" in reasons[0]
    assert "State" in reasons[0] and "BarRenderer" in reasons[0]


@pytest.mark.integration
def test_the_converter_stops_instead_of_drawing_the_parents_shape(tmp_path):
    path = tmp_path / "x.png"
    with pytest.raises(SkiaUnsupported, match="SvgOnlyState.*BarRenderer"):
        SkiaSvgConverter()._convert_to_png(
            _scene(SVG_ONLY["decorator"]), str(path), 0.0, 120, 120
        )
    assert not path.exists()


@pytest.mark.integration
@pytest.mark.parametrize(
    "element",
    [
        VElement(state=PlainSubclass(radius=30, fill_color=WHITE)),
        VElement(state=BothState(radius=30)),
        VElement(renderer=VertexRenderer(), state=CircleState(radius=30, fill_color=WHITE)),
        # Drawn as the element says, not as its state would be
        VElement(renderer=CircleRenderer(), state=BothState(radius=30, fill_color=WHITE)),
        # An element that brings both renderers
        VElement(renderer=BarRenderer(), state=CircleState(radius=30)).skia_renderer(
            BarSkiaRenderer()
        ),
    ],
    ids=[
        "subclass",
        "both on the state",
        "from contours",
        "SVG renderer on the element",
        "both on the element",
    ],
)
def test_same_picture_as_svg(element, tmp_path):
    scene = _scene(element)
    assert check_scene(scene) == []
    _assert_same_picture(scene, tmp_path)
