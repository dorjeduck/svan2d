"""VScene - container for animated elements with frame generation."""

from __future__ import annotations

from typing import (
    TYPE_CHECKING,
    Callable,
    Literal,
    Sequence,
    TypeAlias,
)

import drawsvg as dw

from svan2d.config import ConfigKey, get_config
from svan2d.core import Color, get_logger
from svan2d.core.enums import Origin
from svan2d.core.point2d import Point2D
from svan2d.transition.pause import (
    PauseDescriptor,
    build_pause_easing,
    local_pause_t,
    pause_opacity,
)
from svan2d.velement.base_velement import _UNSET, _Unset
from svan2d.velement.builder import KeystateBuilder
from svan2d.vscene import camera as camera_mod, rendering as rendering_mod

# Type alias for easing function
EasingFunc: TypeAlias = Callable[[float], float]

# Type aliases for camera animation functions
ScaleFunc: TypeAlias = Callable[[float], float]  # t -> scale
OffsetFunc: TypeAlias = Callable[[float], Point2D]  # t -> Point2D
RotationFunc: TypeAlias = Callable[[float], float]  # t -> degrees
from svan2d.vscene.camera_state import CameraState

if TYPE_CHECKING:
    from svan2d.primitive.state.base import State
    from svan2d.velement import VElement, VElementGroup


# Type alias for any renderable element
RenderableElement: TypeAlias = "VElement | VElementGroup"

logger = get_logger()


