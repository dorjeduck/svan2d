"""Stripes pattern implementation"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import drawsvg as dw

from svan2d.core.point2d import Point2D

from .base import Pattern

if TYPE_CHECKING:
    from svan2d.core.color import Color


@dataclass(frozen=True)
class StripesPattern(Pattern):
    """Stripe pattern with alternating colored stripes

    Args:
        stripe_width: Width of each stripe
        color1: Color of first stripe
        color2: Color of second stripe
        angle: Rotation angle in degrees (0 = horizontal, 90 = vertical)

    Example:
        pattern = StripesPattern(
        ...     stripe_width=10,
        ...     color1=Color("#e74c3c"),
        ...     color2=Color("#c0392b"),
        ...     angle=45
        ... )
    """

    stripe_width: float
    color1: Color
    color2: Color
    angle: float = 0

    def __post_init__(self):
        if self.stripe_width <= 0:
            raise ValueError(f"stripe_width must be > 0, got {self.stripe_width}")

    def to_drawsvg(self, drawing: dw.Drawing | None = None) -> dw.Pattern:
        """Convert to drawsvg Pattern object"""
        import uuid

        from svan2d.primitive import RectangleRenderer, RectangleState

        pattern_id = f"pattern-{uuid.uuid4().hex[:8]}"

        tile_size = self.stripe_width * 2

        pattern = dw.Pattern(
            width=tile_size,
            height=tile_size,
            # Y-up, as every pos: the content lies above the tile's lower left corner
            viewBox=f"0 {-tile_size} {tile_size} {tile_size}",
            patternUnits="userSpaceOnUse",
            patternTransform=f"rotate({-self.angle})",
            id=pattern_id,
        )

        renderer = RectangleRenderer()

        # Two horizontal stripes, turned with the whole pattern
        for i, color in enumerate((self.color1, self.color2)):
            stripe_state = RectangleState(
                pos=Point2D(tile_size / 2, (i + 0.5) * self.stripe_width),
                width=tile_size,
                height=self.stripe_width,
                fill_color=color,
            )
            pattern.append(renderer.render(stripe_state, drawing))

        return pattern

    def interpolate(self, other: Pattern, t: float):
        """Interpolate between two StripesPattern instances"""
        if not isinstance(other, StripesPattern):
            # Step interpolation for different pattern types
            return self if t < 0.5 else other

        # Interpolate numeric values
        stripe_width = self.stripe_width + (other.stripe_width - self.stripe_width) * t
        angle = self.angle + (other.angle - self.angle) * t

        # Interpolate colors
        color1 = self.color1.interpolate(other.color1, t)
        color2 = self.color2.interpolate(other.color2, t)

        return StripesPattern(
            stripe_width=stripe_width, color1=color1, color2=color2, angle=angle
        )
