"""Shared builder mixin for VElement and VElementGroup."""

from __future__ import annotations

import copy
from dataclasses import dataclass, field, replace
from typing import (
    TYPE_CHECKING,
    Any,
    Callable,
    NamedTuple,
    Sequence,
    TypeVar,
)

from svan2d.primitive.state.base import State
from svan2d.velement.keystate import KeyState
from svan2d.velement.keystate_parser import (
    AttributeKeyStatesDict,
    parse_attribute_keystates,
    parse_element_keystates,
)
from svan2d.velement.timeline import FrameFnTimeline, KeystateTimeline, Timeline
from svan2d.velement.transition import (
    EasingFunction,
    TransitionConfig,
    merge_transitions,
)

if TYPE_CHECKING:
    from svan2d.velement.morphing import MorphingConfig

T = TypeVar("T", bound="KeystateBuilder")

class KeystateTuple(NamedTuple):
    state: State
    outgoing_state: State | None
    time: float | None
    transition_config: TransitionConfig | None
    render_index: int | None


@dataclass(frozen=True)
class BuilderState:
    """All that the chainable builder methods have said about an element (immutable)."""

    keystates: tuple[KeystateTuple, ...] = field(default_factory=tuple)
    pending_transition: TransitionConfig | None = None
    default_transition: TransitionConfig | None = None
    interpolation_dict: dict[str, Any] | None = None
    attribute_easing: dict[str, EasingFunction] | None = None
    attribute_keystates: AttributeKeyStatesDict | None = None
    frame_fn: Callable | None = None
    frame_base_state: Any = None

    def with_keystate(self, keystate: KeystateTuple) -> "BuilderState":
        """Return new BuilderState with keystate added."""
        return replace(
            self,
            keystates=self.keystates + (keystate,),
            pending_transition=None,  # Reset pending after adding keystate
        )

    def with_last_keystate_updated(
        self, transition: TransitionConfig | None
    ) -> "BuilderState":
        """Return new BuilderState with last keystate's transition updated."""
        if not self.keystates:
            return self

        updated_keystate = self.keystates[-1]._replace(transition_config=transition)
        return replace(
            self,
            keystates=self.keystates[:-1] + (updated_keystate,),
            pending_transition=None,
        )

    def compile(self) -> Timeline:
        """The timeline this describes. The description itself stays as it is.

        Raises:
            ValueError: If there is neither a keystate nor a frame_fn, if the
                keystates don't fit together, or if a frame_fn has both
                keystates and a base_state
        """
        if self.frame_fn is None:
            return self._compile_keystates()
        if not self.keystates:
            return FrameFnTimeline(self.frame_fn, self.frame_base_state)
        if self.frame_base_state is not None:
            raise ValueError(
                "frame_fn gets its state from the keystates of the element, so it "
                "takes no base_state. Leave out one of the two."
            )
        return FrameFnTimeline(self.frame_fn, beneath=self._compile_keystates())

    def _compile_keystates(self) -> KeystateTimeline:
        """The timeline of the keystates alone."""
        self._validate()

        # Auto-expand: single keystate with implicit time → duplicate to span [0, 1].
        # VElement(state=s) should persist across entire timeline, not just t=0.
        # Explicit at= is preserved (user intentionally pinned to one time point).
        keystates = self.keystates
        if len(keystates) == 1 and keystates[0].time is None:
            keystates = keystates * 2

        # Parse attribute keystates into per-field timelines
        attribute_timelines = {}
        for field_name, timeline in (self.attribute_keystates or {}).items():
            if not timeline:
                raise ValueError(f"Empty timeline for field '{field_name}'")
            attribute_timelines[field_name] = parse_attribute_keystates(timeline)

        return KeystateTimeline(
            parse_element_keystates([self._to_keystate(ks) for ks in keystates]),
            attribute_timelines,
            self.attribute_easing,
        )

    def _validate(self) -> None:
        """Raise ValueError if the keystates can't make a timeline."""
        if len(self.keystates) < 1:
            raise ValueError(
                "Element requires at least 1 keystate. Use .keystate() to add states."
            )

        # Validate compatible state types (ShapeCollectionState cannot mix with others)
        from svan2d.primitive.state.state_collection import StateCollectionState

        for ks1, ks2 in zip(self.keystates, self.keystates[1:]):
            is_collection1 = isinstance(ks1.state, StateCollectionState)
            is_collection2 = isinstance(ks2.state, StateCollectionState)

            if is_collection1 != is_collection2:
                type1 = type(ks1.state).__name__
                type2 = type(ks2.state).__name__
                raise ValueError(
                    f"Cannot chain {type1} with {type2}. "
                    f"ShapeCollectionState must be in a separate VElement. "
                    f"Use adjacent time ranges (e.g., individual shapes at=0.0-0.4, "
                    f"collection at=0.4-0.7) in separate VElements."
                )

        # Check for orphan transition after last keystate
        if self.pending_transition is not None:
            raise ValueError(
                "transition() after the last keystate has no effect. "
                "Remove the trailing transition() call."
            )

    def _to_keystate(self, keystate: KeystateTuple) -> KeyState:
        """The keystate with the element-level interpolation in its transition."""
        transition_config = keystate.transition_config
        if self.interpolation_dict is not None:
            # Segment path takes precedence, element path fills gaps
            element_config = TransitionConfig(
                interpolation_dict=self.interpolation_dict
            )
            transition_config = (
                merge_transitions(element_config, transition_config)
                if transition_config is not None
                else element_config
            )
        return KeyState(
            state=keystate.state,
            time=keystate.time,
            transition_config=transition_config,
            outgoing_state=keystate.outgoing_state,
            render_index=keystate.render_index,
        )


