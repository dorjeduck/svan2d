"""Core state interpolation between keystates."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from svan2d.core.point2d import Point2D
from svan2d.primitive import State, VertexState
from svan2d.velement.attribute_timeline import AttributeTimelineResolver
from svan2d.velement.vertex_alignment import VertexAligner

if TYPE_CHECKING:
    from svan2d.core.point2d import Points2D
    from svan2d.transition.easing_resolver import EasingResolver
    from svan2d.transition.interpolation_engine import InterpolationEngine
    from svan2d.velement.keystate import KeyState, KeyStates

# Epsilon for floating-point time comparison to handle precision issues
TIME_EPSILON = 1e-9


def _times_equal(t1: float, t2: float) -> bool:
    """Check if two times are approximately equal within epsilon tolerance."""
    return abs(t1 - t2) < TIME_EPSILON


class StateInterpolator:
    """Handles state interpolation between keystates.

    This class encapsulates the core animation logic: finding the right
    segment for a given time and interpolating between keystates.
    """

    def __init__(
        self,
        keystates: "KeyStates",
        attribute_timelines: dict[str, list],
        easing_resolver: "EasingResolver",
        interpolation_engine: "InterpolationEngine",
        vertex_aligner: VertexAligner | None = None,
    ) -> None:
        """Initialize the state interpolator.

        Args:
            keystates: List of keystates for the animation
            attribute_timelines: Parsed per-field timelines (output of parse_attribute_keystates)
            easing_resolver: Easing resolver for field easing
            interpolation_engine: Interpolation engine for state interpolation
            vertex_aligner: Optional vertex aligner for shape morphing
        """
        self.keystates = keystates
        self.attribute_timelines = attribute_timelines
        self.easing_resolver = easing_resolver
        self.interpolation_engine = interpolation_engine
        self.vertex_aligner = vertex_aligner

        # Create timeline resolver
        self.timeline_resolver = AttributeTimelineResolver(
            attribute_timelines, keystates, easing_resolver, interpolation_engine
        )

        # Cache for pre-computed changed fields per segment
        # Key: segment_idx, Value: (changed_field_names, field_values)
        self._changed_fields_cache: dict[int, tuple] = {}

        # Aligned states per morph segment (segments whose rotation changes are
        # aligned for every frame instead)
        self._aligned_segments: dict[int, tuple[State, State]] = {}

        # Reusable vertex buffers, by vertex and hole count
        self._vertex_buffers: dict[
            tuple[int, int], tuple["Points2D", list["Points2D"]]
        ] = {}

        # Per-segment "endpoints are equal" flag. When True, interpolation is a
        # no-op and we can return the endpoint state directly (after field
        # timelines), skipping the heavy create_eased_state path.
        self._segment_is_constant: list[bool] = self._compute_segment_constants()
        self._tail_reaches_end: bool = self._compute_tail_reaches_end()

    def _compute_segment_constants(self) -> list[bool]:
        """Precompute which segments have identical endpoint states.

        Frozen State dataclass `__eq__` is field-wise and cheap. When both
        endpoints are equal, create_eased_state would return the same state,
        so we can skip interpolation entirely at runtime.

        The fast path is disabled when the segment carries custom interpolation
        overrides (``interpolation_dict`` or ``state_interpolation``), because
        those callbacks are contractually called on every frame regardless of
        whether the endpoint values happen to be equal.
        """
        n = len(self.keystates)
        if n < 2:
            return []
        result = [False] * (n - 1)
        for i in range(n - 1):
            ks1 = self.keystates[i]
            ks2 = self.keystates[i + 1]
            tc = ks1.transition_config
            if tc is not None and (
                tc.interpolation_dict or tc.state_interpolation is not None
            ):
                continue
            state1 = ks1.outgoing_state if ks1.outgoing_state is not None else ks1.state
            state2 = ks2.state
            try:
                result[i] = state1 == state2
            except Exception:
                result[i] = False
        return result

    def _compute_tail_reaches_end(self) -> bool:
        """True iff the last segment's incoming state is shown up to t=1.

        Not so when the element ends earlier, or when its last keystate shows
        its outgoing state or nothing at all.
        """
        if not self.keystates:
            return False
        last = self.keystates[-1]
        assert last.time is not None
        return last.render_index == 0 and _times_equal(last.time, 1.0)

    def _align_morph(
        self,
        i: int,
        ks1: "KeyState",
        state1: State,
        state2: State,
        segment_t: float,
        rotating: bool,
    ) -> tuple[State, State]:
        """The states of morph segment i with aligned contours: aligned once per
        segment, or for every frame when the rotation changes."""
        assert self.vertex_aligner is not None
        assert isinstance(state1, VertexState) and isinstance(state2, VertexState)
        config = ks1.transition_config.morphing_config if ks1.transition_config else None
        if rotating:
            return self.vertex_aligner.align_rotating(state1, state2, config, segment_t)
        if i not in self._aligned_segments:
            self._aligned_segments[i] = self.vertex_aligner.align(state1, state2, config)
        return self._aligned_segments[i]

    def _get_vertex_buffer(
        self, num_verts: int, num_vertex_loops: int
    ) -> tuple["Points2D", list["Points2D"]]:
        """Get or create reusable vertex buffer, keyed by (vertex_count, hole_count) to avoid per-frame allocation."""
        key = (num_verts, num_vertex_loops)
        if key not in self._vertex_buffers:
            outer_buffer = [Point2D(0.0, 0.0) for _ in range(num_verts)]
            hole_buffers = [
                [Point2D(0.0, 0.0) for _ in range(num_verts)]
                for _ in range(num_vertex_loops)
            ]
            self._vertex_buffers[key] = (outer_buffer, hole_buffers)

        return self._vertex_buffers[key]

    def _attribute_timelines_settled_at(self, t: float) -> bool:
        """True iff no attribute timeline produces a value change after time t.

        The keystate parser extends every timeline to anchor at 0.0 and 1.0
        (see keystate_parser docstring), so the last tuple's time is typically
        1.0. We scan each timeline for the latest tuple whose value differs
        from the timeline's tail value — past that time the value is constant.
        """
        for tl in self.attribute_timelines.values():
            if not tl:
                continue
            tail_value = tl[-1][1]
            settle_time = tl[0][0]
            for i in range(len(tl) - 1, -1, -1):
                if tl[i][1] != tail_value:
                    settle_time = tl[i + 1][0]
                    break
            if t < settle_time:
                return False
        return True

    def get_state_at_time(self, t: float) -> State | None:
        """Get the interpolated state at a specific time.

        Returns None if t is outside the element's keystate timeline range.
        This implements the element existence model: elements only exist
        within their defined keystate timeline.

        Args:
            t: Animation time (0.0 to 1.0)

        Returns:
            Interpolated state, or None if t is outside the timeline.
        """
        if not self.keystates:
            return None

        # Existence check: element only exists within its keystate range
        first_time = self.keystates[0].time
        last_time = self.keystates[-1].time
        assert first_time is not None and last_time is not None

        if t < first_time - TIME_EPSILON or t > last_time + TIME_EPSILON:
            return None

        # Handle edge case: at first keystate or single keystate
        if _times_equal(t, first_time) or len(self.keystates) == 1:
            ks = self.keystates[0]
            # If covers_boundaries is set on this segment's transition,
            # skip the direct keystate return and fall through to interpolation
            tc = ks.transition_config
            if not (
                tc is not None
                and tc.covers_boundaries
                and tc.state_interpolation is not None
                and len(self.keystates) > 1
            ):
                if ks.render_index is None:
                    return None  # Don't render
                if ks.render_index == 1:
                    assert (
                        ks.outgoing_state is not None
                    )  # Guaranteed by KeyState validation
                    base_state = ks.outgoing_state
                else:
                    base_state = ks.state
                return self.timeline_resolver.apply_field_timelines(base_state, t)

        # Find the segment containing time t using binary search
        num_keystates = len(self.keystates)

        lo, hi = 0, num_keystates - 1
        segment_idx = None
        while lo < hi:
            mid = (lo + hi) // 2
            mid_time = self.keystates[mid].time
            assert mid_time is not None
            if mid_time <= t:
                if mid == num_keystates - 1:
                    segment_idx = mid
                    break
                next_time = self.keystates[mid + 1].time
                assert next_time is not None
                if next_time >= t:
                    segment_idx = mid
                    break
                lo = mid + 1
            else:
                hi = mid

        if segment_idx is None:
            segment_idx = lo

        # Check if t exactly matches a keystate at segment boundaries
        # Important for dual-state keystates: render based on render_index
        # Skip this check when covers_boundaries is set on the segment's transition
        segment_tc = self.keystates[segment_idx].transition_config
        skip_boundary = (
            segment_tc is not None
            and segment_tc.covers_boundaries
            and segment_tc.state_interpolation is not None
        )
        if not skip_boundary:
            for idx in (segment_idx, segment_idx + 1):
                if idx >= num_keystates:
                    continue
                ks = self.keystates[idx]
                if ks.time is not None and _times_equal(ks.time, t):
                    if ks.render_index is None:
                        return None  # Don't render
                    if ks.render_index == 1:
                        assert (
                            ks.outgoing_state is not None
                        )  # Guaranteed by KeyState validation
                        rendered_state = ks.outgoing_state
                    else:
                        rendered_state = ks.state
                    return self.timeline_resolver.apply_field_timelines(rendered_state, t)

        # Process only the found segment
        for i in [segment_idx] if segment_idx < num_keystates - 1 else []:
            ks1 = self.keystates[i]
            ks2 = self.keystates[i + 1]

            t1 = ks1.time
            t2 = ks2.time
            # Use outgoing_state for segment source if available
            state1 = ks1.outgoing_state or ks1.state
            state2 = ks2.state
            assert t1 is not None and t2 is not None

            # Constant-segment fast path: endpoints equal → interpolation is a
            # no-op. Skip vertex alignment and create_eased_state entirely.
            if self._segment_is_constant[i]:
                # If this is the final segment, it is shown up to t=1 and every
                # attribute timeline has settled (no later value change), the
                # element is provably static for the rest of the timeline —
                # stamp the cache marker.
                if (
                    i == num_keystates - 2
                    and self._tail_reaches_end
                    and self._attribute_timelines_settled_at(t)
                ):
                    if not state1.is_final:
                        state1 = replace(state1, is_final=True)
                return self.timeline_resolver.apply_field_timelines(state1, t)

            if t1 <= t <= t2:
                # Handle coincident keystates
                if _times_equal(t1, t2):
                    return self.timeline_resolver.apply_field_timelines(state2, t)

                # Interpolate between keystates
                segment_t = (t - t1) / (t2 - t1)

                # Align the vertices of a morph (if aligner provided)
                rotating_morph = False
                if self.vertex_aligner and self.vertex_aligner.is_morph(state1, state2):
                    rotating_morph = state1.rotation != state2.rotation
                    state1, state2 = self._align_morph(
                        i, ks1, state1, state2, segment_t, rotating_morph
                    )

                # Get vertex buffer for optimized interpolation (if available)
                vertex_buffer = None
                if isinstance(state1, VertexState) and isinstance(state2, VertexState):
                    num_verts = (
                        len(state1._aligned_contours.outer.vertices)
                        if state1._aligned_contours
                        else 0
                    )
                    num_vertex_loops = (
                        len(state1._aligned_contours.holes)
                        if (state1._aligned_contours and state1._aligned_contours.holes)
                        else 0
                    )
                    if num_verts > 0:
                        vertex_buffer = self._get_vertex_buffer(
                            num_verts, num_vertex_loops
                        )

                # Get or compute changed fields for this segment (lazy field interpolation)
                attr_fields = set(self.attribute_timelines.keys())
                changed_fields = self._changed_fields_cache.get(i)
                if changed_fields is None:
                    changed_fields = self.interpolation_engine.compute_changed_fields(
                        state1, state2, attr_fields
                    )
                    # The cache holds values, and the contours of a rotating
                    # morph are new in every frame
                    if not rotating_morph:
                        self._changed_fields_cache[i] = changed_fields

                interpolated_state = self.interpolation_engine.create_eased_state(
                    state1,
                    state2,
                    segment_t,
                    segment_easing_overrides=(
                        ks1.transition_config.easing_dict
                        if ks1.transition_config
                        else None
                    ),
                    attribute_keystates_fields=attr_fields,
                    segment_easing=(
                        ks1.transition_config.easing
                        if ks1.transition_config
                        else None
                    ),
                    vertex_buffer=vertex_buffer,
                    segment_interpolation_config=(
                        ks1.transition_config.interpolation_dict
                        if ks1.transition_config
                        else None
                    ),
                    morphing_config=(
                        ks1.transition_config.morphing_config
                        if ks1.transition_config
                        else None
                    ),
                    changed_fields=changed_fields,
                    exact_rotation=(
                        ks1.transition_config.exact_rotation
                        if ks1.transition_config
                        else False
                    ),
                    state_interpolation=(
                        ks1.transition_config.state_interpolation
                        if ks1.transition_config
                        else None
                    ),
                )

                return self.timeline_resolver.apply_field_timelines(interpolated_state, t)

        # At or past final keystate
        final_ks = self.keystates[-1]
        if final_ks.render_index is None:
            return None  # Don't render
        if final_ks.render_index == 1:
            assert (
                final_ks.outgoing_state is not None
            )  # Guaranteed by KeyState validation
            final_state = final_ks.outgoing_state
        else:
            final_state = final_ks.state

        # Mark as final iff every attribute timeline has settled (no later
        # value change) at this time.
        if self._attribute_timelines_settled_at(t) and not final_state.is_final:
            final_state = replace(final_state, is_final=True)
        return self.timeline_resolver.apply_field_timelines(final_state, t)
