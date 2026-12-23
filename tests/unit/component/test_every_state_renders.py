"""Every registered state draws, as it stands and from its contours."""

import pytest

from svan2d.primitive.registry import get_all_registered_state_renderer_pairs
from svan2d.primitive.renderer.base_vertex import VertexRenderer
from svan2d.primitive.state.base_vertex import VertexState
from svan2d.velement import VElement
from svan2d.vscene import VScene

import svan2d.primitive.state  # noqa: F401  registers the states

# Bases a subclass gives its shape or paths, and a state that needs a font file
NOT_ALONE = {
    "VertexState",
    "PathVariantsState",
    "PathAndTextVariantsState",
    "TextPathState",
}


def _states():
    for state_class, _ in get_all_registered_state_renderer_pairs():
        name = state_class.__name__
        if state_class.__module__.startswith("svan2d.") and name not in NOT_ALONE:
            yield pytest.param(state_class, id=name)


def _svg(element):
    scene = VScene(width=200, height=200).add_element(element)
    return scene.to_svg(frame_time=0.0, log=False)


@pytest.mark.parametrize("state_class", _states())
def test_state_renders(state_class):
    state = state_class()
    _svg(VElement(state=state))
    if isinstance(state, VertexState):
        _svg(VElement(renderer=VertexRenderer(), state=state))
