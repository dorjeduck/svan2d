"""VElement class - the central object that combines renderers and states."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, Callable

import drawsvg as dw

from svan2d.core.point2d import Point2D
from svan2d.primitive import (
    Renderer,
    State,
    get_renderer_instance_for_state,
)
from svan2d.velement.base_velement import _UNSET, BaseVElement, _Unset
from svan2d.velement.builder import BuilderState, KeystateBuilder, KeystateTuple
from svan2d.velement.keystate import KeyState
from svan2d.velement.timeline import Timeline

if TYPE_CHECKING:
    from svan2d.velement.morphing import MorphingConfig


class VElement(BaseVElement, KeystateBuilder):
    """Central object that combines a renderer with its state(s).

    Can be used for static rendering (single state) or animation (keystates).
    Uses chainable methods for animation construction. All methods return new
    instances (immutable pattern).

    Examples:
        # Static element
        element = VElement(state=static_state)

        # Animation with chainable methods
        element = (
            VElement()
            .renderer(CircleRenderer())
            .keystate(start_state, at=0.0)
            .transition(easing_dict={"pos": easing.in_out})
            .keystate(end_state, at=1.0)
        )

        # Multiple keystates with automatic timing
        element = VElement().keystates([s1, s2, s3])
    """

    # Class-level marker checked by VScene to gate the frozen-render fast path
    # without colliding with MagicMock's auto-attribute behavior in tests.
    _HAS_FREEZE_CACHE = True

    __slots__ = (
        "_renderer",
        "_skia_renderer",
        "mask_element",
        "clip_elements",
        "_shape_list_cache",
        "_builder",
        "_compiled",
        "_cache_frame_time",
        "_cache_state",
        "_cache_rendered_state",
        "_cache_rendered",
        "_frozen_render",
        "_frozen_state",
        "_frozen_from",
        "_element_easing",
    )

    def __init__(
        self,
        renderer: Renderer | None = None,
        state: State | None = None,
        *,
        skia_renderer: "object | None" = None,
        # Private params for _replace - don't use directly
        _builder: BuilderState | None = None,
        _clip_elements: list["VElement"] | None = None,
        _mask_element: "VElement | None" = None,
    ) -> None:
        self._renderer = renderer
        # Optional element-level Skia renderer (used only by the Skia backend).
        self._skia_renderer = skia_renderer

        # Clip/mask elements
        self.mask_element: VElement | None = _mask_element
        self.clip_elements: list[VElement] = (
            _clip_elements if _clip_elements is not None else []
        )

        # Shape list matching cache for multi-shape morphing
        self._shape_list_cache: dict[
            tuple[str, int], tuple[list[State], list[State]]
        ] = {}

        # Builder state and the timeline compiled from it (see KeystateBuilder)
        self._builder: BuilderState = (
            _builder if _builder is not None else BuilderState()
        )
        self._compiled: Timeline | None = None

        # Per-frame caches. Hit when the same frame_time is requested twice
        # (e.g. get_frame + render_state in the same VScene pass) or when a
        # static element's state is identical to the previous frame.
        self._cache_frame_time: float | None = None
        self._cache_state: State | None = None
        self._cache_rendered_state: State | None = None
        self._cache_rendered: dw.DrawingElement | None = None

        # Frozen render: set once an element produces a state with is_final=True,
        # valid from that time (_frozen_from) on. Cleared by _replace.
        self._frozen_render = None
        self._frozen_state = None
        self._frozen_from = None

        # Remaps the animation time before the element is evaluated; see
        # element_easing().
        self._element_easing: Callable[[float], float] | None = None

        # Handle static state convenience parameter
        if state is not None:
            self._builder = self.keystate(state)._builder

    def _replace(
        self,
        *,
        renderer: Renderer | None = None,
        clip_elements: list["VElement"] | None = None,
        mask_element: VElement | None | _Unset = _UNSET,
        builder: BuilderState | None = None,
        element_easing: Callable[[float], float] | None | _Unset = _UNSET,
    ) -> "VElement":
        """Return a new VElement with specified attributes replaced.

        ``mask_element`` uses ``_UNSET`` sentinel so that explicit ``None``
        (remove mask) is distinguishable from "not provided".
        """
        new = VElement.__new__(VElement)
        new._renderer = renderer if renderer is not None else self._renderer
        new._skia_renderer = self._skia_renderer
        new.mask_element = self.mask_element if mask_element is _UNSET else mask_element
        new.clip_elements = (
            clip_elements if clip_elements is not None else self.clip_elements.copy()
        )
        new._shape_list_cache = {}
        new._builder = builder if builder is not None else self._builder
        new._compiled = None
        new._cache_frame_time = None
        new._cache_state = None
        new._cache_rendered_state = None
        new._cache_rendered = None
        new._frozen_render = None
        new._frozen_state = None
        new._frozen_from = None
        new._element_easing = (
            self._element_easing if element_easing is _UNSET else element_easing
        )
        return new

    def element_easing(self, easing: Callable[[float], float] | None) -> "VElement":
        """Remap the animation time this element is evaluated at.

        The element's counterpart of VElementGroup's group_easing: ``easing``
        takes the scene's t and returns the t the element's keystates or
        frame_fn see, clips and masks included. None removes it.
        """
        return self._replace(element_easing=easing)

    def _replace_builder(self, new_builder: BuilderState) -> "VElement":
        """Return a new VElement with the updated builder state."""
        return self._replace(builder=new_builder)

    # =========================================================================
    # VElement-specific builder methods
    # =========================================================================

    def renderer(self, renderer: Renderer) -> "VElement":
        """Set the renderer for this element. Returns new VElement."""
        return self._replace(renderer=renderer)

    def skia_renderer(self, skia_renderer: object) -> "VElement":
        """Set the element-level Skia renderer (Skia backend only). Returns new VElement."""
        new = self._replace()
        new._skia_renderer = skia_renderer
        return new

    def clip(self, velement: "VElement") -> "VElement":
        """Add a clip element. Can be called multiple times. Returns new VElement."""
        return self._replace(clip_elements=self.clip_elements + [velement])

    def mask(self, velement: "VElement") -> "VElement":
        """Set the mask element. Returns new VElement."""
        return self._replace(mask_element=velement)

    @property
    def base_state(self) -> State:
        """Return the state of the first keystate.

        Useful when rebuilding a still-image VElement as an animated one —
        extract the base state, then construct a new VElement with animation keystates.
        """
        if not self._builder.keystates:
            raise RuntimeError("VElement has no keystates.")
        return self._builder.keystates[0].state

    def segment(self, segment_result: list[KeyState]) -> "VElement":
        """Add keystates from a segment function result. Returns new VElement."""
        # Build new keystates tuple
        new_keystates = self._builder.keystates + tuple(
            KeystateTuple(
                ks.state,
                ks.outgoing_state,
                ks.time,
                ks.transition_config,
                ks.render_index,
            )
            for ks in segment_result
        )
        return self._replace(builder=replace(self._builder, keystates=new_keystates))

    # =========================================================================
    # Rendering
    # =========================================================================

    def render(self) -> dw.DrawingElement | None:
        """Render the element in its initial state."""
        return self.render_at_frame_time(0.0)

    def render_at_frame_time(
        self, t: float, drawing: dw.Drawing | None = None
    ) -> dw.DrawingElement | None:
        """Render the element at a specific animation time."""
        t = self._local_time(t)
        if self._is_frozen_at(t):
            return self._frozen_render

        interpolated_state = self._timeline.state_at(t)
        if interpolated_state is None:
            return None

        # Apply clips/masks
        if self.mask_element or self.clip_elements:
            interpolated_state = self._apply_velement_clips(interpolated_state, t)

        renderer = self._renderer or get_renderer_instance_for_state(interpolated_state)
        return renderer.render(interpolated_state, drawing=drawing)

    def get_frame(self, t: float) -> State | None:
        """Get the interpolated state at a specific time."""
        t = self._local_time(t)
        # Intra-frame cache: same t requested twice in one scene pass reuses
        # the previously computed state instead of re-running interpolation.
        if self._cache_frame_time is not None and self._cache_frame_time == t:
            return self._cache_state
        state = self._timeline.state_at(t)
        if state is not None and (self.mask_element or self.clip_elements):
            state = self._apply_velement_clips(state, t)
        self._cache_frame_time = t
        self._cache_state = state
        return state

    def render_state(
        self, state: State, drawing: dw.Drawing | None = None
    ) -> dw.DrawingElement | None:
        """Render a pre-computed state directly (avoids re-interpolation).

        Cross-frame cache: if *state* is the same instance as the previously
        rendered state, or compares equal, the cached rendered element is
        returned. Only an element that added no defs to its drawing is kept:
        one that did (clip, mask, filter, shape with holes) refers to them by
        ID, and another drawing doesn't have them.
        """
        if state is None:
            return None

        cached_prev = self._cache_rendered_state
        cached_rendered = self._cache_rendered
        if cached_rendered is not None and cached_prev is not None:
            if state is cached_prev or state == cached_prev:
                return cached_rendered

        renderer = self._renderer or get_renderer_instance_for_state(state)
        num_defs = len(drawing.other_defs) if drawing is not None else 0
        rendered = renderer.render(state, drawing=drawing)

        if drawing is not None and len(drawing.other_defs) == num_defs:
            self._cache_rendered_state = state
            self._cache_rendered = rendered
        else:
            self._cache_rendered_state = None
            self._cache_rendered = None

        return rendered

    def is_animatable(self) -> bool:
        """Check if this element can be animated."""
        return self._timeline.is_animatable

    # =========================================================================
    # Internal helpers
    # =========================================================================

    def _local_time(self, t: float) -> float:
        """The time this element is evaluated at when its scene or group is at `t`."""
        return self._element_easing(t) if self._element_easing is not None else t

    def _apply_velement_clips(self, state: State, t: float) -> State:
        """Resolve VElement-level clip/mask references into state-level fields at time *t*."""
        mask_state_at_t = self.mask_element.get_frame(t) if self.mask_element else None
        clip_states_at_t = None

        if self.clip_elements:
            clip_states_at_t = [
                frame
                for frame in (elem.get_frame(t) for elem in self.clip_elements)
                if frame is not None
            ]

        return replace(
            state,
            mask_state=mask_state_at_t if mask_state_at_t is not None else state.mask_state,
            clip_states=clip_states_at_t if clip_states_at_t is not None else state.clip_states,
        )

    def _ensure_shapes_matched(
        self,
        field_name: str,
        segment_idx: int,
        states1: list[State],
        states2: list[State],
    ) -> tuple[list[State], list[State]]:
        """Cache M→N shape matching per (field, segment) so it's only computed once."""
        cache_key = (field_name, segment_idx)

        if cache_key in self._shape_list_cache:
            return self._shape_list_cache[cache_key]

        from svan2d.transition.align_vertices import _get_mapper_from_config

        mapper = _get_mapper_from_config()
        matches = mapper.map(states1, states2, lambda s: s.pos or Point2D(0, 0))

        # Build matched state lists from matches
        matched_states1 = []
        matched_states2 = []
        for match in matches:
            if match.is_morph:
                matched_states1.append(match.start)
                matched_states2.append(match.end)
            elif match.is_destruction:
                matched_states1.append(match.start)
                matched_states2.append(match.start)  # Morph to self (will fade out)
            elif match.is_creation:
                matched_states1.append(match.end)  # Morph from self (will fade in)
                matched_states2.append(match.end)

        result = (matched_states1, matched_states2)
        self._shape_list_cache[cache_key] = result
        return result
