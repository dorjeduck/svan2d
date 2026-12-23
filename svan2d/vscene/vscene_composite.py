"""VSceneComposite - spatial composition of multiple scenes.

Enables stacking multiple VScenes horizontally or vertically with automatic
scaling. Composites are nestable and work seamlessly with VSceneSequence.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal, Sequence

import drawsvg as dw

from svan2d.core.color import Color
from svan2d.core.enums import Origin
from svan2d.core.transform import Translate, svg_transform
from svan2d.vscene.base_vscene import BaseVScene, require_scene
from svan2d.vscene.frame import CompositeFrame, PlacedScene, background_of
from svan2d.vscene.rendering import background_rect

if TYPE_CHECKING:
    from svan2d.vscene.render_session import RenderSession


class VSceneComposite(BaseVScene):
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
        scenes: Sequence[BaseVScene],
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
            TypeError: If one of them is not a scene
        """
        if not scenes:
            raise ValueError("Cannot create composite with empty scenes list")

        if str(direction) not in ("horizontal", "vertical", "overlay"):
            raise ValueError(
                f"direction must be 'horizontal', 'vertical', or 'overlay', got '{direction}'"
            )

        self._scenes = [require_scene(scene) for scene in scenes]
        self._direction: Literal["horizontal", "vertical", "overlay"] = direction
        self._gap = gap
        self._origin_override = origin

        # Use provided background or try to get from first scene
        if background is not None:
            self._background: Color | None = background
        else:
            self._background = self._scenes[0].background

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
    def scenes(self) -> list[BaseVScene]:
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
        frame = self._frame_at(frame_time, render_scale, width, height)

        drawing = dw.Drawing(frame.width, frame.height, origin=self.origin)
        if frame.background is not None:
            drawing.append(background_rect(frame.background))

        for placed in frame.scenes:
            child_drawing = placed.scene.to_drawing(
                frame_time=frame_time, render_scale=placed.scale, session=session
            )
            group = dw.Group(transform=svg_transform((Translate(placed.x, placed.y),)))
            for elem in child_drawing.elements:
                group.append(elem)
            # Carry over the child's defs (e.g. scene-level clip/mask paths):
            # they live in a separate registry, so copying only .elements would
            # leave clip-path/mask references dangling and unclipped.
            for child_def in child_drawing.other_defs:
                drawing.append_def(child_def)
            drawing.append(group)

        return drawing

    def _frame_at(
        self,
        frame_time: float,
        render_scale: float = 1.0,
        width: float | None = None,
        height: float | None = None,
    ) -> CompositeFrame:
        """Work out where the scenes stand.

        The arguments mean what they mean for to_drawing. The scenes are all at
        frame_time, and stay where they are.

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

        centered = self.origin == Origin.CENTER
        horizontal = self._direction == "horizontal"
        total = self._total_width if horizontal else self._total_height
        offset = -total / 2 * render_scale if centered else 0.0
        # Scenes overlap by a pixel so antialiasing leaves no seam between them
        overlap = 1 * render_scale

        placed = []
        for scene, own_scale in zip(self._scenes, self._scales):
            scale = own_scale * render_scale
            child_w = scene.width * scale
            child_h = scene.height * scale

            # The scene's top left corner
            x = -child_w / 2 if centered else 0.0
            y = -child_h / 2 if centered else 0.0
            if horizontal:
                x = offset
                offset += child_w + self._gap * render_scale
                offset -= overlap
            elif self._direction == "vertical":
                y = offset
                offset += child_h + self._gap * render_scale
                offset -= overlap

            if Origin(scene.origin) == Origin.CENTER:
                x, y = x + child_w / 2, y + child_h / 2
            placed.append(PlacedScene(scene, round(x), round(y), scale))

        return CompositeFrame(
            width=final_width,
            height=final_height,
            background=background_of(
                self._background, 1.0, self.origin, final_width, final_height
            ),
            scenes=placed,
        )

    def __repr__(self) -> str:
        return (
            f"VSceneComposite(scenes={len(self._scenes)}, "
            f"direction='{self._direction}', "
            f"size={self._total_width:.0f}x{self._total_height:.0f})"
        )
