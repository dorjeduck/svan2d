"""What is shown where is worked out once, as data; SVG and Skia draw from it."""

import re

import pytest

from svan2d.core.color import Color
from svan2d.core.enums import Origin
from svan2d.core.point2d import Point2D
from svan2d.core.transform import Rotate, Scale, Translate
from svan2d.primitive.state.circle import CircleState
from svan2d.transition.scene import Iris
from svan2d.transition.scene.base import RenderContext
from svan2d.velement import VElement, VElementGroup
from svan2d.velement.velement_group import VElementGroupState
from svan2d.vscene import CameraState, VScene, VSceneComposite

pytestmark = pytest.mark.unit

CIRCLE = CircleState(radius=10, fill_color=Color("red"))


def _scene(*elements, width=100, height=100, **kwargs):
    return VScene(width=width, height=height, **kwargs).add_elements(list(elements))


def _z(z_index):
    return VElement(state=CircleState(radius=10, z_index=z_index))


def _brief(at):
    return VElement().keystate(CIRCLE, at=at)


class TestScene:
    def test_elements_in_drawing_order_without_those_that_dont_exist(self):
        top, first, second, gone = _z(5), _z(1), _z(1), _brief(0.2)
        frame = _scene(top, first, gone, second)._frame_at(0.5)
        assert [element for element, _ in frame.drawn] == [first, second, top]
        assert [state.z_index for _, state in frame.drawn] == [1, 1, 5]

    def test_time_is_reversed_and_eased(self):
        scene = _scene(timeline_easing=lambda t: t * t, reverse=True)
        assert scene._frame_at(0.4).time == pytest.approx(0.36)

    def test_overlay_at_its_own_time_only_while_the_pause_lasts(self):
        overlay = _z(0)
        scene = _scene().add_pause(at=0.5, fraction=0.4, overlay=overlay, fade=0.25)
        assert scene._frame_at(0.2).overlays == []
        (shown,) = scene._frame_at(0.35).overlays
        assert shown.overlay is overlay
        assert (shown.time, shown.opacity) == pytest.approx((0.125, 0.5))

    def test_size_and_background_in_output_pixels(self):
        scene = _scene(width=100, height=50, background=Color("blue"), background_opacity=0.5)
        frame = scene._frame_at(0.0, render_scale=2.0)
        assert (frame.width, frame.height) == (200, 100)
        background = frame.background
        assert (background.x, background.y) == (-100, -50)
        assert (background.width, background.height, background.opacity) == (200, 100, 0.5)
        assert _scene()._frame_at(0.0).background is None

    def test_camera_as_steps(self):
        camera = CameraState(scale=2.0, rotation=30, pos=Point2D(5, 6), pivot=Point2D(10, 20))
        scene = _scene().camera_keystate(camera, at=0.0)
        assert scene._frame_at(0.0).camera == (
            Translate(10, -20), Scale(2.0, 2.0), Rotate(-30), Translate(-10, 20),
            Translate(-5, 6),
        )

    def test_time_outside_the_timeline(self):
        for scene in (_scene(), VSceneComposite([_scene()])):
            with pytest.raises(ValueError, match="between 0.0 and 1.0"):
                scene._frame_at(1.1)


class TestGroup:
    """A child exists in a group when it exists in a scene."""

    @pytest.mark.parametrize("at", [0.0, 0.5])
    @pytest.mark.parametrize("t", [0.0, 0.25, 0.5, 1.0])
    @pytest.mark.parametrize("nested", [False, True])
    def test_child_with_one_keystate(self, at, t, nested):
        child = _brief(at)
        if nested:
            child = VElementGroup(elements=[_z(0)]).keystate(VElementGroupState(), at=at)
        group = VElementGroup(state=VElementGroupState(), elements=[child])

        shown = ["<circle" in _scene(e).to_svg(frame_time=t, log=False) for e in (child, group)]
        assert shown == [t == at] * 2


class TestComposite:
    @pytest.mark.parametrize("origin", [Origin.CENTER, Origin.TOP_LEFT])
    @pytest.mark.parametrize("direction", ["horizontal", "vertical", "overlay"])
    def test_scenes_stand_on_whole_output_pixels(self, origin, direction):
        scenes = [_scene(width=w, height=h) for w, h in ((33, 51), (47, 29), (101, 50))]
        frame = VSceneComposite(scenes, direction=direction, gap=2.5, origin=origin)._frame_at(
            0.0, render_scale=1.3
        )
        assert [placed.scene for placed in frame.scenes] == scenes
        for placed in frame.scenes:
            assert isinstance(placed.x, int) and isinstance(placed.y, int)

    def test_a_composite_in_a_composite_too(self):
        row = VSceneComposite([_scene(width=w, height=10) for w in (11, 10, 13)])
        svg = VSceneComposite([row, _scene(width=400)], direction="vertical").to_svg(log=False)
        moves = re.findall(r"translate\(([^,]+),([^)]+)\)", svg)
        assert len(moves) == 5
        assert all(float(n).is_integer() for move in moves for n in move)
        # Nothing is scaled around them, so output pixels are what they are in
        assert not re.search(r'transform="scale[^>]*>\s*<g transform="translate', svg)


class TestIris:
    @pytest.mark.parametrize("center", [None, (20, 10)])
    def test_the_circle_grows_with_the_picture(self, center):
        iris = Iris(center=center)
        once, twice = (
            iris._circle(0.5, RenderContext(width=100, height=60, render_scale=scale))
            for scale in (1.0, 2.0)
        )
        assert twice == pytest.approx([2 * value for value in once])
