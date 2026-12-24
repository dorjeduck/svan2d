"""Every perforated shape can be imported from the same places."""

import importlib
import pkgutil

import pytest

import svan2d
from svan2d.primitive.state import perforated
from svan2d.primitive.state.perforated.base import PerforatedVertexState

pytestmark = pytest.mark.unit

for module in pkgutil.iter_modules(perforated.__path__, perforated.__name__ + "."):
    importlib.import_module(module.name)

SHAPES = [
    cls
    for cls in PerforatedVertexState.__subclasses__()
    if cls.__module__.startswith(perforated.__name__)
]


def test_the_square_is_among_them():
    assert "PerforatedSquareState" in [cls.__name__ for cls in SHAPES]


@pytest.mark.parametrize("shape", SHAPES, ids=lambda cls: cls.__name__)
@pytest.mark.parametrize(
    "package",
    [svan2d, svan2d.primitive, svan2d.primitive.state, perforated],
    ids=lambda package: package.__name__,
)
def test_is_exported(package, shape):
    assert getattr(package, shape.__name__, None) is shape
    assert shape.__name__ in package.__all__
