"""Tests for svan2d.vscene.vscene module."""

from unittest.mock import MagicMock, patch

import pytest

from svan2d.core.color import Color
from svan2d.core.point2d import Point2D
from svan2d.primitive.state.circle import CircleState
from svan2d.velement import BaseVElement, VElement
from svan2d.vscene import VScene
from svan2d.vscene.camera_state import CameraState


@pytest.mark.unit
class TestVSceneCreation:
    """Tests for VScene initialization."""

    def test_create_with_defaults(self):
        scene = VScene()
        assert scene.width > 0
        assert scene.height > 0
        assert scene.elements == []

    def test_create_with_dimensions(self):
        scene = VScene(width=640, height=480)
        assert scene.width == 640
        assert scene.height == 480

    def test_create_with_background(self):
        scene = VScene(background=Color(255, 0, 0))
        assert scene.background == Color(255, 0, 0)

    def test_create_with_none_background_string(self):
        scene = VScene(background="none")
        assert scene.background is None

    def test_create_with_background_opacity(self):
        scene = VScene(background_opacity=0.5)
        assert scene.background_opacity == 0.5

    def test_create_with_origin_center(self):
        scene = VScene(origin="center")
        assert scene.origin == "center"

    def test_create_with_origin_top_left(self):
        scene = VScene(origin="top-left")
        assert scene.origin == "top-left"

    def test_create_with_transforms(self):
        scene = VScene(offset_x=10, offset_y=20, scale=2.0, rotation=45)
        assert scene.offset_x == 10
        assert scene.offset_y == 20
        assert scene.scale == 2.0
        assert scene.rotation == 45

    def test_invalid_dimensions_raises(self):
        with pytest.raises(ValueError):
            VScene(width=-100, height=100)

    def test_invalid_opacity_raises(self):
        with pytest.raises(ValueError):
            VScene(background_opacity=1.5)


@pytest.mark.unit
class TestVSceneElementManagement:
    """Tests for element management methods."""

    def test_add_element(self):
        scene = VScene()
        mock_element = MagicMock(spec=BaseVElement)
        scene = scene.add_element(mock_element)
        assert len(scene.elements) == 1
        assert scene.elements[0] is mock_element

    def test_add_elements(self):
        scene = VScene()
        elements = [MagicMock(spec=BaseVElement), MagicMock(spec=BaseVElement), MagicMock(spec=BaseVElement)]
        scene = scene.add_elements(elements)
        assert len(scene.elements) == 3

    def test_remove_element(self):
        scene = VScene()
        element = MagicMock(spec=BaseVElement)
        scene = scene.add_element(element)
        scene = scene.remove_element(element)
        assert len(scene.elements) == 0

    def test_remove_element_not_found(self):
        scene = VScene()
        element = MagicMock(spec=BaseVElement)
        with pytest.raises(ValueError, match="Element not found"):
            scene.remove_element(element)

    def test_clear_elements(self):
        scene = VScene()
        scene = scene.add_elements([MagicMock(spec=BaseVElement), MagicMock(spec=BaseVElement)])
        scene = scene.clear_elements()
        assert len(scene.elements) == 0

    def test_element_count(self):
        scene = VScene()
        scene = scene.add_elements([MagicMock(spec=BaseVElement), MagicMock(spec=BaseVElement)])
        assert scene.element_count() == 2

    def test_animatable_element_count(self):
        scene = VScene()
        animatable = MagicMock(spec=BaseVElement)
        animatable.is_animatable.return_value = True
        static = MagicMock(spec=BaseVElement)
        static.is_animatable.return_value = False
        scene = scene.add_elements([animatable, static])
        assert scene.animatable_element_count() == 1


@pytest.mark.unit
class TestVSceneProperties:
    """Tests for VScene property accessors."""

    def test_dimensions_property(self):
        scene = VScene(width=800, height=600)
        assert scene.dimensions == (800, 600)

    def test_aspect_ratio_property(self):
        scene = VScene(width=800, height=400)
        assert scene.aspect_ratio == 2.0


