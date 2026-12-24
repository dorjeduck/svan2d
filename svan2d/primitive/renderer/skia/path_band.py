"""Skia renderer for PathBandState — faithful mirror of PathBandRenderer."""

from __future__ import annotations

import skia

from svan2d.core.color import Color
from svan2d.primitive.renderer.skia._common import _CAP, _JOIN
from svan2d.primitive.state.path_band import PathBandState
from svan2d.skia.base import SkiaContext, SkiaRenderer, skia_color
from svan2d.skia.gradients import gradient_shader


class PathBandSkiaRenderer(SkiaRenderer["PathBandState"]):
    """One line per segment, with per-segment stroke color/gradient/opacity/width.

    Mirrors PathBandRenderer: per-segment values override the shared stroke, and
    a segment's gradient its color. Y is negated (Y-up → Y-down).
    """

    def draw_core(self, canvas, state: PathBandState, ctx: SkiaContext) -> None:
        cap = _CAP.get(state.stroke_linecap or "", skia.Paint.kButt_Cap)
        join = _JOIN.get(state.stroke_linejoin or "", skia.Paint.kMiter_Join)

        opacities = state.stroke_opacities
        widths = state.stroke_widths
        colors = state.stroke_colors
        gradients = state.stroke_gradients

        # The shared stroke, as _set_fill_and_stroke_kwargs writes it: a gradient
        # leaves out the opacity, no stroke at all the width too, and SVG's
        # default for either is 1.
        shared_gradient = state.stroke_gradient
        shared_color = (
            state.stroke_color
            if state.stroke_color is not None and state.stroke_width > 0
            else Color.NONE
        )
        has_shared = shared_gradient is not None or not shared_color.is_none()
        shared_width = state.stroke_width if has_shared else 1.0
        shared_opacity = (
            state.stroke_opacity
            if shared_gradient is None and not shared_color.is_none()
            else 1.0
        )

        for i, (a, b) in enumerate(state.segments):
            gradient = gradients[i] if gradients is not None and i < len(gradients) else None
            color = colors[i] if colors is not None and i < len(colors) else None
            if gradient is None and (color is None or color.is_none()):
                gradient, color = shared_gradient, shared_color
                if gradient is None and color.is_none():
                    continue
            width = widths[i] if widths is not None and i < len(widths) else shared_width
            if width <= 0:
                continue
            opacity = (
                opacities[i]
                if opacities is not None and i < len(opacities)
                else shared_opacity
            )

            paint = skia.Paint(
                AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=float(width)
            )
            if gradient is not None:
                paint.setShader(gradient_shader(gradient))
                paint.setAlphaf(opacity)
            elif color is not None:
                paint.setColor(skia_color(color, opacity))
            paint.setStrokeCap(cap)
            paint.setStrokeJoin(join)
            canvas.drawLine(a.x, -a.y, b.x, -b.y, paint)
