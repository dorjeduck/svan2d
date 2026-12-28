"""Elements that go from keystates into a simulation and back."""

import json
import math
from dataclasses import replace

import pytest

pytest.importorskip("pymunk")

from svan2d.core import Color, Point2D
from svan2d.physics import World
from svan2d.primitive.state import (
    CircleState,
    LineState,
    RectangleState,
    RingState,
    SquareState,
    StarState,
    State,
    TextState,
)
from svan2d.transition import easing
from svan2d.velement import VElement, VElementGroup, VElementGroupState
from svan2d.vscene import VScene

ORIGIN = Point2D(0, 0)
BALL = CircleState(radius=10, fill_color=Color("#FF0000"))
FLOOR = VElement(state=RectangleState(pos=Point2D(0, -110), width=400, height=20))


def _at(x, y, state: State = BALL, **more) -> State:
    return replace(state, pos=Point2D(x, y), **more)


def _still(state, at=0.0):
    return VElement().keystate(state, at=at)


def _bake_one(element, until=1.0, seconds=2, gravity=ORIGIN, others=(), **how):
    world = World(seconds=seconds, gravity=gravity)
    for other in others:
        world.add(other)
    world.simulate(element, until=until, **how)
    (track,) = world.bake()
    return track


def _speed(element, t, seconds, ahead=1e-6):
    """Pixels per second, from t on, or up to t if `ahead` is negative."""
    a, b = element.get_frame(t).pos, element.get_frame(t + ahead).pos
    return (b - a) / (ahead * seconds)


@pytest.mark.unit
class TestFromKeystatesToSimulation:
    def test_it_starts_where_the_keystates_left_it(self):
        moved = _still(_at(-50, 0)).keystate(_at(30, 40), at=0.3)
        element = _bake_one(moved, gravity=Point2D(0, -300)).element
        for t in (0.0, 0.1, 0.3):
            assert element.get_frame(t).pos == moved.get_frame(t).pos
        assert element.get_frame(0.3 + 1e-7).pos.distance_to(Point2D(30, 40)) < 1e-3

    def test_it_goes_on_as_fast_as_it_was(self):
        moved = _still(_at(-50, 0)).keystate(_at(10, 45, rotation=90), at=0.5)
        element = _bake_one(moved).element
        assert _speed(element, 0.9, 2).distance_to(Point2D(60, 45)) < 0.1
        assert element.get_frame(1.0).rotation == pytest.approx(180, abs=0.1)

    def test_eased_to_rest_it_stays_at_rest(self):
        moved = (
            _still(_at(-50, 0))
            .transition(easing_dict={"pos": easing.in_out})
            .keystate(_at(10, 0), at=0.5)
        )
        assert _bake_one(moved).landed.pos.distance_to(Point2D(10, 0)) < 0.1

    def test_the_speed_is_that_of_pos_and_not_of_the_centre_of_gravity(self):
        lopsided = VElementGroup(elements=[VElement(state=_at(40, 0))])
        start = VElementGroupState(pos=ORIGIN)
        moved = lopsided.keystate(start, at=0.0).keystate(
            replace(start, pos=Point2D(50, 0), rotation=90), at=0.5
        )
        element = _bake_one(moved).element
        assert _speed(element, 0.5, 2).distance_to(Point2D(50, 0)) < 0.5

    def test_from_a_dual_state_it_starts_with_the_outgoing_one(self):
        jumps = _still(_at(-50, 0)).keystate([_at(-20, 0), _at(60, 0)], at=0.5)
        element = _bake_one(jumps).element
        assert element.get_frame(0.5).pos == Point2D(-20, 0)
        assert element.get_frame(0.5 + 1e-7).pos.distance_to(Point2D(60, 0)) < 1e-3

    def test_easing_given_to_the_element_does_not_bend_the_way(self):
        moved = (
            VElement()
            .attributes(easing_dict={"pos": easing.in_out})
            .keystate(_at(0, 0), at=0.0)
        )
        falls = _bake_one(moved, gravity=Point2D(0, -100)).element
        assert falls.get_frame(0.5).pos.y == pytest.approx(-50, abs=0.5)


