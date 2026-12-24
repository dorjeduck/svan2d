"""Abstract base class for filters"""

from __future__ import annotations

from abc import abstractmethod

import drawsvg as dw

from svan2d.core.interpolatable import Interpolatable


class Filter(Interpolatable):
    """Abstract base class for SVG filter effects

    All filter subclasses must implement to_drawsvg() to convert
    to a drawsvg FilterItem object, and blend() to blend with their own kind.
    """

    @abstractmethod
    def to_drawsvg(self) -> dw.FilterItem:
        """Convert to drawsvg FilterItem object

        Returns:
            drawsvg FilterItem object ready to use as filter
        """
        pass
