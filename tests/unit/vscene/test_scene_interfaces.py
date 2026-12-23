"""What a scene and an element are, and that nothing else gets into a picture."""

import logging
from dataclasses import replace

import drawsvg as dw
import pytest

from svan2d.core.color import Color
from svan2d.core.enums import Origin
from svan2d.core.point2d import Point2D
from svan2d.primitive.renderer.circle import CircleRenderer
from svan2d.primitive.state.circle import CircleState
from svan2d.transition.pause import PauseDescriptor
from svan2d.transition.scene import Fade
from svan2d.velement import (
    BaseVElement,
    VElement,
    VElementGroup,
    VElementGroupState,
)
from svan2d.vscene import BaseVScene, VScene, VSceneComposite, VSceneSequence

pytestmark = pytest.mark.unit

DOT = CircleState(radius=5)


class OwnElement(BaseVElement):
    """An element with no more than the base class asks for: a dot at x = 100 t."""

    def render(self):
        return self.render_at_frame_time(0.0)

    def render_at_frame_time(self, t, drawing=None):
        return self.render_state(self.get_frame(t), drawing, t=t)

    def render_state(self, state, drawing=None, *, t):
        return CircleRenderer().render(state, drawing=drawing)

    def is_animatable(self):
        return True

    def get_frame(self, t):
        return replace(DOT, pos=Point2D(100 * t, 0))


class OwnScene(BaseVScene):
    """A scene with no more than the base class asks for: a rectangle."""

    width = 100
    height = 50
    origin = Origin.CENTER
    background = None

    def to_drawing(
        self, frame_time=0.0, render_scale=1.0, width=None, height=None, session=None
    ):
        drawing = dw.Drawing(
            width or self.width * render_scale,
            height or self.height * render_scale,
            origin="center",
        )
        drawing.append(dw.Rectangle(0, 0, 100 * frame_time, 7))
        return drawing


def _scene() -> VScene:
    return VScene(width=100, height=50, background=Color("#102030")).add_element(
        VElement(state=DOT)
    )


SCENES = {
    "scene": _scene,
    "composite": lambda: VSceneComposite([_scene(), _scene()]),
    "sequence": lambda: VSceneSequence().scene(_scene()),
    "own": OwnScene,
}

NOT_ELEMENTS = {
    "scene": _scene,
    "composite": SCENES["composite"],
    "state": lambda: DOT,
    "class": lambda: VElement,
    "text": lambda: "circle",
    "none": lambda: None,
}

NOT_SCENES = {
    "element": lambda: VElement(state=DOT),
    "group": VElementGroup,
    "state": lambda: DOT,
    "class": lambda: VScene,
    "text": lambda: "scene",
    "none": lambda: None,
}


class TestScenes:
    @pytest.mark.parametrize("kind", SCENES)
    def test_every_scene_offers_the_same(self, kind):
        scene = SCENES[kind]()
        assert isinstance(scene, BaseVScene)
        assert scene.width > 0 and scene.height > 0
        assert Origin(scene.origin) is Origin.CENTER
        assert scene.background is None or isinstance(scene.background, Color)
        assert isinstance(scene.to_drawing(frame_time=0.5), dw.Drawing)
        assert scene.to_svg(frame_time=0.5, log=False).startswith("<?xml")

    @pytest.mark.parametrize("missing", ["width", "height", "origin", "background"])
    def test_a_scene_class_has_to_be_complete(self, missing):
        parts = {
            name: value
            for name, value in vars(OwnScene).items()
            if name not in (missing, "__dict__", "__weakref__", "_abc_impl")
        }
        incomplete = type("Incomplete", (BaseVScene,), parts)
        with pytest.raises(TypeError, match=missing):
            incomplete()

    @pytest.mark.parametrize("kind", SCENES)
    @pytest.mark.parametrize("log", [True, False])
    def test_to_svg_saves_and_logs_the_file(self, kind, log, tmp_path, monkeypatch):
        messages = []
        monkeypatch.setattr(
            logging.getLogger("svan2d"), "info", lambda message: messages.append(message)
        )
        target = tmp_path / "picture.svg"
        SCENES[kind]().to_svg(filename=str(target), log=log)
        assert "<svg" in target.read_text()
        assert messages == ([f'SVG exported to "{target}"'] if log else [])

    @pytest.mark.parametrize("outer", ["composite", "sequence", "fade", "overlay"])
    def test_a_scene_of_ones_own_is_drawn_wherever_a_scene_can_be(self, outer):
        own = OwnScene()
        scene = {
            "composite": lambda: VSceneComposite([own, _scene()]),
            "sequence": lambda: VSceneSequence().scene(own),
            "fade": lambda: VSceneSequence()
            .scene(own)
            .transition(Fade(duration=0.5))
            .scene(own),
            "overlay": lambda: _scene().add_pause(at=0.5, fraction=0.5, overlay=own),
        }[outer]()
        assert 'height="7"' in scene.to_svg(frame_time=0.5, log=False)

    def test_skia_names_a_scene_it_cannot_draw(self):
        pytest.importorskip("skia")
        from svan2d.skia.support import check_scene

        reasons = check_scene(VSceneComposite([_scene(), OwnScene()]))
        assert reasons == ["no Skia version of scene OwnScene"]


