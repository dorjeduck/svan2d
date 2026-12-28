"""A world of elements that bump into each other."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Sequence, TypeAlias

from svan2d.core.point2d import Point2D
from svan2d.primitive.state.base import State

from .engine import STEPS_PER_SECOND, Engine, shortest_turn
from .outline import Look, look_at, outlines_of
from .track import Element, Place, Track


@dataclass(frozen=True, slots=True)
class Motion:
    """How an element moves at one moment.

    Attributes:
        element: The element as it was given to the World
        pos: Where it is
        rotation: How it is turned, in degrees
        velocity: How fast its pos moves, in pixels per second
        spin: How fast it turns, in degrees per second
        mass: Its area in pixels times its density
    """

    element: Element
    pos: Point2D
    rotation: float
    velocity: Point2D
    spin: float
    mass: float


# (seconds, me, others) -> acceleration, on top of gravity
Force: TypeAlias = Callable[[float, Motion, Sequence[Motion]], Point2D]

# How far before the start of a simulation the speed is measured, in scene time
MOMENT = 1e-5


@dataclass(frozen=True)
class _Member:
    """An element in the world, and how it takes part."""

    element: Element
    stand_in: State | None
    friction: float
    bounce: float
    density: float = 1.0
    simulation: _Simulation | None = None

    @property
    def given(self) -> Element:
        return self.element if self.simulation is None else self.simulation.given


@dataclass(frozen=True)
class _Simulation:
    """When and how physics moves a member; one without is moved by its keystates."""

    start: float
    until: float
    given: Element
    origin: State  # Where it starts
    force: Force | None


class World:
    """All that can bump into each other, over the time of a scene.

    What a World is given are elements with their places in the scene: it has no
    camera, and children of a group only take part as that group.
    """

    def __init__(self, seconds: float, gravity: Point2D = Point2D(0, -500)) -> None:
        """
        Args:
            seconds: How long the scene lasts, from time 0 to 1
            gravity: The acceleration of all that is simulated, in pixels per second
                per second. y points up
        """
        self.seconds = seconds
        self.gravity = gravity
        self._members: list[_Member] = []

    def add(
        self,
        element: Element,
        *,
        friction: float = 0.6,
        bounce: float = 0.2,
        stand_in: State | None = None,
    ) -> None:
        """An element that is moved by its keystates. It pushes what is in its way,
        and nothing pushes it.

        Args:
            element: The element, as it is in the scene
            friction: How well it grips, from 0 up. What counts is this times the
                other's
            bounce: How much it bounces, from 0 to 1. What counts is this times the
                other's
            stand_in: A state with the shape to bump into instead of the element's own
        """
        self._members.append(_Member(element, stand_in, friction, bounce))

    def simulate(
        self,
        element: Element,
        until: float,
        *,
        into: State | None = None,
        force: Force | None = None,
        friction: float = 0.6,
        bounce: float = 0.2,
        density: float = 1.0,
        stand_in: State | None = None,
    ) -> None:
        """An element that physics moves, from its last keystate on. Up to there its
        keystates move it, and it goes on as fast as they left it.

        Args:
            element: The element up to the simulation. A transition after the last
                keystate says how its looks change during the simulation
            until: The scene time when the simulation ends for this element
            into: How it looks at the end, as it does at the start if left out. Its
                pos and rotation don't matter
            force: (seconds, me, others) -> what accelerates it besides gravity, such
                as wind, drag, or the pull of another element. `me` and `others` are
                Motions: of this element, and of all the others there are just then
            friction: As for add
            bounce: As for add
            density: How much a pixel of it weighs, compared to the others
            stand_in: As for add

        Raises:
            ValueError: If it can't be simulated: it needs a last keystate with a time
                before `until`, and no easing of its own
        """
        last = element.last_keystate
        if last is None or last.time is None:
            raise ValueError(
                "The simulation starts at the last keystate of an element, so it needs "
                "one with a time: .keystate(state, at=...)"
            )
        if not last.time < until <= 1:
            raise ValueError(
                f"until has to be after the last keystate, at {last.time}, and at "
                f"most 1, got {until}"
            )
        if element.has_own_clock:
            raise ValueError(
                "An element with an easing of its own can't be simulated: the others "
                "would meet it where it isn't drawn"
            )
        origin = last.outgoing_state or last.state
        simulation = _Simulation(last.time, until, element, origin, force)
        simulated = element.keystate(into or origin, at=until)
        self._members.append(
            _Member(simulated, stand_in, friction, bounce, density, simulation)
        )

    def bake(self) -> list[Track]:
        """Run the simulation. Every call runs it anew, with the same result.

        Returns:
            The tracks of the simulated elements, in the order they were given
        """
        engine = Engine(self.gravity)
        runs = [_Run(member, engine, self.seconds) for member in self._members]
        step = 0
        while not all(run.is_over for run in runs):
            now = step / STEPS_PER_SECOND
            for run in runs:
                run.prepare(now)
            pushed = [(run, run.force) for run in runs if run.force is not None]
            if pushed:
                # All see each other at the same moment
                motions = {id(run): run.motion() for run in runs if run.is_there}
                for run, force in pushed:
                    others = [m for key, m in motions.items() if key != id(run)]
                    run.accelerate(force(now, motions[id(run)], others))
            engine.step()
            step += 1
        return [run.track() for run in runs if run.member.simulation is not None]

    def save(self, tracks: Sequence[Track], path: str | Path) -> None:
        """Write what bake returned to a JSON file, for load.

        A simulation may come out slightly different on another machine; loaded tracks
        are the same everywhere.
        """
        data = {
            "seconds": self.seconds,
            "tracks": [
                {
                    "start": track.start,
                    "until": track.until,
                    "steps": track.steps,
                    "end_velocity": [*track.end_velocity],
                    "places": [[*p.pos, p.rotation] for p in track.places],
                }
                for track in tracks
            ],
        }
        Path(path).write_text(json.dumps(data))

    def load(self, path: str | Path) -> list[Track]:
        """The tracks from a file, instead of a bake.

        The file only knows where the elements were. If anything else has changed since,
        such as a force or an element in the way, it has to be baked again.

        Raises:
            ValueError: If the tracks are not those of the elements simulated here
        """
        data = json.loads(Path(path).read_text())
        members = [m for m in self._members if m.simulation is not None]
        if data["seconds"] != self.seconds or len(data["tracks"]) != len(members):
            raise ValueError(f"{path} is of another world. Bake this one, and save it")
        tracks = []
        for i, (member, saved) in enumerate(zip(members, data["tracks"])):
            simulation = member.simulation
            assert simulation is not None
            track = Track(
                places=tuple(Place(Point2D(x, y), r) for x, y, r in saved["places"]),
                steps=saved["steps"],
                end_velocity=Point2D(*saved["end_velocity"]),
                start=saved["start"],
                until=saved["until"],
                given=simulation.given,
                simulated=member.element,
            )
            if (
                (track.start, track.until) != (simulation.start, simulation.until)
                or track.places[0].pos.distance_to(simulation.origin.pos) > 0.01
            ):
                raise ValueError(
                    f"Track {i} in {path} doesn't start or end as the element does. "
                    "Bake again, and save it"
                )
            tracks.append(track)
        return tracks


class _Run:
    """A member during one simulation."""

    def __init__(self, member: _Member, engine: Engine, seconds: float) -> None:
        self.member = member
        self._seconds = seconds
        self._body = engine.body(member.friction, member.bounce, member.density)
        self._look: Look | None = None
        self._places: list[Place] = []
        self._velocities: list[Point2D] = []

        self._start = self._until = math.inf
        self._steps = 0.0
        self._places_needed = 0
        if member.simulation is not None:
            self._start = member.simulation.start
            self._until = member.simulation.until
            self._steps = (self._until - self._start) * seconds * STEPS_PER_SECOND
            # The end may be between two steps, so there is a place on either side
            self._places_needed = int(self._steps) + 2

    @property
    def is_over(self) -> bool:
        return len(self._places) == self._places_needed

    @property
    def is_there(self) -> bool:
        return self._body.is_there

    @property
    def force(self) -> Force | None:
        """What accelerates it just now."""
        simulation = self.member.simulation
        if simulation is None or not self._places or not self.is_there:
            return None
        return simulation.force

    def accelerate(self, acceleration: Point2D) -> None:
        self._body.accelerate(acceleration)

    def motion(self) -> Motion:
        body, place = self._body, self._body.place
        return Motion(
            self.member.given,
            place.pos,
            place.rotation,
            body.velocity,
            body.spin,
            body.mass,
        )

    def track(self) -> Track:
        simulation = self.member.simulation
        assert simulation is not None
        return Track(
            places=tuple(self._places),
            steps=self._steps,
            end_velocity=self._velocities[int(self._steps)],
            start=simulation.start,
            until=simulation.until,
            given=simulation.given,
            simulated=self.member.element,
        )

    def prepare(self, now: float) -> None:
        """Make the body what it has to be for the step from `now` on, in seconds."""
        t = now / self._seconds
        is_free = t >= self._start - 1e-9
        # Where it goes from its end on is only known once the simulation is over,
        # so it leaves the world there
        look = None if is_free and self.is_over else self._look_at(t)
        if look is None:
            if self._body.is_there:
                self._body.vanish()
            return

        if look.in_place() != self._look:
            self._look = look.in_place()
            self._body.wear(outlines_of(self._look))
        if not self._body.is_there:
            self._body.appear(_place(look.state))
        if not is_free:
            self._follow_keystates(t)
            return
        if not self._places:
            self._let_go()
        self._places.append(self._body.place)
        self._velocities.append(self._body.velocity)

    def _look_at(self, t: float) -> Look | None:
        look = look_at(self.member.element, min(t, self._until), self.member.stand_in)
        state = look and look.state
        if getattr(state, "transform_origin_x", 0) or getattr(
            state, "transform_origin_y", 0
        ):
            raise ValueError("A group with a transform origin can't be in a world")
        return look

    def _follow_keystates(self, t: float) -> None:
        ahead = min(t + 1 / STEPS_PER_SECOND / self._seconds, self._start, 1.0)
        state = self.member.element.get_frame(ahead)
        place = self._body.place if state is None else _place(state)
        if self._jumps(t, ahead):
            self._body.put(place)
        self._body.head_for(place)

    def _jumps(self, a: float, b: float) -> bool:
        """Whether the keystates take the element elsewhere in no time, as a dual state
        does: however short the time around it, the way stays as long."""
        if self._way(a, b) < 1:
            return False  # Too short to throw anything around
        for _ in range(20):
            middle = (a + b) / 2
            if self._way(a, middle) > self._way(middle, b):
                b = middle
            else:
                a = middle
        return self._way(a, b) > 1e-3

    def _way(self, a: float, b: float) -> float:
        """How far the keystates take it, in pixels and degrees."""
        one, other = (self.member.element.get_frame(t) for t in (a, b))
        if one is None or other is None:
            return 0.0
        turn = shortest_turn(one.rotation, other.rotation)
        return one.pos.distance_to(other.pos) + abs(turn)

    def _let_go(self) -> None:
        """At the very place where the keystates left it, and as fast."""
        simulation = self.member.simulation
        assert simulation is not None
        element = self.member.element
        at_start = element.get_frame(simulation.start)
        before = element.get_frame(simulation.start - MOMENT)
        velocity, spin = Point2D(0, 0), 0.0
        if at_start is not None and before is not None:
            seconds = MOMENT * self._seconds
            velocity = (at_start.pos - before.pos) / seconds
            spin = shortest_turn(before.rotation, at_start.rotation) / seconds

        self._body.put(_place(simulation.origin))
        self._body.let_go(velocity, spin)


def _place(state: State) -> Place:
    return Place(state.pos, state.rotation)
