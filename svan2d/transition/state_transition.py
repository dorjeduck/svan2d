"""The way from one state to another, prepared once and then asked for every frame.

What the frames of a transition share is worked out when it is first needed and
kept: which fields differ, which shapes belong together and how their outlines
line up. A field that holds states has a transition of its own, so a shape in a
list, a clip or a mask goes the same way as one that stands alone.
"""

from __future__ import annotations

from dataclasses import fields, replace
from functools import cached_property
from typing import TYPE_CHECKING, Any, Callable, NamedTuple

from svan2d.core.scalar_functions import step
from svan2d.primitive.state.base import State
from svan2d.primitive.state.base_vertex import VertexState
from svan2d.transition import easing as easings
from svan2d.transition.align_vertices import get_aligned_vertices
from svan2d.transition.easing_resolver import EasingFunction, scalar_t
from svan2d.transition.mapping import GreedyMapper, Mapper
from svan2d.transition.vertex_alignment import VertexAligner

if TYPE_CHECKING:
    from svan2d.transition.interpolation_engine import InterpolationEngine


class _Change(NamedTuple):
    """A field that differs between the two states."""

    name: str
    start: Any
    end: Any
    easing: EasingFunction | None  # None: switches halfway
    transition: StateTransition | StateListTransition | None  # if it holds states


class StateTransition:
    """From one state to another."""

    def __init__(
        self,
        engine: InterpolationEngine,
        start: State,
        end: State,
        *,
        easing: EasingFunction | None = None,
        easing_dict: dict[str, EasingFunction] | None = None,
        interpolation_dict: dict[str, Callable] | None = None,
        mapper: Mapper | None = None,
        vertex_aligner: VertexAligner | None = None,
        exact_rotation: bool = False,
        state_interpolation: Callable[[State, State, Any], State] | None = None,
        skipped_fields: frozenset[str] = frozenset(),
    ) -> None:
        """
        Args:
            engine: Blends the single values
            start: State at t=0
            end: State at t=1
            easing: Easing of all fields
            easing_dict: Easing per field, before `easing`
            interpolation_dict: Own function per field: (start, end, t) -> value
            mapper: Matches states in lists and holes in shapes
            vertex_aligner: Lines up the outlines of two different shapes
            exact_rotation: Rotation goes the whole way, not the short one
            state_interpolation: Own function for the whole state, instead of
                everything else: (start, end, t) -> State
            skipped_fields: Fields that something else takes care of
        """
        self._engine = engine
        self._start = start
        self._end = end
        self._easing = easing
        self._easing_dict = easing_dict
        self._interpolation_dict = interpolation_dict
        self._mapper = mapper
        self._vertex_aligner = vertex_aligner
        self._exact_rotation = exact_rotation
        self._state_interpolation = state_interpolation
        self._skipped_fields = skipped_fields

    def at(self, t: float) -> State:
        """The state at `t`, from 0 to 1."""
        start, end = self._ends

        if self._state_interpolation is not None:
            eased_t = self._easing(t) if self._easing else t
            return self._state_interpolation(start, end, eased_t)

        if start is end and self._interpolation_dict is None:
            return start

        values = {}
        for change in self._changes:
            if change.easing is None:
                values[change.name] = step(change.start, change.end, t)
                continue
            eased_t = change.easing(t)
            if change.transition is not None:
                values[change.name] = change.transition.at(scalar_t(eased_t))
                continue
            values[change.name] = self._engine.interpolate_value(
                start,
                end,
                change.name,
                change.start,
                change.end,
                eased_t,
                self._interpolation_dict,
                exact_rotation=self._exact_rotation,
            )

        # Still changing, whatever the ends say
        return replace(start if t < 0.5 else end, **values, is_final=False)

    @cached_property
    def _ends(self) -> tuple[State, State]:
        """The two states, with outlines that line up if one shape becomes
        another."""
        start, end = self._start, self._end
        if not (
            isinstance(start, VertexState)
            and isinstance(end, VertexState)
            and start.need_morph(end)
        ):
            return start, end
        contours1, contours2 = get_aligned_vertices(
            start, end, vertex_aligner=self._vertex_aligner, mapper=self._mapper
        )
        start = replace(start, _aligned_contours=contours1)
        end = replace(end, _aligned_contours=contours2)
        return _fill_to_fade(start, end), _fill_to_fade(end, start)

    @cached_property
    def _changes(self) -> list[_Change]:
        """The fields that differ, and those with a function of their own."""
        start, end = self._ends
        own = self._interpolation_dict or {}
        names = dict.fromkeys([field.name for field in fields(start)] + list(own))
        changes = []
        for name in names:
            # is_final only marks a state that stays as it is
            if name == "is_final" or name in self._skipped_fields:
                continue
            start_value = getattr(start, name)
            if not hasattr(end, name):
                continue
            if start_value != getattr(end, name) or name in own:
                changes.append(self._change(name, start, end))
        return changes

    def _change(self, name: str, start: State, end: State) -> _Change:
        start_value, end_value = getattr(start, name), getattr(end, name)
        if name in start.NON_INTERPOLATABLE_FIELDS:
            return _Change(name, start_value, end_value, None, None)
        return _Change(
            name,
            start_value,
            end_value,
            self._engine.easing_resolver.get_easing_for_field(
                name, self._easing_dict, segment_easing=self._easing
            )
            or easings.linear,
            self._engine.transition_between(
                start_value, end_value, self._mapper, self._vertex_aligner
            ),
        )


