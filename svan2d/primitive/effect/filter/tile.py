"""Tile filter"""

from __future__ import annotations

from dataclasses import dataclass

import drawsvg as dw

from .base import Filter


@dataclass(frozen=True)
class TileFilter(Filter):
    """Tile filter - repeats the input graphic as tiles

    Args:
        in_: Input source to tile

    Example:
        tile = TileFilter(in_='SourceGraphic')
    """

    in_: str = "SourceGraphic"

    def to_drawsvg(self) -> dw.FilterItem:
        """Convert to drawsvg FilterItem object"""
        return dw.FilterItem("feTile", in_=self.in_)

    def blend(self, other: TileFilter, t: float) -> TileFilter:
        """Interpolate between two TileFilter instances"""
        in_ = self.in_ if t < 0.5 else other.in_
        return TileFilter(in_=in_)
