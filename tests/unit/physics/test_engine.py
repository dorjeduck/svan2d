"""How outlines become what pymunk takes, and the bodies made of them."""

import math

import pytest

pytest.importorskip("pymunk")

from svan2d.core import Point2D
from svan2d.physics.engine import (
    STEPS_PER_SECOND,
    Engine,
    _area,
    _pieces,
    shortest_turn,
)
from svan2d.physics.outline import Disc, Look, outlines_of
from svan2d.physics.track import Place
from svan2d.primitive.state import (
    Circle,
    CrossState,
    HeartState,
    InfinityState,
    PerforatedCircleState,
    RingState,
    StarState,
)

ORIGIN = Point2D(0, 0)


def _covered(state):
    (outline,) = outlines_of(Look(state))
    return sum(abs(_area(points)) for points, _ in _pieces(outline))


def _is_convex(points):
    turns = [
        (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
        for a, b, c in zip(points, points[1:] + points[:1], points[2:] + points[:2])
    ]
    return all(t >= -1e-6 for t in turns) or all(t <= 1e-6 for t in turns)


@pytest.mark.unit
class TestPieces:
    @pytest.mark.parametrize(
        "state", [StarState(), HeartState(), CrossState(), RingState()]
    )
    def test_they_have_no_dents(self, state):
        (outline,) = outlines_of(Look(state))
        assert all(_is_convex(points) for points, _ in _pieces(outline))

    def test_dents_stay_empty(self):
        star = StarState(outer_radius=50, inner_radius=20, num_points_star=5)
        area = 5 * 50 * 20 * math.sin(math.radians(36))
        assert _covered(star) == pytest.approx(area, rel=0.01)

    def test_a_hole_stays_empty(self):
        ring = RingState(inner_radius=50, outer_radius=70)
        assert _covered(ring) == pytest.approx(math.pi * (70**2 - 50**2), rel=0.02)

    def test_several_holes_stay_empty(self):
        holes = [
            Circle(radius=12, pos=Point2D(x, y))
            for x, y in ((-25, 0), (25, 0), (0, 28), (0, -28))
        ]
        area = math.pi * (60**2 - 4 * 12**2)
        plate = PerforatedCircleState(radius=60, holes=holes)
        assert _covered(plate) == pytest.approx(area, rel=0.02)

    def test_an_edge_that_crosses_itself_is_an_error(self):
        with pytest.raises(ValueError, match="stand_in"):
            _covered(InfinityState())


@pytest.mark.unit
class TestBody:
    def _body(self, engine, x=0.0, **how):
        settings = {"friction": 0.0, "bounce": 0.0, "density": 1.0} | how
        body = engine.body(**settings)
        body.wear([Disc(ORIGIN, 10)])
        body.appear(Place(Point2D(x, 0), 0))
        return body

    def test_it_goes_where_it_is_told_to(self):
        engine = Engine(gravity=Point2D(0, -500))
        body = self._body(engine)
        body.head_for(Place(Point2D(3, 4), 350))
        engine.step()
        assert body.place.pos.distance_to(Point2D(3, 4)) < 1e-9
        assert body.place.rotation == pytest.approx(-10)

    def test_let_go_it_falls(self):
        engine = Engine(gravity=Point2D(0, -500))
        body = self._body(engine)
        body.let_go(ORIGIN, 0)
        for _ in range(STEPS_PER_SECOND):
            engine.step()
        assert body.velocity.y == pytest.approx(-500, rel=0.01)

    def test_the_denser_one_wins(self):
        engine = Engine(gravity=ORIGIN)
        light, heavy = self._body(engine, -30), self._body(engine, 30, density=50)
        light.let_go(Point2D(100, 0), 0)
        heavy.let_go(Point2D(-100, 0), 0)
        for _ in range(STEPS_PER_SECOND):
            engine.step()
        assert light.velocity.x < -50
        assert heavy.velocity.x < -50

    def test_what_weighs_nothing_cannot_be_let_go(self):
        engine = Engine(gravity=ORIGIN)
        body = engine.body(0, 0, 1)
        body.appear(Place(ORIGIN, 0))
        with pytest.raises(ValueError, match="weighs"):
            body.let_go(ORIGIN, 0)


@pytest.mark.unit
@pytest.mark.parametrize(
    "before, after, turn", [(0, 90, 90), (350, 10, 20), (10, 350, -20), (0, 720, 0)]
)
def test_shortest_turn(before, after, turn):
    assert shortest_turn(before, after) == turn