@pytest.mark.unit
class TestFromSimulationToKeystates:
    def test_it_goes_on_from_where_it_landed(self):
        track = _bake_one(
            _still(_at(0, 0)), until=0.5, gravity=Point2D(0, -500), others=[FLOOR]
        )
        assert track.landed.pos.y == pytest.approx(-90, abs=0.5)
        element = track.element.keystate(_at(100, 50), at=1.0)
        middle = track.landed.pos.lerp(Point2D(100, 50), 0.5)
        assert element.get_frame(0.75).pos.distance_to(middle) < 1e-9
        assert element.get_frame(1.0).pos == Point2D(100, 50)

    def test_the_track_says_how_fast_it_still_was(self):
        track = _bake_one(_still(_at(0, 0)), until=0.5, gravity=Point2D(0, -100))
        assert track.end_velocity.y == pytest.approx(-100, rel=0.01)

    def test_an_end_between_two_steps(self):
        """0.123 of two seconds are 59.04 steps."""
        track = _bake_one(_still(_at(0, 0)), until=0.123, gravity=Point2D(0, -100))
        assert track.landed.pos.y == pytest.approx(-0.5 * 100 * 0.246**2, abs=0.1)

    def test_after_its_end_it_is_out_of_the_way(self):
        world = World(seconds=2, gravity=ORIGIN)
        world.simulate(_still(_at(0, 0)), until=0.2)
        shot = _still(_at(-100, 0)).keystate(_at(-60, 0), at=0.2)
        world.simulate(shot, until=1.0)
        _, passing = world.bake()
        assert passing.landed.pos.distance_to(Point2D(100, 0)) < 0.5


@pytest.mark.unit
class TestWhatPushes:
    def test_what_keystates_move_pushes_and_is_not_pushed(self):
        bar = RectangleState(width=20, height=60)
        moving = _still(_at(-100, 0, bar)).keystate(_at(-20, 0, bar), at=1.0)
        track = _bake_one(_still(_at(-60, 0)), others=[moving])
        # The bar's right side is at -10, and the ball has to be beyond it
        assert track.landed.pos.x >= -0.5

    def test_a_turning_element_pushes(self):
        arm = LineState(length=200, stroke_color=Color("#000000"), stroke_width=4)
        turning = _still(arm).keystate(replace(arm, rotation=80), at=1.0)
        track = _bake_one(_still(_at(60, 15)), others=[turning])
        assert track.landed.pos.y > 60

    def test_an_element_is_only_in_the_way_while_it_exists(self):
        shot = _still(_at(-100, 0)).keystate(_at(-60, 0), at=0.2)
        wall = RectangleState(width=10, height=100)
        gone = _still(wall).keystate(wall, at=0.1)
        there = _still(wall).keystate(wall, at=1.0)
        assert _bake_one(shot, others=[gone]).landed.pos.x > 50
        assert _bake_one(shot, others=[there]).landed.pos.x < 0

    def test_a_ball_stays_in_a_ring(self):
        ring = VElement(state=RingState(inner_radius=40, outer_radius=50))
        track = _bake_one(_still(_at(0, 0)), gravity=Point2D(0, -500), others=[ring])
        assert track.landed.pos.y == pytest.approx(-30, abs=0.5)

    def test_a_ball_rests_in_the_dent_of_a_star(self):
        star = StarState(
            outer_radius=80, inner_radius=20, num_points_star=4, rotation=45
        )
        track = _bake_one(
            _still(_at(0, 60)), gravity=Point2D(0, -500), others=[VElement(state=star)]
        )
        assert 20 < track.landed.pos.y < 45

    def test_a_stand_in_takes_the_place_of_the_shape(self):
        word = VElement().keystate(TextState(text="svan2d"), at=0.0)
        box = RectangleState(width=80, height=30)
        track = _bake_one(word, gravity=Point2D(0, -500), others=[FLOOR], stand_in=box)
        assert track.landed.pos.y == pytest.approx(-85, abs=0.5)


@pytest.mark.unit
class TestChangingLooks:
    def test_it_looks_as_given_at_the_end_and_natively_in_between(self):
        grown = replace(BALL, radius=30, fill_color=Color("#0000FF"))
        element = _bake_one(_still(BALL), into=grown).element
        assert element.get_frame(0.5).radius == pytest.approx(20)
        assert element.get_frame(1.0).radius == 30

    def test_what_grows_pushes_the_others_away(self):
        world = World(seconds=4, gravity=ORIGIN)
        world.simulate(_still(_at(0, 0)), until=1.0, into=replace(BALL, radius=40))
        world.simulate(_still(_at(22, 0)), until=1.0)
        grown, other = world.bake()
        assert grown.landed.pos.distance_to(other.landed.pos) >= 49.5

    def test_a_shape_that_becomes_another_collides_as_it_looks(self):
        square = SquareState(size=20)
        star = StarState(outer_radius=40, inner_radius=15)
        world = World(seconds=4, gravity=Point2D(0, -300))
        world.add(FLOOR)
        world.simulate(_still(square), until=1.0, into=star)
        (track,) = world.bake()
        assert isinstance(track.landed, StarState)
        # Closer to the floor than its points reach, further than its dents
        assert 15 < track.landed.pos.y + 100 < 40


