"""PointState: nothing to see by itself, a point to morph into."""

from svan2d.core import Color
from svan2d.core.point2d import Point2D
from svan2d.primitive.state.circle import CircleState
from svan2d.primitive.state.point import PointState
from svan2d.velement import VElement
from svan2d.vscene import VScene


def test_a_circle_shrinks_into_a_point():
    circle = CircleState(radius=50, fill_color=Color("red"))
    point = PointState(pos=Point2D(100, 0))
    scene = VScene(width=300, height=200).add_element(
        VElement().keystates([circle, point])
    )
    assert "<circle" in scene.to_svg(frame_time=0.0, log=False)
    assert "<path" in scene.to_svg(frame_time=0.5, log=False)
    end = scene.to_svg(frame_time=1.0, log=False)
    assert "<path" not in end and "<circle" not in end
