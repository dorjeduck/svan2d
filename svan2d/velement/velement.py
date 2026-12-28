"""VElement class - the central object that combines renderers and states."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, Any, Callable

import drawsvg as dw

from svan2d.primitive import (
    Renderer,
    State,
    get_renderer_instance_for_state,
)
from svan2d.velement.base_velement import BaseVElement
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

        # Builder state and the timeline compiled from it (see KeystateBuilder)
        self._builder: BuilderState = (
            _builder if _builder is not None else BuilderState()
        )
        self._compiled: Timeline | None = None

        # Remaps the animation time before the element is evaluated; see
        # element_easing().
        self._element_easing: Callable[[float], float] | None = None

        # Handle static state convenience parameter
        if state is not None:
            self._builder = self.keystate(state)._builder

    def _replace(self, **changes: Any) -> "VElement":
        return super()._replace(
            **{
                "clip_elements": self.clip_elements.copy(),
                **changes,
            }
        )

    def element_easing(self, easing: Callable[[float], float] | None) -> "VElement":
        """Remap the animation time this element is evaluated at.

        The element's counterpart of VElementGroup's group_easing: ``easing``
        takes the scene's t and returns the t the element's keystates or
        frame_fn see, clips and masks included. None removes it.
        """
        return self._replace(_element_easing=easing)

    # =========================================================================
    # VElement-specific builder methods
    # =========================================================================

    def renderer(self, renderer: Renderer) -> "VElement":
        """Set the renderer for this element. Returns new VElement."""
        return self._replace(_renderer=renderer)

    def skia_renderer(self, skia_renderer: object) -> "VElement":
        """Set the element-level Skia renderer (Skia backend only). Returns new VElement."""
        return self._replace(_skia_renderer=skia_renderer)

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
        return self._replace_builder(replace(self._builder, keystates=new_keystates))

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
        state = self._timeline.state_at(t)
        if state is not None and (self.mask_element or self.clip_elements):
            state = self._apply_velement_clips(state, t)
        return state

    def render_state(
        self,
        state: State,
        drawing: dw.Drawing | None = None,
        *,
        t: float | None = None,
    ) -> dw.DrawingElement | None:
        """Render a pre-computed state directly (avoids re-interpolation).

        What it looks like is all in its state, whatever `t` is.
        """
        if state is None:
            return None

        renderer = self._renderer or get_renderer_instance_for_state(state)
        return renderer.render(state, drawing=drawing)

    def is_animatable(self) -> bool:
        """Check if this element can be animated."""
        return self._timeline.is_animatable

    @property
    def has_own_clock(self) -> bool:
        """Whether an element_easing remaps the time of its scene or group."""
        return self._element_easing is not None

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