@pytest.mark.unit
class TestJumps:
    """What is elsewhere from one moment to the next has no speed to pass on.

    All of them end up one pixel inside the ball, coming from below.
    """

    BELOW = RectangleState(pos=Point2D(0, -200), width=100, height=20)
    TOUCHING = replace(BELOW, pos=Point2D(0, -19))

    def _ball(self, moving):
        return _bake_one(_still(_at(0, 0)), seconds=2, others=[moving]).landed.pos

    def _dual(self, one, other):
        return _still(one).keystate([one, other], at=0.5).keystate(other, at=1.0)

    def test_a_dual_state_only_moves_the_ball_out_of_its_way(self):
        ball = self._ball(self._dual(self.BELOW, self.TOUCHING))
        assert 0 < ball.y < 2

    def test_so_does_a_step_easing(self):
        jumping = (
            _still(self.BELOW)
            .transition(easing_dict={"pos": easing.step})
            .keystate(self.TOUCHING, at=1.0)
        )
        assert 0 < self._ball(jumping).y < 2

    def test_so_does_a_sudden_turn(self):
        flat = RectangleState(pos=Point2D(-50, -11), width=120, height=4)
        ball = self._ball(self._dual(replace(flat, rotation=-60), flat))
        assert 0 < ball.y < 2

    def test_what_is_only_fast_still_pushes(self):
        """4000 pixels per second are 17 in every step."""
        bar = RectangleState(width=20, height=60)
        fast = (
            _still(_at(-100, 0, bar))
            .keystate(_at(100, 0, bar), at=0.025)
            .keystate(_at(100, 0, bar), at=1.0)
        )
        assert self._ball(fast).x > 100


