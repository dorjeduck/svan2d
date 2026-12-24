"""Abstract base class for gradients"""

from __future__ import annotations

from abc import abstractmethod

import drawsvg as dw

from svan2d.core.interpolatable import Interpolatable


class Gradient(Interpolatable):
    """Abstract base class for gradient fills and strokes

    All gradient subclasses must implement to_drawsvg() to convert
    to a drawsvg gradient, and blend() to blend with their own kind.
    """

    @abstractmethod
    def to_drawsvg(self) -> dw.LinearGradient | dw.RadialGradient:
        """Convert to drawsvg gradient object

        Returns:
            drawsvg gradient object ready to use as fill/stroke
        """
        pass
