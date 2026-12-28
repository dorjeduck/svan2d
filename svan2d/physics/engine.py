"""The engine behind a World. This is the only module that knows pymunk.

To the outside it speaks svan2d's language: Point2D, degrees, y up.
"""

from __future__ import annotations

import math
from typing import Sequence

try:
    import pymunk
    from pymunk.autogeometry import convex_decomposition, simplify_curves
except ModuleNotFoundError as error:
    raise ImportError(
        'svan2d.physics requires pymunk. Install it with: pip install "svan2d[physics]"'
    ) from error

from svan2d.core.point2d import Point2D

from .outline import Area, Disc, Outline, Strip
from .track import Place

STEPS_PER_SECOND = 240


class Engine:
    """One simulation, step by step."""

    def __init__(self, gravity: Point2D) -> None:
        self._space = pymunk.Space()
        self._space.gravity = tuple(gravity)
        # Three times what pymunk takes for games: this needn't keep up with a clock
        self._space.iterations = 30
        # Every step takes back a tenth of an overlap. pymunk's own setting does so 60
        # times a second, and what grows would sink into the others
        self._space.collision_bias = (1 - 0.1) ** STEPS_PER_SECOND

    def body(self, friction: float, bounce: float, density: float) -> Body:
        return Body(self._space, friction, bounce, density)

    def step(self) -> None:
        self._space.step(1 / STEPS_PER_SECOND)


class Body:
    """Something to bump into. It goes where it is told to and pushes what is in its
    way, until it is let go; from then on it is pushed itself."""

    def __init__(
        self, space: pymunk.Space, friction: float, bounce: float, density: float
    ) -> None:
        self._space = space
        self._friction = friction
        self._bounce = bounce
        self._density = density
        self._body = pymunk.Body(body_type=pymunk.Body.KINEMATIC)
        self._shapes: list[pymunk.Shape] = []

    @property
    def place(self) -> Place:
        return Place(Point2D(*self._body.position), math.degrees(self._body.angle))

    @property
    def velocity(self) -> Point2D:
        """In pixels per second, of its pos."""
        return Point2D(*self._body.velocity_at_local_point((0, 0)))

    @property
    def spin(self) -> float:
        """In degrees per second."""
        return math.degrees(self._body.angular_velocity)

    @property
    def mass(self) -> float:
        """Its area times its density, also while nothing can push it."""
        return sum(shape.mass for shape in self._shapes)

    @property
    def is_there(self) -> bool:
        return self._body.space is not None

    def appear(self, place: Place) -> None:
        self.put(place)
        self._space.add(self._body, *self._shapes)

    def vanish(self) -> None:
        self._space.remove(self._body, *self._shapes)

    def put(self, place: Place) -> None:
        """Set it down somewhere else, without pushing anything on the way."""
        self._body.position = tuple(place.pos)
        self._body.angle = math.radians(place.rotation)

    def head_for(self, place: Place) -> None:
        """Move so fast that the next step ends at the place."""
        way = tuple(place.pos) - self._body.position
        turn = shortest_turn(math.degrees(self._body.angle), place.rotation)
        self._body.velocity = way * STEPS_PER_SECOND
        self._body.angular_velocity = math.radians(turn) * STEPS_PER_SECOND

    def let_go(self, velocity: Point2D, spin: float) -> None:
        """Leave it to the simulation.

        Args:
            velocity: How fast its pos moves, in pixels per second
            spin: How fast it turns, in degrees per second
        """
        body = self._body
        body.body_type = pymunk.Body.DYNAMIC  # Weighed by its shapes from here on
        if body.mass == 0:
            raise ValueError(
                "There is nothing of the element that weighs anything. A line needs "
                "a stroke, a group something in it."
            )
        body.angular_velocity = math.radians(spin)
        # The engine's velocity is the one of the centre of gravity
        arm = body.center_of_gravity.rotated(body.angle)
        body.velocity = tuple(velocity) + arm.perpendicular() * body.angular_velocity

    def accelerate(self, acceleration: Point2D) -> None:
        """Besides gravity, during the next step."""
        self._body.force = tuple(acceleration * self._body.mass)

    def wear(self, outlines: Sequence[Outline]) -> None:
        """Take on the outlines, in place of those it had."""
        pieces = [piece for outline in outlines for piece in _pieces(outline)]
        if [len(points) for points, _ in pieces] == [
            len(_points(shape)) for shape in self._shapes
        ]:
            # The same shapes, only changed: what they touch, they go on touching
            for shape, (points, margin) in zip(self._shapes, pieces):
                _reshape(shape, points, margin)
                shape.density = self._density  # Weighs it again
            return
        is_there = self.is_there
        if is_there:
            self._space.remove(*self._shapes)
        self._shapes = [self._shape(points, margin) for points, margin in pieces]
        if is_there:
            self._space.add(*self._shapes)

    def _shape(self, points: list[XY], margin: float) -> pymunk.Shape:
        shape: pymunk.Shape
        if len(points) == 1:
            shape = pymunk.Circle(self._body, margin, points[0])
        elif len(points) == 2:
            shape = pymunk.Segment(self._body, points[0], points[1], margin)
        else:
            shape = pymunk.Poly(self._body, points, radius=margin)
        shape.density = self._density
        shape.friction = self._friction
        shape.elasticity = self._bounce
        return shape


