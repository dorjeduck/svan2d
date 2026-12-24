"""Circle renderer implementation using new architecture"""

from __future__ import annotations

from typing import TYPE_CHECKING

import drawsvg as dw

from .base import Renderer

if TYPE_CHECKING:
    from ..state.circle import CircleState


class CircleRenderer(Renderer["CircleState"]):
    """Renderer class for rendering circle elements"""

    def _render_core(
        self, state: "CircleState", drawing: dw.Drawing | None = None
    ) -> dw.Circle:
        """Render the core circle geometry centered at origin (0,0)"""
        circle_kwargs = {
            "cx": 0,
            "cy": 0,
            "r": state.radius,
        }
        self._set_fill_and_stroke_kwargs(state, circle_kwargs, drawing)
        # Add stroke dash array if specified
        if state.stroke_dasharray:
            circle_kwargs["stroke_dasharray"] = state.stroke_dasharray

        return dw.Circle(**circle_kwargs)
