"""The examples in the docstrings of the perforated shapes run."""

import inspect
import textwrap

import pytest

import svan2d
from svan2d.primitive.state import perforated
from svan2d.primitive.state.perforated import PerforatedVertexState
from svan2d.velement import VElement
from svan2d.vscene import VScene

pytestmark = pytest.mark.unit

STATES = [
    getattr(perforated, name)
    for name in perforated.__all__
    if issubclass(getattr(perforated, name), PerforatedVertexState)
]


@pytest.mark.parametrize("state_class", STATES, ids=lambda cls: cls.__name__)
def test_example_runs(state_class):
    example = textwrap.dedent(inspect.getdoc(state_class).split("Example:\n")[1])
    names = {**vars(svan2d), **vars(perforated)}
    state = eval(example.strip(), names)

    assert isinstance(state, state_class)
    assert state.holes
    element = VElement(state=state)
    assert "<path" in VScene().add_element(element).to_svg(frame_time=0, log=False)
