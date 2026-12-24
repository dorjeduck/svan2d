"""Star renderer implementation using new architecture"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

import drawsvg as dw

from .base import Renderer

if TYPE_CHECKING:
    from ..state.star import StarState




class StarRenderer(Renderer["StarState"]):
    """Renderer class for rendering star elements"""

    def _render_core(
        self, state: "StarState", drawing: dw.Drawing | None = None
    ) -> dw.Lines:
        """Render the star renderer (geometry only) with the given state

        Args:
            state (StarState): The state of the star renderer.

        Returns:
            drawsvg Lines object for the star renderer geometry.
        """

        # Calculate star points
        coords = []
        num_points = max(3, state.num_points_star)  # Minimum 3 points

        for i in range(num_points * 2):  # Double for inner and outer points
            angle = (i * math.pi) / num_points  # Start from East (0°)
            if i % 2 == 0:  # Outer points
                radius = state.outer_radius
            else:  # Inner points
                radius = state.inner_radius

            # Remove manual rotation
            x = radius * math.cos(angle)
            y = -radius * math.sin(angle)  # Negate y: local SVG Y-down, user Y-up
            coords.extend([x, y])  # Flatten coordinates for Lines

        # Create lines with star points
        lines_kwargs = {
            "close": True,
        }  # Close the polygon
        self._set_fill_and_stroke_kwargs(state, lines_kwargs, drawing)

        # Create Lines with flattened coordinates
        return dw.Lines(*coords, **lines_kwargs)
