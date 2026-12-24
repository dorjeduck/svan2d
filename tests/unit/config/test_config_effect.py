"""What the settings do, and that states no longer ask for them"""

from dataclasses import replace

import pytest

from svan2d.config import ConfigKey, get_config, reset_config
from svan2d.core import Point2D
from svan2d.primitive.state import (
    CircleState,
    PerforatedCircleState,
    PerforatedSquareState,
    TextState,
)
from svan2d.primitive.state.perforated import Circle
from svan2d.transition.align_vertices import (
    _get_mapper_from_config,
    get_aligned_vertices,
)
from svan2d.transition.mapping import (
    ClusteringMapper,
    GreedyMapper,
    HungarianMapper,
    SimpleMapper,
)
from svan2d.transition.vertex_alignment import (
    AngularAligner,
    EuclideanAligner,
    get_aligner,
)

pytestmark = pytest.mark.unit


@pytest.fixture
def config():
    reset_config()
    yield get_config()
    reset_config()


@pytest.mark.parametrize(
    "name, mapper",
    [
        ("clustering", ClusteringMapper),
        ("hungarian", HungarianMapper),
        ("greedy", GreedyMapper),
        ("simple", SimpleMapper),
    ],
)
def test_vertex_loop_mapper_by_name(config, name, mapper):
    config.set(ConfigKey.MORPHING_VERTEX_LOOP_MAPPER, name)
    assert type(_get_mapper_from_config()) is mapper


def test_unknown_vertex_loop_mapper_is_an_error(config):
    config.set(ConfigKey.MORPHING_VERTEX_LOOP_MAPPER, "discrete")
    with pytest.raises(
        ValueError, match="'discrete'.*clustering, greedy, hungarian, simple"
    ):
        _get_mapper_from_config()


@pytest.mark.usefixtures("config")
def test_default_alignment_norm():
    closed = get_aligner(True, True)
    mixed = get_aligner(True, False)
    assert isinstance(closed, AngularAligner) and closed.norm == "linf"
    assert isinstance(mixed, EuclideanAligner) and mixed.norm == "linf"


@pytest.mark.parametrize("norm", ["l1", "l2", "linf"])
def test_holes_are_lined_up_with_the_configured_norm(config, monkeypatch, norm):
    config.set(ConfigKey.MORPHING_VERTEX_ALIGNMENT_NORM, norm)
    config.set(ConfigKey.MORPHING_ANGULAR_ALIGNMENT_NORM, norm)
    used = []
    align = AngularAligner.align

    def recording(self, *args, **kwargs):
        used.append(self.norm)
        return align(self, *args, **kwargs)

    monkeypatch.setattr(AngularAligner, "align", recording)
    hole = Circle(radius=5, pos=Point2D(10, 0))
    get_aligned_vertices(
        PerforatedCircleState(radius=40, holes=[hole]),
        PerforatedSquareState(size=60, holes=[hole]),
    )
    assert used == [norm, norm]  # the outline and the hole


@pytest.mark.parametrize("make", [CircleState, TextState])
def test_none_stands_for_the_default(make):
    state = make(scale=None, opacity=None, rotation=None, skew_x=None, skew_y=None)
    assert (state.scale, state.opacity, state.rotation) == (1, 1, 0)
    assert (state.skew_x, state.skew_y) == (0, 0)


def test_a_changed_state_does_not_ask_the_config(monkeypatch):
    state = CircleState()

    def asked():
        raise AssertionError("config read")

    monkeypatch.setattr("svan2d.config.get_config", asked)
    assert replace(state, radius=9).radius == 9