@pytest.mark.unit
class TestVSceneRendering:
    """Tests for VScene rendering methods."""

    def test_to_drawing_returns_drawing(self):
        scene = VScene(width=100, height=100)
        drawing = scene.to_drawing(frame_time=0.0)
        assert drawing is not None

    def test_to_drawing_with_background(self):
        scene = VScene(width=100, height=100, background=Color(255, 0, 0))
        drawing = scene.to_drawing(frame_time=0.0)
        assert drawing is not None

    def test_to_drawing_invalid_frame_time_raises(self):
        scene = VScene()
        with pytest.raises(ValueError):
            scene.to_drawing(frame_time=-0.5)
        with pytest.raises(ValueError):
            scene.to_drawing(frame_time=1.5)

    def test_to_svg_returns_string(self):
        scene = VScene(width=100, height=100)
        svg = scene.to_svg(frame_time=0.0)
        assert isinstance(svg, str)
        assert "<svg" in svg

    def test_to_svg_with_elements(self):
        scene = VScene(width=100, height=100)
        element = MagicMock(spec=BaseVElement)
        element.get_frame.return_value = MagicMock(z_index=0)
        element.render_state.return_value = None
        scene = scene.add_element(element)
        svg = scene.to_svg(frame_time=0.5)
        assert isinstance(svg, str)
        element.get_frame.assert_called()

    def test_to_drawing_with_render_scale(self):
        scene = VScene(width=100, height=100)
        drawing = scene.to_drawing(frame_time=0.0, render_scale=2.0)
        assert drawing is not None


@pytest.mark.unit
class TestVSceneCameraAnimation:
    """Tests for camera animation methods."""

    def test_camera_keystate(self):
        scene = VScene()
        state = CameraState(scale=1.0)
        result = scene.camera_keystate(state, at=0.0)
        assert isinstance(result, VScene)  # Returns new VScene
        assert len(result._camera_keystates) == 1

    def test_camera_transition_without_keystate_raises(self):
        scene = VScene()
        with pytest.raises(ValueError):
            scene.camera_transition()

    def test_animate_camera_creates_keystates(self):
        scene = VScene()
        scene = scene.animate_camera(scale=(1.0, 2.0))
        assert len(scene._camera_keystates) == 2

    def test_animate_camera_with_offset(self):
        scene = VScene()
        scene = scene.animate_camera(offset=(Point2D(0, 0), Point2D(100, 100)))
        assert len(scene._camera_keystates) == 2

    def test_animate_camera_with_rotation(self):
        scene = VScene()
        scene = scene.animate_camera(rotation=(0, 360))
        assert len(scene._camera_keystates) == 2

    def test_get_camera_state_no_keystates(self):
        scene = VScene(scale=2.0, offset_x=10, offset_y=20, rotation=45)
        state = scene._get_camera_state_at_time(0.5)
        assert state.scale == 2.0
        assert state.pos.x == 10
        assert state.pos.y == 20

    def test_get_camera_state_with_keystates(self):
        scene = VScene()
        scene = scene.animate_camera(scale=(1.0, 2.0))
        state = scene._get_camera_state_at_time(0.5)
        assert 1.0 <= state.scale <= 2.0


@pytest.mark.unit
class TestVSceneTimelineEasing:
    """Tests for timeline easing."""

    def test_timeline_easing_applied(self):
        def ease_half(t):
            return t * 0.5  # Compress timeline

        scene = VScene(timeline_easing=ease_half)
        element = MagicMock(spec=BaseVElement)
        element.get_frame.return_value = MagicMock(z_index=0)
        element.render_state.return_value = None
        scene = scene.add_element(element)

        # At frame_time=1.0, with easing, should call get_frame with 0.5
        scene.to_drawing(frame_time=1.0)
        element.get_frame.assert_called()


