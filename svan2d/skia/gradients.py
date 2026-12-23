"""Gradients as Skia shaders.

svan2d writes its gradients with gradientUnits="userSpaceOnUse", so their points
are in the shape's own coordinates, those the geometry is drawn in: the shader
needs no bounding box and moves, turns and scales with the canvas.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import skia

from svan2d.primitive.effect.gradient import LinearGradient, RadialGradient

if TYPE_CHECKING:
    from svan2d.primitive.effect.gradient import Gradient


def supports_gradient(gradient: Gradient) -> bool:
    """Whether `gradient_shader` can turn this gradient into a Skia shader."""
    return isinstance(gradient, (LinearGradient, RadialGradient))


def gradient_shader(gradient: Gradient) -> skia.Shader:
    """The Skia shader painting what `gradient` paints in SVG."""
    assert isinstance(gradient, (LinearGradient, RadialGradient))
    colors, positions = [], []
    for stop in gradient.stops:
        colors.append(
            skia.ColorSetARGB(
                int(round(255 * stop.opacity)), stop.color.r, stop.color.g, stop.color.b
            )
        )
        # SVG moves a stop that comes before the one it follows up to it
        positions.append(max(stop.offset, positions[-1] if positions else 0.0))

    if isinstance(gradient, RadialGradient):
        return skia.GradientShader.MakeRadial(
            center=(gradient.center.x, gradient.center.y),
            radius=gradient.r,
            colors=colors,
            positions=positions,
        )
    if gradient.start == gradient.end:
        return skia.Shaders.Color(colors[-1])
    return skia.GradientShader.MakeLinear(
        points=[(gradient.start.x, gradient.start.y), (gradient.end.x, gradient.end.y)],
        colors=colors,
        positions=positions,
    )
