"""Ellipse renderer implementation using new architecture"""

from __future__ import annotations

from typing import TYPE_CHECKING

import drawsvg as dw

from .base import Renderer

if TYPE_CHECKING:
    from ..state.ellipse import EllipseState


class EllipseRenderer(Renderer["EllipseState"]):
    """Renderer class for rendering ellipse elements"""

    def _render_core(
        self, state: "EllipseState", drawing: dw.Drawing | None = None
    ) -> dw.Ellipse:
        """Render the ellipse renderer (geometry only) with the given state

        Returns:
            drawsvg Ellipse object
        """

        # Create ellipse centered at origin with scaled radii
        ellipse_kwargs = {
            "cx": 0,
            "cy": 0,
            "rx": state.rx,
            "ry": state.ry,
        }

        self._set_fill_and_stroke_kwargs(state, ellipse_kwargs, drawing)

        return dw.Ellipse(**ellipse_kwargs)
