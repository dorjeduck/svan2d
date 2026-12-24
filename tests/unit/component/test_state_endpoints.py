"""Lines and waves given by their two ends"""

import pytest

from svan2d import Color, Point2D, VElement, VScene
from svan2d.primitive.state.line import LineState
from svan2d.primitive.state.wave import WaveState

RED = Color("#ff0000")


def _svg(state) -> str:
    return VScene(width=100, height=100).add_element(VElement(state=state)).to_svg()


@pytest.mark.unit
class TestLineFromEndpoints:
    def test_a_color_is_enough_to_draw_it(self):
        svg = _svg(LineState.from_endpoints(0, 0, 10, 0, stroke_color=RED))
        assert 'stroke="rgb(255,0,0)"' in svg
        assert 'stroke-width="1"' in svg

    def test_it_lies_between_the_ends(self):
        line = LineState.from_endpoints(0, 0, 30, 40, stroke_width=3)
        assert line.length == 50
        assert line.pos == Point2D(15, 20)
        assert line.stroke_width == 3

    def test_it_becomes_another_line(self):
        start = LineState.from_endpoints(0, 0, 10, 0, stroke_color=RED)
        end = LineState(length=50, stroke_width=3, stroke_color=RED)
        scene = VScene(width=100, height=100).add_element(
            VElement().keystates([start, end])
        )
        assert 'stroke-width="2' in scene.to_svg(frame_time=0.5)


@pytest.mark.unit
def test_wave_from_endpoints_has_the_defaults_of_a_state():
    wave = WaveState.from_endpoints(0, 0, 30, 40, amplitude=5, frequency=2)
    assert (wave.length, wave.scale, wave.opacity) == (50, 1, 1)
