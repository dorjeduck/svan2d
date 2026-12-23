"""How large a picture of a scene is, when only part of its size is given."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from svan2d.vscene.base_vscene import BaseVScene

# What a scene unit is on paper, as a pixel in CSS
UNITS_PER_INCH = 96


def pixel_size(
    scene: BaseVScene, width: float | None = None, height: float | None = None
) -> tuple[int, int]:
    """The size of a picture in pixels.

    A missing side follows from the scene's proportions; without either, a scene
    unit is a pixel. Both sides are even, as video codecs like h264 require.
    """
    if width is None and height is None:
        width, height = scene.width, scene.height
    elif height is None:
        assert width is not None
        height = width * (scene.height / scene.width)
    elif width is None:
        width = height * (scene.width / scene.height)
    return _round_to_even(width), _round_to_even(height)


def page_size(
    scene: BaseVScene, width: float | None = None, height: float | None = None
) -> tuple[float, float]:
    """The size of a PDF page in inches.

    A missing side follows from the scene's proportions; without either, the page
    is as large as the scene, at UNITS_PER_INCH.
    """
    if width is None and height is None:
        return scene.width / UNITS_PER_INCH, scene.height / UNITS_PER_INCH
    if height is None:
        assert width is not None
        height = width * (scene.height / scene.width)
    elif width is None:
        width = height * (scene.width / scene.height)
    return width, height


def _round_to_even(value: float) -> int:
    rounded = int(round(value))
    return rounded + rounded % 2