def shortest_turn(before: float, after: float) -> float:
    """From one angle to the other the short way round, in degrees."""
    return (after - before + 180) % 360 - 180


# ----------------------------------------------------------------------------
# Outlines as the engine takes them: points and a margin, which is a disc around one
# point, a bar between two, and a polygon without dents of more.
# ----------------------------------------------------------------------------

XY = tuple[float, float]


def _pieces(outline: Outline) -> list[tuple[list[XY], float]]:
    match outline:
        case Disc(center, radius):
            return [([(center.x, center.y)], radius)]
        case Strip(points, margin):
            line = _simplified(points, closed=False)
            return [([a, b], margin) for a, b in zip(line, line[1:])]
        case Area(edge, holes, margin):
            loops = [_simplified(loop, closed=True) for loop in (edge, *holes)]
            return [(piece, margin) for piece in _convex(loops[0], loops[1:])]


def _points(shape: pymunk.Shape) -> list[XY]:
    if isinstance(shape, pymunk.Poly):
        return [tuple(point) for point in shape.get_vertices()]
    if isinstance(shape, pymunk.Segment):
        return [tuple(shape.a), tuple(shape.b)]
    assert isinstance(shape, pymunk.Circle)
    return [tuple(shape.offset)]


def _reshape(shape: pymunk.Shape, points: list[XY], margin: float) -> None:
    if isinstance(shape, pymunk.Poly):
        shape.unsafe_set_vertices(points)
        shape.unsafe_set_radius(margin)
    elif isinstance(shape, pymunk.Segment):
        shape.unsafe_set_endpoints(points[0], points[1])
        shape.unsafe_set_radius(margin)
    elif isinstance(shape, pymunk.Circle):
        shape.unsafe_set_offset(points[0])
        shape.unsafe_set_radius(margin)


def _simplified(points: Sequence[Point2D], closed: bool) -> list[XY]:
    """The line without the points it can do without, off by 1/500 of its size at
    most. The last one of a closed line doesn't repeat the first."""
    line = [(point.x, point.y) for point in points]
    if closed and line[0] != line[-1]:
        line.append(line[0])
    xs, ys = zip(*line)
    size = max(max(xs) - min(xs), max(ys) - min(ys))
    simple = [(x, y) for x, y in simplify_curves(line, size / 500)]
    return simple[:-1] if closed else simple


def _convex(edge: list[XY], holes: list[list[XY]]) -> list[list[XY]]:
    """The area in pieces without dents, as pymunk would fill the dents.

    Raises:
        ValueError: If that isn't possible, as where the edge crosses itself
    """
    if _area(edge) < 0:
        edge = edge[::-1]
    holes = [hole[::-1] if _area(hole) > 0 else hole for hole in holes]
    loop = _one_loop(edge, holes)
    pieces = [
        [(x, y) for x, y in piece]
        for piece in convex_decomposition(loop + loop[:1], 0)
    ]
    wanted = _area(edge) + sum(_area(hole) for hole in holes)
    covered = sum(pymunk.Poly(None, piece).area for piece in pieces)
    if not math.isclose(covered, wanted, rel_tol=0.03):
        raise ValueError(
            "The outline of this element is too intricate to bump into, as where it "
            "crosses itself. Give the element a stand_in."
        )
    return pieces


def _one_loop(edge: list[XY], holes: list[list[XY]]) -> list[XY]:
    """Around the edge and the holes in one go: a cut leads to each hole and back."""
    loop = edge
    waiting = sorted(holes, key=max, reverse=True)
    while waiting:
        hole = waiting.pop(0)
        start = hole.index(max(hole))
        lines = [
            line
            for one in (loop, hole, *waiting)
            for line in zip(one, one[1:] + one[:1])
        ]
        in_sight = [
            i
            for i, point in enumerate(loop)
            if not any(_cross(hole[start], point, *line) for line in lines)
        ]
        if not in_sight:
            return edge  # Too intricate; _convex finds the area to be wrong
        i = min(in_sight, key=lambda i: math.dist(hole[start], loop[i]))
        loop = loop[: i + 1] + hole[start:] + hole[: start + 1] + loop[i:]
    return loop


def _cross(a: XY, b: XY, c: XY, d: XY) -> bool:
    """Whether the lines a-b and c-d cross, other than at their ends."""

    def side(p: XY, q: XY, r: XY) -> float:
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    return side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0


def _area(loop: list[XY]) -> float:
    """Positive if the loop runs counter-clockwise."""
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(loop, loop[1:] + loop[:1])) / 2
