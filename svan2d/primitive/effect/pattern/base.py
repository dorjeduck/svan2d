"""Abstract base class for patterns"""

from __future__ import annotations

from abc import abstractmethod
from dataclasses import dataclass

import drawsvg as dw

from svan2d.core.interpolatable import Interpolatable


@dataclass(frozen=True)
class Pattern(Interpolatable):
    """Abstract base class for SVG pattern fills

    All pattern subclasses must implement to_drawsvg() to convert
    to a drawsvg Pattern object, and blend() to blend with their own kind.
    """

    @abstractmethod
    def to_drawsvg(self, drawing: dw.Drawing | None = None) -> dw.Pattern:
        """Convert to drawsvg Pattern object

        Args:
            drawing: Optional drawing for nested defs (clips, masks, etc.)

        Returns:
            drawsvg Pattern object ready to use as fill/stroke
        """
        pass