@pytest.mark.unit
class TestForces:
    def test_a_force_comes_on_top_of_gravity(self):
        def wind(seconds, me, others):
            return Point2D(100, 0)

        track = _bake_one(_still(_at(0, 0)), gravity=Point2D(0, -50), force=wind)
        assert track.landed.pos.distance_to(Point2D(200, -100)) < 2

    def test_it_is_told_the_time_and_how_the_element_moves(self):
        told = []

        def noting(seconds, me, others):
            told.append((seconds, me, others))
            return ORIGIN

        moved = _still(_at(-50, 0)).keystate(_at(0, 0, rotation=30), at=0.5)
        _bake_one(moved, force=noting, density=2)
        seconds, me, others = told[0]
        assert seconds == pytest.approx(1.0)
        assert me.element is moved
        assert me.pos.distance_to(ORIGIN) < 1e-9
        assert me.rotation == pytest.approx(30)
        assert me.velocity.distance_to(Point2D(50, 0)) < 0.1
        assert me.spin == pytest.approx(30, abs=0.1)
        assert me.mass == pytest.approx(2 * math.pi * 10**2)
        assert list(others) == []

    def test_it_sees_the_others_that_are_there(self):
        told = []

        def noting(seconds, me, others):
            told.append({other.element: other for other in others})
            return ORIGIN

        passing = _still(_at(-100, 90)).keystate(_at(100, 90), at=0.5)
        still = _still(_at(0, -90))
        world = World(seconds=2, gravity=ORIGIN)
        world.add(passing)
        world.simulate(still, until=1.0)
        world.simulate(_still(_at(0, 0)), until=1.0, force=noting)
        world.bake()
        assert set(told[0]) == {passing, still}
        assert set(told[-1]) == {still}
        a_quarter = told[len(told) // 4][passing]
        assert a_quarter.pos.distance_to(Point2D(0, 90)) < 1
        assert a_quarter.velocity.distance_to(Point2D(200, 0)) < 0.1

    def test_two_that_attract_each_other_meet_in_the_middle(self):
        def attracted(seconds, me, others):
            return sum(((other.pos - me.pos) * 2 for other in others), ORIGIN)

        world = World(seconds=2, gravity=ORIGIN)
        for x in (-80, 80):
            world.simulate(_still(_at(x, 0)), until=1.0, force=attracted, bounce=0)
        left, right = (track.landed.pos.x for track in world.bake())
        assert left == pytest.approx(-10, abs=0.2)
        assert right == pytest.approx(10, abs=0.2)


@pytest.mark.unit
class TestTheSameEveryTime:
    def _world(self):
        world = World(seconds=2, gravity=Point2D(0, -500))
        world.add(FLOOR)
        for i in range(6):
            world.simulate(_still(_at(3 * i, 30 * i)), until=1.0)
        return world

    def test_two_bakes(self):
        world = self._world()
        assert [t.places for t in world.bake()] == [t.places for t in world.bake()]

    def test_frames_in_any_order(self):
        elements = [track.element for track in self._world().bake()]
        scene = VScene(width=400, height=300).add_elements(elements)
        times = [i / 20 for i in range(21)]
        forwards = {t: scene.to_svg(frame_time=t, log=False) for t in times}
        for t in reversed(times):
            assert scene.to_svg(frame_time=t, log=False) == forwards[t]


@pytest.mark.unit
class TestSaving:
    def _world(self, seconds=2, until=1.0, x=0.0):
        world = World(seconds=seconds, gravity=Point2D(0, -500))
        world.add(FLOOR)
        world.simulate(_still(_at(x, 0)), until=until)
        world.simulate(_still(_at(3, 40)), until=0.8)
        return world

    def test_loaded_tracks_are_the_baked_ones(self, tmp_path):
        path = tmp_path / "tracks.json"
        world = self._world()
        baked = world.bake()
        world.save(baked, path)
        # As in another run, on another machine
        for one, other in zip(baked, self._world().load(path), strict=True):
            assert (one.places, one.steps) == (other.places, other.steps)
            assert one.end_velocity == other.end_velocity
            for t in (0.0, 0.33, 0.8):
                assert one.element.get_frame(t) == other.element.get_frame(t)

    def test_the_file_is_plain_numbers(self, tmp_path):
        path = tmp_path / "tracks.json"
        world = self._world()
        world.save(world.bake(), path)
        data = json.loads(path.read_text())
        first = data["tracks"][0]
        assert (data["seconds"], first["start"], first["until"]) == (2, 0.0, 1.0)
        assert first["places"][0] == [0.0, 0.0, 0.0]

    @pytest.mark.parametrize("change", [{"seconds": 3}, {"until": 0.9}, {"x": 5.0}])
    def test_tracks_of_another_world_are_an_error(self, tmp_path, change):
        path = tmp_path / "tracks.json"
        world = self._world()
        world.save(world.bake(), path)
        with pytest.raises(ValueError, match="[Bb]ake"):
            self._world(**change).load(path)

    def test_so_is_another_number_of_them(self, tmp_path):
        path = tmp_path / "tracks.json"
        world = self._world()
        world.save(world.bake(), path)
        world.simulate(_still(_at(0, 90)), until=1.0)
        with pytest.raises(ValueError, match="[Bb]ake"):
            world.load(path)


@pytest.mark.unit
class TestErrors:
    def test_a_simulated_element_needs_a_keystate_with_a_time(self):
        for element in (VElement(), VElement(state=BALL)):
            with pytest.raises(ValueError, match="last keystate"):
                World(seconds=1).simulate(element, until=1.0)

    @pytest.mark.parametrize("until", [0.2, 0.5, 1.1])
    def test_it_has_to_end_after_its_start_and_in_the_scene(self, until):
        with pytest.raises(ValueError, match="until"):
            World(seconds=1).simulate(_still(BALL, at=0.5), until=until)

    def test_it_can_have_no_clock_of_its_own(self):
        element = _still(BALL).element_easing(easing.in_out)
        with pytest.raises(ValueError, match="easing of its own"):
            World(seconds=1).simulate(element, until=1.0)

    def test_a_group_can_have_no_transform_origin(self):
        state = VElementGroupState(transform_origin_x=10)
        group = VElementGroup(elements=[VElement(state=BALL)]).keystate(state, at=0.0)
        with pytest.raises(ValueError, match="transform origin"):
            _bake_one(group)

    def test_something_else_that_moves_it(self):
        def elsewhere(state, t):
            return replace(state, pos=Point2D(100, 0))

        places = {"pos": [ORIGIN, Point2D(50, 0)]}
        for element in (
            _still(BALL).frame_fn(elsewhere),
            _still(BALL).attributes(keystates_dict=places),
        ):
            with pytest.raises(ValueError, match="something else"):
                _ = _bake_one(element, gravity=Point2D(0, -100)).element

    def test_a_frame_fn_that_leaves_the_place_alone_is_fine(self):
        def fading(state, t):
            return replace(state, opacity=1 - t)

        track = _bake_one(_still(BALL).frame_fn(fading), gravity=Point2D(0, -100))
        assert track.element.get_frame(0.5).opacity == pytest.approx(0.5)