def _reasons_against_skia(scene):
    pytest.importorskip("skia")
    from svan2d.skia.support import check_scene

    return check_scene(scene)


@pytest.mark.unit
class TestVSceneAnimationTimeRange:
    """Tests for animation time range calculation."""

    def test_empty_scene_time_range(self):
        scene = VScene()
        min_t, max_t = scene.get_animation_time_range()
        assert min_t == 0.0
        assert max_t == 1.0

    def test_scene_with_keystates_time_range(self):
        element = (
            VElement().keystate(CircleState(), at=0.2).keystate(CircleState(), at=0.8)
        )
        scene = VScene().add_element(element)

        min_t, max_t = scene.get_animation_time_range()
        assert min_t == 0.2
        assert max_t == 0.8

    def test_an_element_without_keystates_is_left_out(self):
        class Still(BaseVElement):
            """An element of one's own, with no more than the base class asks for."""

            def render(self):
                return None

            def render_at_frame_time(self, t, drawing=None):
                return None

            def render_state(self, state, drawing=None, *, t):
                return None

            def is_animatable(self):
                return False

            def get_frame(self, t):
                return CircleState()

        scene = VScene().add_element(Still())
        assert scene.get_animation_time_range() == (0.0, 1.0)
        assert _reasons_against_skia(scene) == []


@pytest.mark.unit
class TestVSceneRepr:
    """Tests for VScene string representation."""

    def test_repr(self):
        scene = VScene(width=800, height=600)
        repr_str = repr(scene)
        assert "VScene" in repr_str
        assert "800" in repr_str
        assert "600" in repr_str


@pytest.mark.unit
class TestVSceneClipping:
    """Scene-level clip and mask are built as an element's are."""

    def _svg(self, **kwargs) -> str:
        from svan2d.primitive.state.circle import CircleState
        from svan2d.primitive.state.rectangle import RectangleState
        from svan2d.velement import VElement

        shape = CircleState(radius=60, pos=Point2D(20, 30), rotation=10)
        scene = VScene(width=200, height=200, **{k: shape for k in kwargs})
        scene = scene.add_element(VElement(state=RectangleState(width=100, height=100)))
        return scene.to_svg(log=False)

    def test_offset_clip_shape_sits_directly_in_clip_path(self):
        # A <g> is not allowed inside <clipPath>; renderers drop it and the
        # whole scene is clipped away.
        svg = self._svg(clip_state=True)
        clip = svg[svg.index("<clipPath"):svg.index("</clipPath>")]
        assert "<g" not in clip
        assert 'transform="translate(20,-30) rotate(-10)"' in clip

    def test_mask_shape_uses_element_placement(self):
        svg = self._svg(mask_state=True)
        mask = svg[svg.index("<mask"):svg.index("</mask>")]
        assert 'transform="translate(20,-30) rotate(-10)"' in mask

    def test_clip_scales_with_the_output(self):
        from svan2d.primitive.state.circle import CircleState

        scene = VScene(width=200, height=200, clip_state=CircleState(radius=60))
        svg = scene.to_svg(render_scale=2.0, log=False)
        body = svg[svg.index("</defs>"):]
        assert body.index('transform="scale(2.0)"') < body.index("clip-path=")


@pytest.mark.unit
class TestVSceneOutputScale:
    """The output scale wraps the scene; the camera stays in scene units."""

    def test_pivot_camera_is_the_same_at_every_output_scale(self):
        camera = CameraState(scale=1.4, pos=Point2D(15, -10), rotation=20, pivot=Point2D(40, 30))
        scene = VScene(width=200, height=200).camera_keystate(camera, at=0.0)
        at_one = scene.to_svg(render_scale=1.0, log=False)
        camera_transform = at_one[at_one.index("<g transform="):].split(">")[0]
        at_two = scene.to_svg(render_scale=2.0, log=False)
        assert '<g transform="scale(2.0)">' in at_two
        assert camera_transform in at_two
