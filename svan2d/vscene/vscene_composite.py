"""VSceneComposite - spatial composition of multiple scenes.

Enables stacking multiple VScenes horizontally or vertically with automatic
scaling. Composites are nestable and work seamlessly with VSceneSequence.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal, TypeAlias

import drawsvg as dw

from svan2d.core import get_logger
from svan2d.core.color import Color
from svan2d.core.enums import Origin

if TYPE_CHECKING:
    from svan2d.vscene.render_session import RenderSession
    from svan2d.vscene.vscene import VScene
    from svan2d.vscene.vscene_sequence import VSceneSequence

logger = get_logger()

# Type alias for composable scene types
ComposableScene: TypeAlias = "VScene | VSceneSequence | VSceneComposite"


class VSceneComposite:
    """Spatial composition of multiple scenes.

    VSceneComposite stacks multiple scenes horizontally, vertically, or as
    overlapping layers. Scenes in horizontal/vertical mode maintain aspect ratio.

    Example:
        # Horizontal stack (scenes scaled to match max height)
        row = VSceneComposite([scene1, scene2, scene3], direction="horizontal")

        # Vertical stack (scenes scaled to match max width)
        column = VSceneComposite([scene1, scene2, scene3], direction="vertical")

        # Overlay (scenes stacked at same position; last scene on top)
        composite = VSceneComposite([base_scene, overlay_scene], direction="overlay")

        # Nesting - create a grid
        row1 = VSceneComposite([scene1, scene2], direction="horizontal")
        row2 = VSceneComposite([scene3, scene4], direction="horizontal")
        grid = VSceneComposite([row1, row2], direction="vertical")

        # Export via VSceneExporter
        VSceneExporter(grid).to_mp4("grid.mp4", total_frames=60)
    """

    def __init__(
        self,
        scenes: list[ComposableScene],
        direction: Literal["horizontal", "vertical", "overlay"] = "horizontal",
        gap: float = 0.0,
        origin: Origin | None = None,
        background: Color | None = None,
    ) -> None:
        """Initialize a composite of scenes.

        Args:
            scenes: List of VScene, VSceneSequence, or VSceneComposite to compose
            direction: Stack direction - "horizontal", "vertical", or "overlay"
            gap: Gap between scenes in pixels (default: 0.0)
            origin: Override origin mode (default: use first scene's origin)
            background: Background color to fill gaps (default: first scene's background)

        Raises:
            ValueError: If scenes list is empty or direction is invalid
        """
        if not scenes:
            raise ValueError("Cannot create composite with empty scenes list")

        if str(direction) not in ("horizontal", "vertical", "overlay"):
            raise ValueError(
                f"direction must be 'horizontal', 'vertical', or 'overlay', got '{direction}'"
            )

        self._scenes = list(scenes)
        self._direction: Literal["horizontal", "vertical", "overlay"] = direction
        self._gap = gap
        self._origin_override = origin

        # Use provided background or try to get from first scene
        if background is not None:
            self._background: Color | None = background
        else:
            first_scene = self._scenes[0]
            self._background = getattr(first_scene, "background", None)

        # Compute scales and dimensions
        self._scales: list[float] = []
        self._total_width: float = 0.0
        self._total_height: float = 0.0
        self._compute_layout()

    @staticmethod
    def _round_to_even(value: float) -> float:
        """Round a value to the nearest even integer.

        Video codecs like h264 require even dimensions, so we ensure
        composite dimensions are always even.
        """
        rounded = round(value)
        if rounded % 2 != 0:
            rounded += 1
        return float(rounded)

    def _compute_layout(self) -> None:
        """Compute scales and total dimensions for the composite."""
        n = len(self._scenes)

        if self._direction == "horizontal":
            # Scale each scene to match max height
            target_height = max(s.height for s in self._scenes)
            self._scales = [target_height / s.height for s in self._scenes]
            self._total_width = (
                sum(s.width * scale for s, scale in zip(self._scenes, self._scales))
                + self._gap * (n - 1)
            )
            self._total_height = target_height
        elif self._direction == "vertical":
            # Scale each scene to match max width
            target_width = max(s.width for s in self._scenes)
            self._scales = [target_width / s.width for s in self._scenes]
            self._total_width = target_width
            self._total_height = (
                sum(s.height * scale for s, scale in zip(self._scenes, self._scales))
                + self._gap * (n - 1)
            )
        else:  # overlay
            self._scales = [1.0] * n
            self._total_width = max(s.width for s in self._scenes)
            self._total_height = max(s.height for s in self._scenes)

        # Ensure dimensions are even for video codec compatibility
        self._total_width = self._round_to_even(self._total_width)
        self._total_height = self._round_to_even(self._total_height)

    @property
    def width(self) -> float:
        """Get the composite width."""
        return self._total_width

    @property
    def height(self) -> float:
        """Get the composite height."""
        return self._total_height

    @property
    def origin(self) -> Origin:
        """Get the composite origin mode (from first scene or override)."""
        if self._origin_override is not None:
            return self._origin_override
        return Origin(self._scenes[0].origin)

    @property
    def direction(self) -> Literal["horizontal", "vertical", "overlay"]:
        """Get the stack direction."""
        return self._direction

    @property
    def gap(self) -> float:
        """Get the gap between scenes."""
        return self._gap

    @property
    def scenes(self) -> list[ComposableScene]:
        """Get the list of composed scenes."""
        return list(self._scenes)

    @property
    def background(self) -> Color | None:
        """Get the composite background color."""
        return self._background

    def to_drawing(
        self,
        frame_time: float = 0.0,
        render_scale: float = 1.0,
        width: float | None = None,
        height: float | None = None,
        session: RenderSession | None = None,
    ) -> dw.Drawing:
        """Render the composite at a specific time point.

        Args:
            frame_time: Time point to render (0.0 to 1.0).
            render_scale: Scale factor for rendering. Applied when width/height not provided.
            width: Override output width. Defaults to total_width * render_scale.
            height: Override output height. Defaults to total_height * render_scale.
            session: Render session of the run, as for VScene.to_drawing.

        Raises:
            ValueError: If frame_time is outside [0.0, 1.0]
        """
        if not 0.0 <= frame_time <= 1.0:
            raise ValueError(
                f"frame_time must be between 0.0 and 1.0, got {frame_time}"
            )

        # Use explicit width/height if provided, otherwise calculate from render_scale
        final_width = width if width is not None else self._total_width * render_scale
        final_height = height if height is not None else self._total_height * render_scale

        drawing = dw.Drawing(final_width, final_height, origin=self.origin)

        # Draw background rectangle to fill any gaps from rounding/anti-aliasing
        if self._background is not None:
            if self.origin == Origin.CENTER:
                bg_x = -final_width / 2
                bg_y = -final_height / 2
            else:  # top-left
                bg_x = 0
                bg_y = 0
            drawing.append(
                dw.Rectangle(
                    bg_x,
                    bg_y,
                    final_width,
                    final_height,
                    fill=self._background.to_rgb_string(),
                )
            )

        # Determine starting offset based on origin mode
        # Use float for accumulation, round when creating transforms
        if self._direction == "overlay":
            offset = 0.0
        elif self.origin == Origin.CENTER:
            if self._direction == "horizontal":
                offset = -self._total_width / 2 * render_scale
            else:
                offset = -self._total_height / 2 * render_scale
        else:  # top-left
            offset = 0.0

        # Render each child scene with appropriate transforms
        # Use slight overlap (1 pixel) between scenes to prevent anti-aliasing gaps
        overlap = 1 * render_scale

        for i, (scene, scale) in enumerate(zip(self._scenes, self._scales)):
            child_drawing = scene.to_drawing(
                frame_time=frame_time, render_scale=1.0, session=session
            )

            # Combined scale: child scale * render_scale
            total_scale = scale * render_scale
            child_origin = Origin(scene.origin)

            # Compute child's visual top-left in composite coords
            if self._direction == "horizontal":
                if self.origin == Origin.CENTER:
                    child_top_x = offset
                    child_top_y = -scene.height * total_scale / 2
                else:
                    child_top_x = offset
                    child_top_y = 0.0
                offset += scene.width * total_scale + self._gap * render_scale
                if i < len(self._scenes) - 1:
                    offset -= overlap
            elif self._direction == "vertical":
                if self.origin == Origin.CENTER:
                    child_top_x = -scene.width * total_scale / 2
                    child_top_y = offset
                else:
                    child_top_x = 0.0
                    child_top_y = offset
                offset += scene.height * total_scale + self._gap * render_scale
                if i < len(self._scenes) - 1:
                    offset -= overlap
            else:  # overlay
                if self.origin == Origin.CENTER:
                    child_top_x = -scene.width * total_scale / 2
                    child_top_y = -scene.height * total_scale / 2
                else:
                    child_top_x = 0.0
                    child_top_y = 0.0

            # Adjust translate so child's origin (0,0) maps to correct position
            if child_origin == Origin.CENTER:
                tx = child_top_x + scene.width * total_scale / 2
                ty = child_top_y + scene.height * total_scale / 2
            else:  # top-left
                tx = child_top_x
                ty = child_top_y

            transform = f"translate({round(tx)}, {round(ty)}) scale({total_scale})"

            # Create group with transform and add child elements
            group = dw.Group(transform=transform)
            for elem in child_drawing.elements:
                group.append(elem)
            # Carry over the child's defs (e.g. scene-level clip/mask paths):
            # they live in a separate registry, so copying only .elements would
            # leave clip-path/mask references dangling and unclipped.
            for child_def in child_drawing.other_defs:
                drawing.append_def(child_def)
            drawing.append(group)

        return drawing

    def to_svg(
        self,
        frame_time: float = 0.0,
        render_scale: float = 1.0,
        width: float | None = None,
        height: float | None = None,
        filename: str | None = None,
        log: bool = True,
        session: RenderSession | None = None,
    ) -> str:
        """Render the composite to SVG at a specific time point.

        Args:
            frame_time: Time point to render (0.0 to 1.0).
            render_scale: Scale factor for rendering.
            width: Override output width.
            height: Override output height.
            filename: Optional filename to save SVG to.
            log: Whether to log the save operation.
            session: Render session of the run, as for VScene.to_drawing.
        """
        drawing = self.to_drawing(
            frame_time=frame_time,
            render_scale=render_scale,
            width=width,
            height=height,
            session=session,
        )
        svg_string: str = drawing.as_svg()  # type: ignore[assignment]

        if filename:
            drawing.save_svg(filename)
            if log:
                logger.info(f'SVG exported to "{filename}"')

        return svg_string

    def __repr__(self) -> str:
        return (
            f"VSceneComposite(scenes={len(self._scenes)}, "
            f"direction='{self._direction}', "
            f"size={self._total_width:.0f}x{self._total_height:.0f})"
        )