class VScene:
    """Manages multiple animated elements and generates frames for animation

    A scene coordinates the rendering of multiple elements at specific time points,
    with support for global transforms and styling.

    Configuration:
        Default values for width, height, and background can be customized via
        svan2d.toml configuration file. See svan2d.config documentation.
    """

    def __init__(
        self,
        width: float | None = None,
        height: float | None = None,
        background: Color | None = None,
        background_opacity: float | None = None,
        origin: Origin | None = None,
        offset_x: float = 0.0,
        offset_y: float = 0.0,
        scale: float = 1.0,
        rotation: float = 0.0,
        # Scene-level clipping/masking
        clip_state: "State | None" = None,
        mask_state: "State | None" = None,
        # Timeline easing
        timeline_easing: EasingFunc | None = None,
        reverse: bool = False,
    ) -> None:
        """Initialize a new scene with given dimensions and styling

        Args:
            width: Width of the scene in pixels (default: from config, 800)
            height: Height of the scene in pixels (default: from config, 800)
            background: Background color (default: from config, transparent)
            background_opacity: Opacity of the background 0.0-1.0 (default: from config, 1.0)
            origin: Coordinate origin (default: from config, "center")
            offset_x: Global X offset for entire scene
            offset_y: Global Y offset for entire scene
            scale: Global scale factor for entire scene
            rotation: Global rotation in degrees for entire scene
            clip_state: Optional clip path applied to entire scene
            mask_state: Optional mask applied to entire scene
            timeline_easing: Optional easing function applied to animation timeline.
                When set, warps the frame_time before rendering (e.g., in_out makes
                beginning and end of animation linger longer).
        """
        # Load config for defaults
        config = get_config()

        # Apply config defaults for None values
        _width: float = (
            width if width is not None else config.get(ConfigKey.SCENE_WIDTH, 800)
        )
        _height: float = (
            height if height is not None else config.get(ConfigKey.SCENE_HEIGHT, 800)
        )
        _background: Color | None = (
            background
            if background is not None
            else config.get(ConfigKey.SCENE_BACKGROUND_COLOR, Color.NONE)
        )
        _background_opacity: float = (
            background_opacity
            if background_opacity is not None
            else config.get(ConfigKey.SCENE_BACKGROUND_OPACITY, 1.0)
        )
        _origin: Origin = (
            origin
            if origin is not None
            else Origin(config.get(ConfigKey.SCENE_ORIGIN_MODE, "center"))
        )

        # Validation
        if _width <= 0 or _height <= 0:
            raise ValueError(
                f"Width and height must be positive, got {_width}x{_height}"
            )
        if not 0.0 <= _background_opacity <= 1.0:
            raise ValueError(
                f"background_opacity must be 0.0-1.0, got {_background_opacity}"
            )

        self.width = _width
        self.height = _height
        self.origin = _origin

        # Parse background color
        if isinstance(_background, str) and _background.lower() == "none":
            self.background: Color | None = None
        else:
            self.background = _background

        self.background_opacity = _background_opacity

        # Global transforms
        self.offset_x = offset_x
        self.offset_y = offset_y
        self.scale = scale
        self.rotation = rotation

        # Scene-level clipping/masking
        self.clip_state = clip_state
        self.mask_state = mask_state

        # Timeline easing
        self.timeline_easing = timeline_easing

        # Reverse playback
        self.reverse = reverse

        # Elements list
        self.elements: list[RenderableElement] = []

        # Pause descriptors. Set via add_pause(). When non-empty, an effective
        # pause-piecewise easing is composed with the user-supplied
        # timeline_easing during rendering, and overlays (if any) are drawn on
        # top of the main element pass with raw-time-derived opacity.
        self._pauses: list[PauseDescriptor] = []

        # Optional per-motion-segment relative speeds. None means uniform
        # motion. Length, when set, must be `len(_pauses) + 1`. See
        # `set_motion_speeds`.
        self._motion_speeds: list[float] | None = None

        # Camera animation state
        self._camera_keystates: list[tuple[CameraState, float, dict | None]] = []
        self._camera_pending_easing: dict[str, Callable[[float], float]] | None = None

        # Camera animation functions (for function-based animate_camera)
        self._camera_scale_func: ScaleFunc | None = None
        self._camera_offset_func: OffsetFunc | None = None
        self._camera_rotation_func: RotationFunc | None = None
        self._camera_func_easing: EasingFunc | None = None

    def _replace(
        self,
        *,
        elements: list[RenderableElement] | None = None,
        pauses: list[PauseDescriptor] | None = None,
        motion_speeds: list[float] | None | _Unset = _UNSET,
        camera_keystates: list[tuple[CameraState, float, dict | None]] | None = None,
        camera_pending_easing: (
            dict[str, Callable[[float], float]] | None | _Unset
        ) = _UNSET,
        camera_scale_func: ScaleFunc | None | _Unset = _UNSET,
        camera_offset_func: OffsetFunc | None | _Unset = _UNSET,
        camera_rotation_func: RotationFunc | None | _Unset = _UNSET,
        camera_func_easing: EasingFunc | None | _Unset = _UNSET,
    ) -> "VScene":
        """Return a new VScene with specified attributes replaced."""
        new = VScene.__new__(VScene)
        # Copy all base attributes
        new.width = self.width
        new.height = self.height
        new.origin = self.origin
        new.background = self.background
        new.background_opacity = self.background_opacity
        new.offset_x = self.offset_x
        new.offset_y = self.offset_y
        new.scale = self.scale
        new.rotation = self.rotation
        new.clip_state = self.clip_state
        new.mask_state = self.mask_state
        new.timeline_easing = self.timeline_easing
        new.reverse = self.reverse

        # Replace specified attributes
        new.elements = elements if elements is not None else self.elements.copy()
        new._pauses = pauses if pauses is not None else list(self._pauses)
        new._motion_speeds = (
            (None if self._motion_speeds is None else list(self._motion_speeds))
            if motion_speeds is _UNSET
            else (None if motion_speeds is None else list(motion_speeds))
        )
        new._camera_keystates = (
            camera_keystates
            if camera_keystates is not None
            else self._camera_keystates.copy()
        )
        new._camera_pending_easing = (
            self._camera_pending_easing
            if camera_pending_easing is _UNSET
            else camera_pending_easing
        )
        new._camera_scale_func = (
            self._camera_scale_func
            if camera_scale_func is _UNSET
            else camera_scale_func
        )
        new._camera_offset_func = (
            self._camera_offset_func
            if camera_offset_func is _UNSET
            else camera_offset_func
        )
        new._camera_rotation_func = (
            self._camera_rotation_func
            if camera_rotation_func is _UNSET
            else camera_rotation_func
        )
        new._camera_func_easing = (
            self._camera_func_easing
            if camera_func_easing is _UNSET
            else camera_func_easing
        )
        return new

    # ========================================================================
    # Element Management
    # ========================================================================

    def add_element(self, element: RenderableElement) -> "VScene":
        """Add an element or group to the scene. Returns new VScene.

        Args:
            element: The element or group to add to the scene

        Returns:
            New VScene with the element added
        """
        return self._replace(elements=self.elements + [element])

    def add_elements(self, elements: Sequence[RenderableElement]) -> "VScene":
        """Add multiple elements or groups to the scene. Returns new VScene.

        Args:
            elements: List of elements or groups to add to the scene

        Returns:
            New VScene with elements added
        """
        return self._replace(elements=self.elements + list(elements))

    def remove_element(self, element: RenderableElement) -> "VScene":
        """Remove specific element from scene. Returns new VScene.

        Args:
            element: The element to remove

        Returns:
            New VScene with the element removed

        Raises:
            ValueError: If element not found in scene
        """
        if element not in self.elements:
            raise ValueError("Element not found in scene")
        return self._replace(elements=[e for e in self.elements if e is not element])

    def clear_elements(self) -> "VScene":
        """Remove all elements from scene. Returns new VScene."""
        return self._replace(elements=[])

    def element_count(self) -> int:
        """Get total number of elements in scene"""
        return len(self.elements)

    def animatable_element_count(self) -> int:
        """Get number of elements that have animation"""
        return sum(1 for e in self.elements if e.is_animatable())

    # ========================================================================
    # Pauses
    # ========================================================================

    def add_pause(
        self,
        at: float,
        fraction: float,
        overlay: "RenderableElement | VScene | None" = None,
        fade: float = 0.0,
    ) -> "VScene":
        """Add a pause to the timeline. Returns new VScene.

        While the raw frame time advances through the pause window, the eased
        time passed to elements is held constant at `at`, freezing the scene.
        An optional overlay element or sub-scene is rendered on top during the
        window, with a triangular fade-in / fade-out controlled by `fade`.

        Args:
            at: Position on the *unpaused* timeline in [0, 1] where the scene
                pauses.
            fraction: Share of the *final rendered* timeline this pause
                occupies, in (0, 1). The sum of fractions across all pauses on
                a scene must remain strictly less than 1; violation raises
                `PauseFractionError` at render time.
            overlay: Optional element or sub-scene shown during the pause. A
                VElement is queried at the pause's local time; a VScene is
                rendered with `frame_time = local_t` (0..1 across the window).
            fade: Fraction of the pause window used for fade-in / fade-out at
                each edge. 0.0 means hard cut.

        Returns:
            New VScene with the pause added.
        """
        descriptor = PauseDescriptor(
            at=at, fraction=fraction, overlay=overlay, fade=fade
        )
        return self._replace(pauses=self._pauses + [descriptor])

    def add_pauses(
        self,
        timeline_length: float,
        pauses: Sequence[tuple[float, float]],
    ) -> "VScene":
        """Add a batch of pauses expressed in the caller's own units.

        `add_pause` speaks in normalized terms, which forces every caller to
        derive the same conversion: a pause's share of the *final* timeline
        depends on the length of every other pause, since they all lengthen it.
        This method takes the timeline in whatever unit the caller thinks in —
        days, seconds, beats — and does that conversion once for the batch.

        With a timeline of length `L` and pause lengths summing to `W`, the
        rendered timeline is `L + W` long, so a pause of length `w` at position
        `p` becomes `at = p / L` and `fraction = w / (L + W)`.

        Args:
            timeline_length: Length of the unpaused timeline. Must be > 0.
            pauses: `(position, length)` pairs in the same unit. Each position
                must lie in [0, timeline_length] and each length be > 0.

        Returns:
            New VScene with every pause added.
        """
        if timeline_length <= 0:
            raise ValueError(f"timeline_length must be > 0, got {timeline_length}")
        for position, length in pauses:
            if not 0 <= position <= timeline_length:
                raise ValueError(
                    f"pause position must lie in [0, {timeline_length}], got {position}"
                )
            if length <= 0:
                raise ValueError(f"pause length must be > 0, got {length}")

        rendered_length = timeline_length + sum(length for _, length in pauses)

        scene = self
        for position, length in pauses:
            scene = scene.add_pause(
                at=position / timeline_length,
                fraction=length / rendered_length,
            )
        return scene

    def set_motion_speeds(self, motion_speeds: list[float] | None) -> "VScene":
        """Assign relative speeds to motion segments between pauses. Returns new VScene.

        Provide one entry per *real* (nonzero-length) motion segment, in
        sorted-`at` order. Pauses at `at=0` or `at=1` collapse the adjacent
        edge segment, so those entries are omitted: e.g. with three pauses at
        `at=0`, `at=0.6`, `at=1.0` you supply two speeds (one for `0→0.6`, one
        for `0.6→1.0`). Each segment receives
        `speed_k * out_len_k / Σ(speed_j * out_len_j)` of the motion input
        budget; all-1.0 yields globally uniform velocity. A length mismatch or
        non-positive value raises `ValueError` at render time.

        Pass `None` to clear and revert to uniform motion.
        """
        return self._replace(motion_speeds=motion_speeds)

    def _resolve_pause_easing(
        self,
    ) -> tuple[EasingFunc | None, list[tuple[float, float]]]:
        """Build the effective easing and per-pause raw-time windows.

        Composes any user-supplied `timeline_easing` with the pause-piecewise
        easing: the user's easing is applied first to raw_t, then the pause
        easing on top. With no pauses, returns the user's easing unchanged
        (or None) and an empty window list.
        """
        if not self._pauses:
            return self.timeline_easing, []

        pause_fn, windows = build_pause_easing(self._pauses, self._motion_speeds)
        user_fn = self.timeline_easing
        if user_fn is None:
            return pause_fn, windows

        def composed(t: float) -> float:
            return pause_fn(user_fn(t))

        return composed, windows

    def get_pause_windows(self) -> list[tuple[float, float]]:
        """Return raw-time `(start, end)` windows for each pause, in input order."""
        if not self._pauses:
            return []
        _, windows = build_pause_easing(self._pauses, self._motion_speeds)
        return windows

    # ========================================================================
    # Camera Animation
    # ========================================================================

    def camera_framing(
        self,
        region: tuple[float, float, float, float],
        fit: Literal["contain", "cover"] = "contain",
    ) -> CameraState:
        """Camera state that frames a region of the scene. Applies nothing.

        The camera is expressed as a magnification and an offset; this is the
        other way of saying it — name the rectangle you want to see and get
        back the state that shows it. Feed it to ``camera_keystate`` to hold
        there, or read ``scale`` and ``pos`` off it to drive ``animate_camera``
        with your own functions of time.

        A camera has one scale, so a region whose aspect differs from the
        scene's cannot fill it exactly: "contain" shows all of the region and
        leaves scene visible beyond it, "cover" fills the scene and lets the
        region overflow.

        Args:
            region: (min_x, min_y, max_x, max_y) in scene coordinates, as
                    ``scene_bounds_at`` reports them.
            fit: "contain" to fit the region inside the scene, "cover" to fill
                 the scene with it.

        Returns:
            CameraState framing the region.
        """
        min_x, min_y, max_x, max_y = region
        width, height = max_x - min_x, max_y - min_y
        if width <= 0 or height <= 0:
            raise ValueError(f"region must have positive extent, got {region}")
        if fit not in ("contain", "cover"):
            raise ValueError(f"fit must be 'contain' or 'cover', got {fit!r}")

        scales = (self.width / width, self.height / height)
        return CameraState(
            scale=min(scales) if fit == "contain" else max(scales),
            pos=Point2D((min_x + max_x) / 2, (min_y + max_y) / 2),
        )

    def camera_keystate(self, state: CameraState, at: float) -> "VScene":
        """Add a camera keystate at the specified time. Returns new VScene.

        Args:
            state: CameraState for this keyframe
            at: Time position (0.0-1.0)

        Returns:
            New VScene with camera keystate added
        """
        new_keystates = self._camera_keystates.copy()
        new_pending = self._camera_pending_easing

        # Attach pending easing to previous keystate
        if len(new_keystates) > 0 and new_pending is not None:
            prev_state, prev_time, _ = new_keystates[-1]
            new_keystates[-1] = (prev_state, prev_time, new_pending)
            new_pending = None

        new_keystates.append((state, at, None))
        return self._replace(
            camera_keystates=new_keystates, camera_pending_easing=new_pending
        )

    def camera_transition(
        self,
        easing_dict: dict[str, Callable[[float], float]] | None = None,
    ) -> "VScene":
        """Configure the transition between the previous and next camera keystate.
        Returns new VScene.

        Args:
            easing_dict: Per-field easing functions for this segment

        Returns:
            New VScene with camera transition configured
        """
        if len(self._camera_keystates) == 0:
            raise ValueError(
                "camera_transition() cannot be called before camera_keystate()"
            )

        if self._camera_pending_easing is None:
            new_pending = easing_dict or {}
        elif easing_dict:
            new_pending = {**self._camera_pending_easing, **easing_dict}
        else:
            new_pending = self._camera_pending_easing

        return self._replace(camera_pending_easing=new_pending)

    def animate_camera(
        self,
        scale: tuple[float, float] | ScaleFunc | None = None,
        offset: tuple[Point2D, Point2D] | OffsetFunc | None = None,
        rotation: tuple[float, float] | RotationFunc | None = None,
        pivot: Point2D | None = None,
        easing: Callable[[float], float] | None = None,
    ) -> "VScene":
        """Convenience method for simple 2-point camera animation. Returns new VScene.

        Supports both tuple-based (start, end) values and function-based values.
        Functions receive eased_t (0.0-1.0) and return the value at that time.

        Args:
            scale: Either (start_scale, end_scale) tuple, or function(eased_t) -> float
            offset: Either (start_point, end_point) tuple of Point2D,
                    or function(eased_t) -> Point2D
            rotation: Either (start_deg, end_deg) tuple, or function(eased_t) -> degrees
            pivot: Zoom/rotation center point (Point2D).
            easing: Easing function applied to t before passing to any functions
                    or interpolation

        Returns:
            New VScene with camera animation configured
        """
        pivot_pt = pivot if pivot else Point2D(0, 0)

        # Determine if using functions or tuples for each parameter
        scale_is_func = callable(scale)
        offset_is_func = callable(offset)
        rotation_is_func = callable(rotation)

        # Build function settings
        new_scale_func = scale if scale_is_func else None
        new_offset_func = offset if offset_is_func else None
        new_rotation_func = rotation if rotation_is_func else None

        # Determine start/end values (use defaults for function-based params)
        start_scale = 1.0 if scale_is_func or scale is None else scale[0]
        end_scale = 1.0 if scale_is_func or scale is None else scale[1]

        start_offset = Point2D(0, 0) if offset_is_func or offset is None else offset[0]
        end_offset = Point2D(0, 0) if offset_is_func or offset is None else offset[1]

        start_rotation = 0.0 if rotation_is_func or rotation is None else rotation[0]
        end_rotation = 0.0 if rotation_is_func or rotation is None else rotation[1]

        start = CameraState(
            scale=start_scale,
            pos=start_offset,
            rotation=start_rotation,
            pivot=pivot_pt,
        )
        end = CameraState(
            scale=end_scale,
            pos=end_offset,
            rotation=end_rotation,
            pivot=pivot_pt,
        )

        easing_dict = None
        if easing is not None:
            easing_dict = {"scale": easing, "pos": easing, "rotation": easing}

        # Chain camera methods and set function values
        result = (
            self.camera_keystate(start, at=0.0)
            .camera_transition(easing_dict=easing_dict)
            .camera_keystate(end, at=1.0)
        )

        # Apply function settings using _replace
        return result._replace(
            camera_scale_func=new_scale_func,
            camera_offset_func=new_offset_func,
            camera_rotation_func=new_rotation_func,
            camera_func_easing=easing,
        )

    def _has_camera_funcs(self) -> bool:
        return camera_mod.has_camera_funcs(
            self._camera_scale_func,
            self._camera_offset_func,
            self._camera_rotation_func,
        )

    def _get_camera_state_at_time(self, frame_time: float) -> CameraState:
        """Get interpolated camera state at given time."""
        return camera_mod.get_camera_state_at_time(
            frame_time,
            self._camera_keystates,
            self._camera_scale_func,
            self._camera_offset_func,
            self._camera_rotation_func,
            self._camera_func_easing,
            self.scale,
            self.rotation,
            self.offset_x,
            self.offset_y,
        )

    # ========================================================================
    # Rendering
    # ========================================================================

    def to_drawing(
        self,
        frame_time: float = 0.0,
        render_scale: float = 1.0,
        width: float | None = None,
        height: float | None = None,
    ) -> dw.Drawing:
        """Render the scene as a drawsvg Drawing object at specified time.

        Args:
            frame_time: Time point to render (0.0 to 1.0)
            render_scale: Additional scale factor for rendering (multiplies scene scale)
            width: Optional width override (in pixels)
            height: Optional height override (in pixels)

        Returns:
            dw.Drawing object

        Raises:
            ValueError: If frame_time is outside [0.0, 1.0]
        """

        # Validation
        if not 0.0 <= frame_time <= 1.0:
            raise ValueError(
                f"frame_time must be between 0.0 and 1.0, got {frame_time}"
            )

        # Apply reverse if set
        if self.reverse:
            frame_time = 1.0 - frame_time

        # Raw (un-eased) time is preserved for the pause-overlay pass.
        raw_t = frame_time

        # Compose pause easing (if any) with user-supplied timeline_easing,
        # then apply.
        effective_easing, pause_windows = self._resolve_pause_easing()
        if effective_easing is not None:
            frame_time = effective_easing(frame_time)

        # Calculate final dimensions
        ww = width if width is not None else render_scale * self.width
        hh = height if height is not None else render_scale * self.height

        drawing = dw.Drawing(ww, hh, origin=self.origin)

        # Add background. `if self.background` rather than `is not None`: the
        # default background is Color.NONE, which is an object but falsy, and
        # would otherwise append a fill="none" rectangle to every drawing.
        if self.background and self.background_opacity > 0.0:
            if self.origin == Origin.CENTER:
                bg_x, bg_y = -ww / 2, -hh / 2
            else:  # top-left
                bg_x, bg_y = 0, 0

            drawing.append(
                dw.Rectangle(
                    bg_x,
                    bg_y,
                    ww,
                    hh,
                    fill=self.background.to_rgb_string(),
                    fill_opacity=self.background_opacity,
                )
            )

        # Create global transform group (use animated camera if available).
        # It is built in scene units: the output scale goes on a group around
        # everything, so the camera's pivot and the scene's clip/mask, which
        # sits outside the camera, are scaled with the rest.
        camera_state = self._get_camera_state_at_time(frame_time)
        needs_centering = self.origin != Origin.CENTER and self._camera_offset_func is not None
        vp_w, vp_h = (ww / render_scale, hh / render_scale) if needs_centering else (0.0, 0.0)
        transform = camera_mod.build_camera_transform(camera_state, 1.0, vp_w, vp_h)
        group = dw.Group(transform=transform) if transform else dw.Group()

        # Pre-compute interpolated states once for all elements.
        # Elements frozen at this time skip get_frame entirely — their state is
        # by contract identical to the frame the freeze was captured.
        element_states = []
        for element in self.elements:
            supports_freeze = getattr(type(element), "_HAS_FREEZE_CACHE", False)
            if supports_freeze and element._is_frozen_at(
                element._local_time(frame_time)
            ):
                element_states.append((element, element._frozen_state))
                continue

            if hasattr(element, "get_frame"):
                state = element.get_frame(frame_time)
                element_states.append((element, state))
            else:
                element_states.append((element, None))

        # Sort by z_index using pre-computed states
        def get_z_index(elem_state_tuple) -> float:
            _, state = elem_state_tuple
            return state.z_index if state is not None else 0.0

        sorted_element_states = sorted(element_states, key=get_z_index)

        # Render elements using cached states
        for element, state in sorted_element_states:
            supports_freeze = getattr(type(element), "_HAS_FREEZE_CACHE", False)
            local_t = element._local_time(frame_time) if supports_freeze else frame_time
            if supports_freeze and element._is_frozen_at(local_t):
                group.append(element._frozen_render)
                continue

            if state is not None:
                num_defs = len(drawing.other_defs)
                rendered = element.render_state(state, drawing=drawing)

                if rendered is not None:
                    group.append(rendered)
                    # A render that added defs belongs to this drawing alone
                    if (
                        supports_freeze
                        and getattr(state, "is_final", False)
                        and len(drawing.other_defs) == num_defs
                    ):
                        element._freeze(state, rendered, local_t)

        # Apply scene-level clipping/masking
        if self.clip_state is not None or self.mask_state is not None:
            group = rendering_mod.apply_scene_clipping(
                group, drawing, self.clip_state, self.mask_state
            )

        if render_scale != 1.0:
            scaled = dw.Group(transform=f"scale({render_scale})")
            scaled.append(group)
            group = scaled

        drawing.append(group)

        # Pause-overlay pass: drawn on top of the main element pass, addressed
        # by *raw* time (pre-easing) so each overlay's local time advances
        # while the main scene is held frozen.
        if self._pauses and pause_windows:
            for descriptor, window in zip(self._pauses, pause_windows):
                if descriptor.overlay is None:
                    continue
                start, end = window
                if raw_t < start or raw_t > end:
                    continue
                opacity = pause_opacity(raw_t, window, descriptor.fade)
                if opacity <= 0.0:
                    continue
                local_t = local_pause_t(raw_t, window)
                overlay_group = self._render_pause_overlay(
                    descriptor.overlay, local_t, opacity, drawing, render_scale
                )
                if overlay_group is not None:
                    drawing.append(overlay_group)

        return drawing

    def _render_pause_overlay(
        self,
        overlay: "RenderableElement | VScene",
        local_t: float,
        opacity: float,
        drawing: dw.Drawing,
        render_scale: float,
    ) -> dw.Group | None:
        """Render a pause overlay into a Group with the given opacity.

        Sub-scenes (anything with `to_drawing`) are rendered at `frame_time =
        local_t` and their elements are wrapped in an opacity Group. Elements
        (anything with `get_frame` + `render_state`) are queried at `local_t`
        and rendered at the output scale, as the main element pass is. The
        returned Group is the caller's responsibility to append to the parent
        drawing.
        """
        if hasattr(overlay, "to_drawing"):
            child_drawing = overlay.to_drawing(  # type: ignore[union-attr]
                frame_time=local_t, render_scale=render_scale
            )
            wrapper = dw.Group(opacity=opacity)
            for elem in child_drawing.elements:
                wrapper.append(elem)
            # Copying only the elements would leave their clip/mask references dangling
            for child_def in child_drawing.other_defs:
                drawing.append_def(child_def)
            return wrapper

        if hasattr(overlay, "get_frame") and hasattr(overlay, "render_state"):
            state = overlay.get_frame(local_t)
            if state is None:
                return None
            rendered = overlay.render_state(state, drawing=drawing)
            if rendered is None:
                return None
            if render_scale != 1.0:
                scaled = dw.Group(transform=f"scale({render_scale})")
                scaled.append(rendered)
                rendered = scaled
            wrapper = dw.Group(opacity=opacity)
            wrapper.append(rendered)
            return wrapper

        return None

    def to_svg(
        self,
        frame_time: float = 0.0,
        render_scale: float = 1.0,
        width: float | None = None,
        height: float | None = None,
        filename: str | None = None,
        log: bool = True,
    ) -> str:
        """Render the scene to SVG string at specified time.

        Args:
            frame_time: Time point to render (0.0 to 1.0)
            render_scale: Additional scale factor for rendering
            width: Optional width override (in pixels)
            height: Optional height override (in pixels)
            filename: Optional filename to save SVG to
            log: Whether to log the save operation

        Returns:
            SVG string

        Raises:
            ValueError: If frame_time is outside [0.0, 1.0]
        """
        drawing = self.to_drawing(
            frame_time=frame_time,
            render_scale=render_scale,
            width=width,
            height=height,
        )

        svg_string: str = drawing.as_svg()  # type: ignore[assignment]

        if filename:
            drawing.save_svg(filename)

        return svg_string

    # ========================================================================
    # Helper Methods
    # ========================================================================

    def get_animation_time_range(self) -> tuple[float, float]:
        """Get the time range covered by all elements

        Returns the minimum start time and maximum end time across all
        elements that have keystates.

        Returns:
            Tuple of (min_time, max_time). Returns (0.0, 1.0) if no elements have keystates.
        """
        if not self.elements:
            return (0.0, 1.0)

        times: list[float] = []
        for element in self.elements:
            if not isinstance(element, KeystateBuilder):
                continue
            keystates = element._timeline.keystates
            if keystates:
                first, last = keystates[0].time, keystates[-1].time
                assert first is not None and last is not None
                times += [first, last]

        if not times:
            return (0.0, 1.0)

        return (min(times), max(times))

    # ========================================================================
    # Convenience Attributes
    # ========================================================================

    @property
    def dimensions(self) -> tuple[float, float]:
        """Get scene dimensions as (width, height)"""
        return (self.width, self.height)

    @property
    def aspect_ratio(self) -> float:
        """Get scene aspect ratio (width / height)"""
        return self.width / self.height

    # ========================================================================
    # Jupyter Notebook Display
    # ========================================================================

    def _repr_svg_(self):
        """Display in Jupyter notebook (auto-called by Jupyter)."""
        from svan2d.vscene.preview import PreviewRenderer

        return PreviewRenderer(self).repr_svg()

    def display_inline(self, frame_time: float = 0.0):
        """Display inline in the Jupyter web page.

        Args:
            frame_time: Time point to render (0.0 to 1.0)

        Returns:
            JupyterSvgInline object that displays in notebooks
        """
        from svan2d.vscene.preview import PreviewRenderer

        return PreviewRenderer(self).display_inline(frame_time)

    def display_iframe(self, frame_time: float = 0.0):
        """Display within an iframe in the Jupyter web page.

        Args:
            frame_time: Time point to render (0.0 to 1.0)

        Returns:
            JupyterSvgFrame object that displays in notebooks
        """
        from svan2d.vscene.preview import PreviewRenderer

        return PreviewRenderer(self).display_iframe(frame_time)

    def display_image(self, frame_time: float = 0.0):
        """Display within an img tag in the Jupyter web page.

        Args:
            frame_time: Time point to render (0.0 to 1.0)

        Returns:
            JupyterSvgImage object that displays in notebooks
        """
        from svan2d.vscene.preview import PreviewRenderer

        return PreviewRenderer(self).display_image(frame_time)

    def preview_grid(self, num_frames: int = 10, scale: float = 1.0):
        """Preview animation by showing all frames in a grid layout.

        Args:
            num_frames: Number of frames to display (default: 10)
            scale: Scale factor for frame size, e.g. 0.5 for half size (default: 1.0)

        Returns:
            HTML object that displays in Jupyter notebooks
        """
        from svan2d.vscene.preview import PreviewRenderer

        return PreviewRenderer(self).preview_grid(num_frames, scale)

    def preview_animation(self, num_frames: int = 10, play_interval_ms: int = 100):
        """Preview animation with interactive controls (play/pause, slider, prev/next).

        Args:
            num_frames: Number of frames to display (default: 10)
            play_interval_ms: Milliseconds between frames when playing (default: 100)

        Returns:
            HTML object that displays in Jupyter notebooks
        """
        from svan2d.vscene.preview import PreviewRenderer

        return PreviewRenderer(self).preview_animation(num_frames, play_interval_ms)

    def __repr__(self) -> str:
        """Developer-friendly representation"""
        return (
            f"VScene(width={self.width}, height={self.height}, "
            f"elements={len(self.elements)}, "
            f"animatable={self.animatable_element_count()})"
        )
