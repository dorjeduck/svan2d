"""The library's random choices leave the caller's random numbers alone."""

import random

from svan2d import layout
from svan2d.core.point2d import Point2D
from svan2d.primitive.state.circle import CircleState
from svan2d.primitive.state.perforated import Circle as Hole
from svan2d.primitive.state.perforated import PerforatedCircleState
from svan2d.transition.mapping.clustering import ClusteringMapper
from svan2d.velement import VElement
from svan2d.vscene import VScene


def _undisturbed(call):
    random.seed(1)
    expected = random.random()
    random.seed(1)
    call()
    return random.random() == expected


def test_seeded_scatter():
    states = [CircleState(radius=1)] * 3
    assert _undisturbed(lambda: layout.scatter(states, seed=7))
    assert layout.scatter(states, seed=7) == layout.scatter(states, seed=7)


def test_scatter_without_a_seed_follows_the_callers():
    states = [CircleState(radius=1)] * 3
    random.seed(3)
    first = layout.scatter(states)
    random.seed(3)
    assert layout.scatter(states) == first


def test_clustering():
    points = [Point2D(x, 0) for x in (0, 1, 50, 51)]
    mapper = ClusteringMapper()
    assert _undisturbed(lambda: mapper.map(points[:2], points, lambda p: p))


def test_drawing_holes():
    state = PerforatedCircleState(radius=50, holes=[Hole(radius=5)])
    scene = VScene(width=200, height=200).add_element(VElement(state=state))
    assert _undisturbed(lambda: scene.to_svg(frame_time=0.0, log=False))
