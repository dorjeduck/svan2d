"""What a scene shows at one time, worked out once for SVG and Skia.

A scene's _frame_at gives its frame, as VElementGroup._frame_in gives a group's:
which elements are there in which order, at which time, and what is where. The
SVG and the Skia route both draw from it, each in its own way. Sizes and places
are in output pixels, measured from the scene's origin.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from svan2d.core.enums import Origin

if TYPE_CHECKING:
    from svan2d.core.color import Color
    from svan2d.core.transform import Transform
    from svan2d.transition.pause.pause_descriptor import PauseOverlay
    from svan2d.velement.base_velement import Drawn
    from svan2d.vscene.base_vscene import BaseVScene


@dataclass(frozen=True)
class Background:
    """The rectangle a scene lays under everything."""

    color: Color
    opacity: float
    x: float
    y: float
    width: float
    height: float


@dataclass(frozen=True)
class OverlayFrame:
    """A pause overlay while it is shown."""

    overlay: PauseOverlay
    time: float  # The overlay's own, 0 to 1 across the pause
    opacity: float


@dataclass(frozen=True)
class SceneFrame:
    """A VScene at one time."""

    width: float
    height: float
    background: Background | None
    time: float  # What the elements are at, after reverse, easing and pauses
    camera: Transform  # In scene units: the output scale goes around it
    drawn: list[Drawn]
    overlays: list[OverlayFrame]


@dataclass(frozen=True)
class PlacedScene:
    """A scene in a composite: where its origin stands and at what scale it is."""

    scene: BaseVScene
    x: int
    y: int
    scale: float


@dataclass(frozen=True)
class CompositeFrame:
    """A VSceneComposite at any time."""

    width: float
    height: float
    background: Background | None
    scenes: list[PlacedScene]


def background_of(
    color: Color | None, opacity: float, origin: Origin, width: float, height: float
) -> Background | None:
    """The background that fills a picture of this size, None if it shows nothing."""
    # `not color` rather than `is None`: the default background is Color.NONE,
    # which is an object but falsy.
    if not color or opacity <= 0.0:
        return None
    x, y = (-width / 2, -height / 2) if origin == Origin.CENTER else (0, 0)
    return Background(color, opacity, x, y, width, height)