def _fill_to_fade(state: VertexState, other: VertexState) -> VertexState:
    """The state so that its fill fades: an open shape has none, and stands
    there with the color of the closed one it becomes, or comes from."""
    if state.closed:
        return state
    return replace(
        state,
        fill_color=other.fill_color if other.closed else state.fill_color,
        fill_opacity=0,
    )


class StateListTransition:
    """From one list of states to another, of any two lengths.

    The mapper says which states belong together. One without a partner fades
    in or out where it is.
    """

    def __init__(
        self,
        engine: InterpolationEngine,
        starts: list[State],
        ends: list[State],
        mapper: Mapper | None = None,
        vertex_aligner: VertexAligner | None = None,
    ) -> None:
        self._engine = engine
        self._starts = starts
        self._ends = ends
        self._mapper = mapper
        self._vertex_aligner = vertex_aligner

    def at(self, t: float) -> list[State]:
        """The states at `t`."""
        states = (self._member_at(t, *member) for member in self._members)
        return [state for state in states if state is not None]

    @cached_property
    def _members(
        self,
    ) -> list[tuple[State | None, State | None, StateTransition | None]]:
        """Start, end and, if there are both, the transition between them."""
        mapper = self._mapper or GreedyMapper()
        matches = mapper.map(self._starts, self._ends, lambda s: s.pos)
        return [
            (match.start, match.end, self._transition(match.start, match.end))
            for match in matches
        ]

    def _transition(
        self, start: State | None, end: State | None
    ) -> StateTransition | None:
        if start is None or end is None:
            return None
        return StateTransition(
            self._engine,
            start,
            end,
            mapper=self._mapper,
            vertex_aligner=self._vertex_aligner,
        )

    @staticmethod
    def _member_at(
        t: float,
        start: State | None,
        end: State | None,
        transition: StateTransition | None,
    ) -> State | None:
        if t <= 0.0:
            return start
        if t >= 1.0:
            return end
        if transition is not None:
            return transition.at(t)
        if start is not None:
            return _faded(start, 1.0 - t)
        assert end is not None
        return _faded(end, t)


def _faded(state: State, factor: float) -> State:
    """The state with a part of its opacity, which covers fill and stroke."""
    return replace(state, opacity=state.opacity * factor)
