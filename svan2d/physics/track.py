"""The recorded way of an element through a simulation."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TypeAlias

from svan2d.core.point2d import Point2D
from svan2d.primitive.state.base import State
from svan2d.transition import easing
from svan2d.velement.velement import VElement
from svan2d.velement.velement_group import VElementGroup

Element: TypeAlias = VElement | VElementGroup


@dataclass(frozen=True, slots=True)
class Place:
    """Where an element is, and how it is turned there, in degrees."""

    pos: Point2D
    rotation: float


@dataclass(frozen=True)
class Track:
    """Where the simulation took one element, from `start` to `until`.

    Attributes:
        places: Where it was, step by step
        steps: How many steps it took, which needn't be a whole number
        end_velocity: How fast it still was, in pixels per second
        given: The element up to the simulation
        simulated: The element with a last keystate that says how it looks at the end
    """

    places: tuple[Place, ...]
    steps: float
    end_velocity: Point2D
    start: float
    until: float
    given: Element
    simulated: Element

    def place_at(self, share: float) -> Place:
        """Where it is after a `share` of the way in time, from 0 to 1."""
        step = share * self.steps
        i = int(step)
        before, after = self.places[i], self.places[i + 1]
        turn = after.rotation - before.rotation
        return Place(
            before.pos.lerp(after.pos, step - i),
            before.rotation + turn * (step - i),
        )

    @property
    def landed(self) -> State:
        """The element where the simulation left it."""
        state = self.simulated.get_frame(self.until)
        assert state is not None
        end = self.place_at(1.0)
        return replace(state, pos=end.pos, rotation=end.rotation, is_final=False)

    @property
    def element(self) -> Element:
        """The element up to the end of its simulation, ready for more keystates.

        Raises:
            ValueError: If something else decides where the element is, so that it
                isn't drawn where the simulation has it
        """
        element = self.given.transition(
            interpolation_dict={
                "pos": lambda start, end, t: self.place_at(t).pos,
                "rotation": lambda start, end, t: self.place_at(t).rotation,
            },
            # Time is the simulation's own here, whatever easing the element has
            easing_dict={"pos": easing.linear, "rotation": easing.linear},
        ).keystate(self.landed, at=self.until)

        drawn = element.get_frame((self.start + self.until) / 2)
        place = self.place_at(0.5)
        if (
            drawn is None
            or drawn.pos.distance_to(place.pos) > 0.01
            or abs(drawn.rotation - place.rotation) > 0.01
        ):
            raise ValueError(
                "The simulation can't move this element, as something else says "
                "where it is: a frame_fn, or attributes(keystates_dict=...) with "
                "pos or rotation"
            )
        return element
