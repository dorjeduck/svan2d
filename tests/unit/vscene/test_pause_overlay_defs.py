"""A pause overlay brings the clips and masks its content refers to."""

import re

from svan2d.core import Color
from svan2d.primitive.state.circle import CircleState
from svan2d.primitive.state.square import SquareState
from svan2d.velement import VElement
from svan2d.vscene import VScene

RED = Color("red")


def _clipped():
    return VElement(
        state=SquareState(size=50, fill_color=RED, clip_state=CircleState(radius=20))
    )


def test_defs_of_a_scene_overlay():
    overlay = VScene(width=200, height=200).add_element(_clipped())
    for content in (overlay, _clipped()):
        scene = (
            VScene(width=200, height=200)
            .add_element(VElement(state=CircleState(radius=5, fill_color=RED)))
            .add_pause(at=0.5, fraction=0.4, overlay=content)
        )
        svg = scene.to_svg(frame_time=0.5, log=False)
        refs = set(re.findall(r"url\(#([^)]+)\)", svg))
        assert refs
        assert refs <= set(re.findall(r'id="([^"]+)"', svg))