class KeystateBuilder:
    """Mixin providing chainable builder methods for animation construction.

    The builder state is the element's description, and rendering never changes
    it. What the element shows at each time is the timeline compiled from it.

    Subclasses must:
    - Initialize self._builder = BuilderState() in __init__
    - Initialize self._compiled = None in __init__
    - Extend _replace() if they have lists, which a copy must not share
    """

    _builder: BuilderState
    _compiled: Timeline | None

    @property
    def _timeline(self) -> Timeline:
        """The element's timeline, compiled when it is first needed."""
        if self._compiled is None:
            self._compiled = self._compile()
        return self._compiled

    def _compile(self) -> Timeline:
        return self._builder.compile()

    @property
    def last_keystate(self) -> KeyState | None:
        """The last keystate as it was given: its time is None if that was left
        open. None if there is no keystate."""
        keystates = self._builder.keystates
        return self._builder._to_keystate(keystates[-1]) if keystates else None

    def _replace(self: T, **changes: Any) -> T:
        """A copy with the given attributes changed, and no timeline yet."""
        new = copy.copy(self)
        new._compiled = None
        for name, value in changes.items():
            setattr(new, name, value)
        return new

    def _replace_builder(self: T, new_builder: BuilderState) -> T:
        """A copy with the updated builder state."""
        return self._replace(_builder=new_builder)

    def keystate(
        self: T,
        state: State | list[State],
        at: float | None = None,
        render_index: int | None = 0,
    ) -> T:
        """Add a keystate at the specified time.

        Args:
            state: State for this keystate, or a 2-element list [incoming_state, outgoing_state]
                   for dual-state keystates. When using dual-state:
                   - state[0]: interpolation target coming IN
                   - state[1]: interpolation source going OUT
            at: Time position (0.0-1.0), or None for auto-timing
            render_index: Which state to render at exactly this time (0 or 1, default 0).
                          Only applicable for dual-state keystates.

        Returns:
            New instance with keystate added
        """
        # Parse dual-state format
        incoming_state: State
        outgoing_state: State | None = None

        if isinstance(state, list):
            if len(state) != 2:
                raise ValueError(
                    f"Dual-state keystate requires exactly 2 states, got {len(state)}"
                )
            if not isinstance(state[0], State) or not isinstance(state[1], State):
                raise TypeError(
                    "Both elements of dual-state list must be State instances"
                )
            incoming_state = state[0]
            outgoing_state = state[1]
        else:
            incoming_state = state
            if render_index not in (0, None):
                raise ValueError(
                    "render_index=1 can only be used with dual-state keystates"
                )

        # Build new builder state
        new_builder = self._builder

        # Attach transition to previous keystate (explicit or default)
        if len(new_builder.keystates) > 0:
            transition_to_apply = (
                new_builder.pending_transition or new_builder.default_transition
            )

            if transition_to_apply is not None:
                new_builder = new_builder.with_last_keystate_updated(
                    transition_to_apply
                )

        # Add new keystate
        new_keystate = KeystateTuple(
            incoming_state,
            outgoing_state,
            at,
            None,
            render_index,
        )
        new_builder = new_builder.with_keystate(new_keystate)

        return self._replace_builder(new_builder)

    def keystates(
        self: T,
        states: Sequence[State],
        between: list[float] | None = None,
        extend: bool = False,
        at: list[float] | None = None,
    ) -> T:
        """Add multiple keystates with automatic timing.

        Args:
            states: List of states to add
            between: Time range [start, end] for the states (default [0.0, 1.0])
            extend: If True and time range doesn't cover [0,1], extend with
                    copies of first/last state at 0.0/1.0
            at: Exact times for each state (overrides between if both given)

        Returns:
            New instance with keystates added
        """
        if not states:
            return self

        # Determine times for each state
        if at is not None:
            if len(at) != len(states):
                raise ValueError(
                    f"Length of 'at' ({len(at)}) must match length of 'states' ({len(states)})"
                )
            times = at
            start, end = times[0], times[-1]
        else:
            start, end = between if between else [0.0, 1.0]
            n = len(states)
            if n == 1:
                times = [start]
            else:
                times = [start + (end - start) * i / (n - 1) for i in range(n)]

        # Chain immutably
        result = self

        # Extend with first state at 0.0 if needed
        if extend and start > 0.0:
            result = result.keystate(states[0], at=0.0)

        # Add keystates at calculated times
        for state, t in zip(states, times):
            result = result.keystate(state, at=t)

        # Extend with last state at 1.0 if needed
        if extend and end < 1.0:
            result = result.keystate(states[-1], at=1.0)

        return result

    def transition(
        self: T,
        easing: EasingFunction | None = None,
        easing_dict: dict[str, EasingFunction] | None = None,
        interpolation_dict: dict[str, Any] | None = None,
        morphing_config: "MorphingConfig | None" = None,
        exact_rotation: bool = False,
        state_interpolation: Callable | None = None,
        covers_boundaries: bool = False,
    ) -> T:
        """Configure the transition between the previous and next keystate.

        Multiple consecutive transition() calls merge their configurations.

        Args:
            easing: Blanket easing function applied to all fields. Overridden
                    by easing_dict entries for specific fields.
            easing_dict: Per-field easing functions for this segment
            interpolation_dict: Per-field interpolation functions {field_name: func}
                              - Point2D: (p1, p2, t) -> Point2D
                              - Rotation: (r1, r2, t) -> float
            morphing_config: Morphing configuration for vertex state transitions
            exact_rotation: If True, rotation uses the exact angle value — no shortest-arc optimization. Use to force direction or for multi-revolution rotation.
            state_interpolation: Optional callable (start_state, end_state, t) -> State that
                                bypasses all per-field interpolation. t is raw segment t (0→1).
            covers_boundaries: If True and state_interpolation is set, state_interpolation
                              is called even at exact boundary t (segment start/end) instead
                              of returning the keystate directly.

        Returns:
            New instance with transition configured
        """
        if len(self._builder.keystates) == 0:
            raise ValueError("transition() cannot be called before the first keystate")

        new_transition = merge_transitions(
            self._builder.pending_transition,
            TransitionConfig(
                easing=easing,
                easing_dict=easing_dict,
                interpolation_dict=interpolation_dict,
                morphing_config=morphing_config,
                exact_rotation=exact_rotation,
                state_interpolation=state_interpolation,
                covers_boundaries=covers_boundaries,
            ),
        )
        return self._replace_builder(
            replace(self._builder, pending_transition=new_transition)
        )

    def frame_fn(
        self: T,
        fn: Callable,
        base_state: Any = None,
    ) -> T:
        """Have a function work out the state for every frame.

        For what no transition can say, such as a place that has to be computed.
        What can be said with keystates belongs there: on an element that has
        them, fn is called with the state they give at t, and returns it with
        the computed fields replaced:

            VElement()
            .keystate(hidden, at=0.2)
            .keystate(shown, at=0.4)
            .frame_fn(lambda state, t: replace(state, pos=place_at(t)))

        The element exists where its keystates do; fn isn't called elsewhere.
        Without keystates, fn is called with base_state for every frame.

        Args:
            fn: Callable (state, t: float) -> State.
            base_state: What fn is given on an element without keystates, None if
                left out. With keystates it raises a ValueError, once the element
                is asked for a frame.

        Returns:
            New instance with frame_fn set.
        """
        return self._replace_builder(
            replace(self._builder, frame_fn=fn, frame_base_state=base_state)
        )

    def default_transition(
        self: T,
        easing: EasingFunction | None = None,
        easing_dict: dict[str, EasingFunction] | None = None,
        interpolation_dict: dict[str, Any] | None = None,
        morphing: "MorphingConfig | None" = None,
        state_interpolation: Callable | None = None,
        exact_rotation: bool = False,
        covers_boundaries: bool = False,
    ) -> T:
        """Set default transition parameters for all subsequent segments.

        Args:
            easing: Blanket easing function applied to all fields. Overridden
                    by easing_dict entries for specific fields.
            easing_dict: Per-field easing functions to use as default
            interpolation_dict: Per-field path functions to use as default
            morphing: Morphing configuration to use as default
            state_interpolation: Optional callable (start_state, end_state, t) -> State that
                                bypasses all per-field interpolation. t is raw segment t (0→1).
            exact_rotation: If True, rotation uses the exact angle value, as in transition()
            covers_boundaries: If True, state_interpolation is called at the segment's
                              ends as well, as in transition()

        Returns:
            New instance with default transition set
        """
        new_default = merge_transitions(
            self._builder.default_transition,
            TransitionConfig(
                easing=easing,
                easing_dict=easing_dict,
                interpolation_dict=interpolation_dict,
                morphing_config=morphing,
                exact_rotation=exact_rotation,
                state_interpolation=state_interpolation,
                covers_boundaries=covers_boundaries,
            ),
        )
        return self._replace_builder(
            replace(self._builder, default_transition=new_default)
        )

    def attributes(
        self: T,
        easing_dict: dict[str, EasingFunction] | None = None,
        interpolation_dict: dict[str, Any] | None = None,
        keystates_dict: AttributeKeyStatesDict | None = None,
    ) -> T:
        """Set element-level attribute configuration.

        Args:
            easing_dict: Per-field easing functions {field_name: easing_func}
            interpolation_dict: Per-field path functions {field_name: path_func}
            keystates_dict: Per-field keystate timelines {field_name: [values]}

        Returns:
            New instance with attributes set
        """
        new_builder = self._builder

        if easing_dict is not None:
            new_builder = replace(new_builder, attribute_easing=easing_dict)
        if interpolation_dict is not None:
            new_builder = replace(
                new_builder, interpolation_dict=interpolation_dict
            )
        if keystates_dict is not None:
            new_builder = replace(new_builder, attribute_keystates=keystates_dict)

        return self._replace_builder(new_builder)
