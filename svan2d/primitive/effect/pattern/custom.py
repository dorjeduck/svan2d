"""Custom pattern implementation"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import drawsvg as dw

from .base import Pattern

if TYPE_CHECKING:
    from svan2d.core.color import Color


@dataclass(frozen=True)
class CustomPattern(Pattern):
    """Custom pattern with arbitrary content

    A pattern defines a small graphic tile that repeats to fill a shape.
    The pattern tile can contain any shapes (circles, rectangles, paths, etc.)

    Args:
        width: Pattern tile width
        height: Pattern tile height
        content: Tuple of (state, renderer) pairs defining pattern content,
                placed from the tile's lower left corner in the units of
                width and height
        pattern_units: "userSpaceOnUse" or "objectBoundingBox"

    Example:
        from svan2d.primitive import CircleState, CircleRenderer
        from svan2d.core import Color, Point2D
        # Custom pattern with circle
        circle_state = CircleState(pos=Point2D(10, 10), radius=5, fill_color=Color("red"))
        circle_renderer = CircleRenderer()
        pattern = CustomPattern(
        ...     width=20,
        ...     height=20,
        ...     content=((circle_state, circle_renderer),)
        ... )
    """

    width: float
    height: float
    content: tuple[tuple[Any, Any], ...]  # (state, renderer) pairs
    pattern_units: str = "userSpaceOnUse"

    def __post_init__(self):
        if self.width <= 0:
            raise ValueError(f"width must be > 0, got {self.width}")
        if self.height <= 0:
            raise ValueError(f"height must be > 0, got {self.height}")
        if not self.content:
            raise ValueError("Pattern must have at least one content item")

    def to_drawsvg(self, drawing: dw.Drawing | None = None) -> dw.Pattern:
        """Convert to drawsvg Pattern object"""
        import uuid

        pattern_id = f"pattern-{uuid.uuid4().hex[:8]}"

        pattern = dw.Pattern(
            width=self.width,
            height=self.height,
            # Y-up, as every pos: the content lies above the tile's lower left corner
            viewBox=f"0 {-self.height} {self.width} {self.height}",
            patternUnits=self.pattern_units,
            id=pattern_id,
        )

        # Render each content item into the pattern
        for state, renderer in self.content:
            element = renderer.render(state, drawing)
            pattern.append(element)

        return pattern

    def blend(self, other: CustomPattern, t: float) -> CustomPattern:
        """Custom patterns use step interpolation"""
        return self if t < 0.5 else other