class TestElements:
    def test_an_element_class_has_to_be_complete(self):
        parts = {
            name: value
            for name, value in vars(OwnElement).items()
            if name not in ("render_state", "__dict__", "__weakref__", "_abc_impl")
        }
        incomplete = type("Incomplete", (BaseVElement,), parts)
        with pytest.raises(TypeError, match="render_state"):
            incomplete()

    @pytest.mark.parametrize("outer", ["scene", "group", "overlay"])
    def test_an_element_of_ones_own_is_drawn_wherever_an_element_can_be(self, outer):
        own = OwnElement()
        still = VElementGroupState()
        scene = VScene(width=100, height=100)
        scene = {
            "scene": lambda: scene.add_element(own),
            "group": lambda: scene.add_element(
                VElementGroup(elements=[own]).keystates([still, still])
            ),
            "overlay": lambda: scene.add_pause(at=0.5, fraction=0.5, overlay=own),
        }[outer]()
        assert "translate(50.0," in scene.to_svg(frame_time=0.5, log=False)

    @pytest.mark.parametrize("cls", [VElement, VElementGroup])
    def test_every_element_is_drawn_from_its_state_the_same_way(self, cls):
        element = cls().keystate(DOT if cls is VElement else VElementGroupState())
        state = element.get_frame(0.5)
        assert element.render_state(state, None, t=0.5) is not None

    def test_a_velement_needs_no_time_to_be_drawn(self):
        assert VElement(state=DOT).render_state(DOT) is not None


class TestWhatDoesNotBelong:
    """An error where it is handed in, not a picture without it."""

    @pytest.mark.parametrize("kind", NOT_ELEMENTS)
    @pytest.mark.parametrize(
        "hand_in",
        [
            lambda it: VScene().add_element(it),
            lambda it: VScene().add_elements([VElement(state=DOT), it]),
            lambda it: VElementGroup(elements=[it]),
            lambda it: VElementGroup().add_element(it),
            lambda it: VElementGroup().add_elements([VElement(state=DOT), it]),
        ],
        ids=["add_element", "add_elements", "group", "group.add", "group.adds"],
    )
    def test_among_elements(self, kind, hand_in):
        wrong = NOT_ELEMENTS[kind]()
        named = "the class VElement" if kind == "class" else type(wrong).__name__
        with pytest.raises(TypeError, match=f"VElement or VElementGroup.*{named}"):
            hand_in(wrong)

    @pytest.mark.parametrize("kind", NOT_SCENES)
    @pytest.mark.parametrize(
        "hand_in",
        [
            lambda it: VSceneComposite([_scene(), it]),
            lambda it: VSceneSequence().scene(it),
        ],
        ids=["composite", "sequence"],
    )
    def test_among_scenes(self, kind, hand_in):
        wrong = NOT_SCENES[kind]()
        named = "the class VScene" if kind == "class" else type(wrong).__name__
        with pytest.raises(TypeError, match=f"VScene, VSceneComposite.*{named}"):
            hand_in(wrong)

    @pytest.mark.parametrize("wrong", [DOT, "text", VElement, 3])
    def test_as_a_pause_overlay(self, wrong):
        with pytest.raises(TypeError, match="overlay"):
            VScene().add_pause(at=0.5, fraction=0.5, overlay=wrong)
        with pytest.raises(TypeError, match="overlay"):
            PauseDescriptor(at=0.5, fraction=0.5, overlay=wrong)

    @pytest.mark.parametrize("kind", SCENES)
    def test_every_scene_can_be_a_pause_overlay(self, kind):
        scene = VScene().add_pause(at=0.5, fraction=0.5, overlay=SCENES[kind]())
        assert len(scene._pauses) == 1
