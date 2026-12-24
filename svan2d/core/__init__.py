"""Core utilities for svan2d.

Provides fundamental types and utilities:
- Color: Immutable RGB color with interpolation and format conversion
- Point2D / MutablePoint2D: 2D point types (immutable and pooled-mutable)
- Em: a length as a share of the font size
- Interpolatable: base class for values that blend themselves
- Logging: Configurable logging system
- Scalar functions: lerp, log_lerp, angle, step, inbetween, circular_midpoint,
  gaussian_smooth, gaussian_smooth_2d
"""

from .color import Color, ColorSpace, ColorTuple, color_to_oklab, oklab_to_color
from .em import Em, letter_spacing_px, scale_letter_spacing
from .enums import Origin
from .interpolatable import Interpolatable
from .logger import (
    configure_logging,
    get_logger,
)
from .mutable_point2d import (
    MutablePoint2D,
    MutablePoint2DPool,
    get_pooled_point,
    reset_point_pool,
)
from .point2d import Point2D, Points2D
from .scalar_functions import (
    angle,
    circular_midpoint,
    gaussian_smooth,
    gaussian_smooth_2d,
    inbetween,
    lerp,
    log_lerp,
    step,
)
from .splines import catmull_rom_2d, densify_catmull_rom

__all__ = [
    "Color",
    "ColorTuple",
    "ColorSpace",
    "Em",
    "letter_spacing_px",
    "scale_letter_spacing",
    "Origin",
    "Interpolatable",
    "configure_logging",
    "get_logger",
    "Point2D",
    "Points2D",
    "MutablePoint2D",
    "MutablePoint2DPool",
    "get_pooled_point",
    "reset_point_pool",
    "color_to_oklab",
    "oklab_to_color",
    "lerp",
    "log_lerp",
    "angle",
    "step",
    "inbetween",
    "circular_midpoint",
    "gaussian_smooth",
    "gaussian_smooth_2d",
    "catmull_rom_2d",
    "densify_catmull_rom",
]
