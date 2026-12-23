"""VElementGroup class - element transform groups with animation support."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Callable, cast

import drawsvg as dw

from svan2d.primitive.state.base import State
from svan2d.velement.base_velement import _UNSET, BaseVElement, _Unset
from svan2d.velement.builder import BuilderState, KeystateBuilder, KeystateTuple
from svan2d.velement.timeline import Timeline

if TYPE_CHECKING:
    from .velement import VElement


@dataclass(frozen=True)
class VElementGroupState(State):
    """State class for element transform groups with complete SVG transform capabilities."""

    transform_origin_x: float = 0
    transform_origin_y: float = 0
    scale_x: float = 1.0
    scale_y: float = 1.0
    skew_x: float = 0
    skew_y: float = 0


class VElementGroup(BaseVElement, KeystateBuilder):
    _HAS_FREEZE_CACHE = True

    """Element transform group with complete SVG transform capabilities.

    Uses chainable builder pattern for animation construction. All methods
    return new instances (immutable pattern).

    Examples:
        # Static group
        group = VElementGroup(elements=[e1, e2]).keystate(VElementGroupState())

        # Animated group
        group = (
            VElementGroup(elements=[e1, e2])
            .keystate(VElementGroupState(rotation=0), at=0.0)
            .transition(easing_dict={"rotation": easing.in_out})
            .keystate(VElementGroupState(rotation=90), at=1.0)
        )

        # Multiple keystates with automatic timing
        group = (
            VElementGroup()
            .add_elements([e1, e2])
            .keystates([s1, s2, s3])
        )
    """

    def __init__(
        self,
        state: State | None = None,
        elements: list[VElement] | None = None,
        group_easing: Callable[[float], float] | None = None,
        *,
        # Private params for _replace - don't use directly
        _builder: BuilderState | None = None,
        _clip_elements: list[VElement] | None = None,
        _mask_element: VElement | None = None,
    ) -> None:
        """Initialize an element group with builder pattern.

        Args:
            elements: Optional initial list of child elements
            group_easing: Optional easing function applied to the group's animation time
        """
        self.elements: list[VElement] = list(elements) if elements else []
        self.group_easing = group_easing

        # Clip/mask elements
        self.clip_elements: list[VElement] = (
            _clip_elements if _clip_elements is not None else []
        )
        self.mask_element: VElement | None = _mask_element

        # Builder state and the timeline compiled from it (see KeystateBuilder)
        self._builder: BuilderState = (
            _builder if _builder is not None else BuilderState()
        )
        self._compiled: Timeline | None = None

        # Cache last frame time for render_state (set by get_frame)
        self._last_frame_time: float = 0.0

        # Frozen render: set when the group state and all child states are
        # is_final, valid from that time (_frozen_from) on. Cleared by _replace.
        self._frozen_render = None
        self._frozen_state = None
        self._frozen_from = None

        # Handle static state convenience parameter
        if state is not None:
            self._builder = self.keystate(state)._builder

    def _replace(
        self,
        *,
        elements: list[VElement] | None = None,
        group_easing: Callable[[float], float] | None | _Unset = _UNSET,
        clip_elements: list[VElement] | None = None,
        mask_element: VElement | None | _Unset = _UNSET,
        builder: BuilderState | None = None,
    ) -> "VElementGroup":
        """Return a new VElementGroup with specified attributes replaced."""
        new = VElementGroup.__new__(VElementGroup)
        new.elements = elements if elements is not None else self.elements.copy()
        new.group_easing = self.group_easing if group_easing is _UNSET else group_easing
        new.clip_elements = (
            clip_elements if clip_elements is not None else self.clip_elements.copy()
        )
        new.mask_element = self.mask_element if mask_element is _UNSET else mask_element
        new._builder = builder if builder is not None else self._builder
        new._compiled = None
        new._last_frame_time = 0.0
        new._frozen_render = None
        new._frozen_state = None
        new._frozen_from = None
        return new

    def _replace_builder(self, new_builder: BuilderState) -> "VElementGroup":
        """Return a new VElementGroup with the updated builder state."""
        return self._replace(builder=new_builder)

    def _compile(self) -> Timeline:
        """A group with only an easing stands still for its children to run on it."""
        builder = self._builder
        if self.group_easing is not None and not builder.keystates:
            identity = VElementGroupState()
            builder = builder.with_keystate(
                KeystateTuple(identity, None, 0.0, None, 0)
            ).with_keystate(KeystateTuple(identity, None, 1.0, None, 0))
        return builder.compile()

    # =========================================================================
    # VElementGroup-specific builder methods
    # =========================================================================

    def clip(self, velement: "VElement") -> "VElementGroup":
        """Add a clip element. Can be called multiple times. Returns new VElementGroup."""
        return self._replace(clip_elements=self.clip_elements + [velement])

    def mask(self, velement: "VElement") -> "VElementGroup":
        """Set the mask element. Returns new VElementGroup."""
        return self._replace(mask_element=velement)

    # =========================================================================
    # Element Management Methods (chainable, immutable)
    # =========================================================================

    def add_element(self, child: "VElement") -> "VElementGroup":
        """Add a child element to the group. Returns new VElementGroup."""
        return self._replace(elements=self.elements + [child])

    def add_elements(self, elements: list["VElement"]) -> "VElementGroup":
        """Add multiple child elements to the group. Returns new VElementGroup."""
        return self._replace(elements=self.elements + list(elements))

    def remove_element(self, child: "VElement") -> "VElementGroup":
        """Remove a child element from the group. Returns new VElementGroup."""
        if child not in self.elements:
            raise ValueError("Element not found in group")
        return self._replace(elements=[e for e in self.elements if e is not child])

    def clear_elements(self) -> "VElementGroup":
        """Remove all child elements from the group. Returns new VElementGroup."""
        return self._replace(elements=[])

    def get_elements(self) -> list["VElement"]:
        """Get the list of child elements."""
        return self.elements.copy()

    def is_empty(self) -> bool:
        """Check if the group has no child elements."""
        return len(self.elements) == 0

    # =========================================================================
    # Rendering
    # =========================================================================

    def render(self) -> dw.Group | None:
        """Render the element group in its initial state."""
        return self.render_at_frame_time(0.0)

    def render_at_frame_time(
        self, t: float, drawing: dw.Drawing | None = None
    ) -> dw.Group | None:
        """Render the element transform group at a specific animation time."""
        t = self._local_time(t)
        if self._is_frozen_at(t):
            return cast(dw.Group, self._frozen_render)

        group_state = self._timeline.state_at(t)
        if group_state is None:
            return None

        return self._render_group_state(
            cast(VElementGroupState, group_state), t, drawing
        )

    def get_frame(self, t: float) -> VElementGroupState | None:
        """Get the interpolated state at a specific time.

        For VElementGroup, the AND-rule applies: the returned state is_final
        only if the group's own interpolated state is final AND every child's
        state at this frame is also final. This keeps the VScene-level freeze
        gate consistent without having VScene reach into group internals.
        """
        t = self._local_time(t)
        self._last_frame_time = t  # Cache for render_state

        if self._is_frozen_at(t):
            return cast(VElementGroupState, self._frozen_state)

        state = self._timeline.state_at(t)
        if state is None:
            return None

        if getattr(state, "is_final", False):
            for child in self.elements:
                if not hasattr(child, "get_frame"):
                    state = replace(state, is_final=False)
                    break
                cs = child.get_frame(t)
                if cs is None or not getattr(cs, "is_final", False):
                    state = replace(state, is_final=False)
                    break

        return cast(VElementGroupState, state)

    def render_state(
        self, state: VElementGroupState, drawing: dw.Drawing | None = None
    ) -> dw.Group | None:
        """Render a pre-computed state directly (avoids re-interpolation).

        Uses _last_frame_time (set by get_frame) to render children at the correct time.
        """
        if self._is_frozen_at(self._last_frame_time):
            return cast(dw.Group, self._frozen_render)
        if state is None:
            return None
        return self._render_group_state(state, self._last_frame_time, drawing)

    def is_animatable(self) -> bool:
        """Check if this group can be animated."""
        return self._timeline.is_animatable

    def _render_group_state(
        self, state: VElementGroupState, t: float, drawing: dw.Drawing | None = None
    ) -> dw.Group | None:
        """Build the dw.Group for a given group state at time t.

        Shared by render_at_frame_time (interpolator and frame_fn paths) and render_state.

        *drawing* is threaded down to the children: clips, masks, filters, patterns
        and gradients are emitted as <defs> on that specific drawing and referenced
        by ID, so a child rendered without it silently loses them.
        """
        # Apply clip/mask if present
        if self.clip_elements or self.mask_element:
            state = self._apply_velement_clips(state, t)

        transform_string = self._build_transform_string(state)

        kwargs = {}
        if transform_string:
            kwargs["transform"] = transform_string
        if state.opacity is not None and state.opacity != 1.0:
            kwargs["opacity"] = state.opacity
        group = dw.Group(**kwargs)

        # Children go into an inner group when the state carries a clip or mask,
        # so the clip sits *inside* the transform — the same nesting a VElement
        # gets, where Renderer.render() clips the core geometry and puts the
        # transform on the group around it. Without a clip the output is
        # unchanged: children are appended to `group` directly.
        has_clip_or_mask = drawing is not None and (
            state.clip_state is not None
            or state.clip_states
            or state.mask_state is not None
            or state.mask_states
        )
        content = dw.Group() if has_clip_or_mask else group

        # Sort children by z_index (stable sort preserves insertion order for equal z_index)
        def get_z_index(element: "VElement") -> float:
            if hasattr(element, "get_frame"):
                child_state = element.get_frame(t)
                if child_state is not None:
                    return child_state.z_index
            return 0.0

        sorted_children = sorted(self.elements, key=get_z_index)

        for child in sorted_children:
            # Static children render at t=0.0 — the same thing child.render()
            # does, but render() has no way to take the drawing.
            child_element = child.render_at_frame_time(
                t if child.is_animatable() else 0.0, drawing
            )

            if child_element is not None:
                content.append(child_element)

        if has_clip_or_mask:
            from svan2d.primitive.renderer.base import Renderer

            group.append(
                Renderer._apply_clipping_and_masking(content, state, drawing)
            )

        return group

    # =========================================================================
    # Internal helpers
    # =========================================================================

    def _local_time(self, t: float) -> float:
        """The time this group is evaluated at when its scene or group is at `t`."""
        return self.group_easing(t) if self.group_easing is not None else t

    def _apply_velement_clips(
        self, state: VElementGroupState, t: float
    ) -> VElementGroupState:
        """Inject VElement-based clips into state."""
        mask_state_at_t = self.mask_element.get_frame(t) if self.mask_element else None
        clip_states_at_t = None

        if self.clip_elements:
            clip_states_at_t = [
                elem.get_frame(t)
                for elem in self.clip_elements
                if elem.get_frame(t) is not None
            ]

        return replace(
            state,
            mask_state=mask_state_at_t if mask_state_at_t is not None else state.mask_state,
            clip_states=clip_states_at_t if clip_states_at_t is not None else state.clip_states,
        )

    def _build_transform_string(self, state: VElementGroupState) -> str:
        """Build SVG transform string from state with advanced transform support."""
        transform_parts = []

        has_transform_origin = (
            state.transform_origin_x != 0 or state.transform_origin_y != 0
        )
        has_rotation = state.rotation != 0
        has_non_uniform_scale = (
            state.scale_x != 1.0 or state.scale_y != 1.0
        ) or state.scale != 1.0
        has_skew = state.skew_x != 0 or state.skew_y != 0

        if has_transform_origin and (has_rotation or has_non_uniform_scale or has_skew):
            transform_parts.append(
                f"translate({state.transform_origin_x}, {state.transform_origin_y})"
            )

        if state.pos and (state.pos.x != 0 or state.pos.y != 0):  # type: ignore
            transform_parts.append(f"translate({state.pos.x}, {-state.pos.y})")

        if state.rotation != 0:

            transform_parts.append(f"rotate({-state.rotation})") # type: ignore #t

        if state.scale != 1.0 and (state.scale_x == 1.0 and state.scale_y == 1.0):
            transform_parts.append(f"scale({state.scale})")
        elif state.scale_x != 1.0 or state.scale_y != 1.0:
            assert state.scale is not None
            final_scale_x = state.scale_x * state.scale
            final_scale_y = state.scale_y * state.scale
            transform_parts.append(f"scale({final_scale_x}, {final_scale_y})")
        elif state.scale != 1.0:
            transform_parts.append(f"scale({state.scale})")

        if state.skew_x != 0:
            transform_parts.append(f"skewX({-state.skew_x})")

        if state.skew_y != 0:
            transform_parts.append(f"skewY({-state.skew_y})")

        if has_transform_origin and (has_rotation or has_non_uniform_scale or has_skew):
            transform_parts.append(
                f"translate({-state.transform_origin_x}, {-state.transform_origin_y})"
            )

        return " ".join(transform_parts)
