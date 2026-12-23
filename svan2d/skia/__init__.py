"""Skia canvas rendering backend (opt-in, PNG, WebP and JPEG).

An alternative to the State -> Renderer -> drawsvg -> SVG -> rasterizer pipeline:
here State -> SkiaRenderer -> skia.Canvas draw calls -> PNG/WebP/JPEG, bypassing SVG entirely.

This is much faster for image-heavy scenes (resvg-py spends ~1s per embedded image;
skia draws it in ~2ms). It is selected explicitly via ConverterType.SKIA and is NOT
the default. Before the first frame the scene is checked once (check_scene); when
it uses a feature the Skia backend does not implement (filters, gradients, or an
unregistered state), the converter stops with SkiaUnsupported, listing each one.
There is no fallback: choosing another converter is the caller's decision.

A state declares its default Skia renderer with @skia_renderer("module:Class")
ON THE STATE CLASS (defined in svan2d.primitive.registry, alongside the drawsvg
@renderer), the dotted path keeping skia off the import path until resolved.
Custom state classes may override State.get_skia_renderer_class(); individual
elements may pass skia_renderer=... to VElement. What has an SVG renderer of its
own needs a Skia renderer of its own: one inherited from a parent class would
draw something else, so check_scene reports it.
"""

from svan2d.primitive.registry import get_skia_renderer_for_state, skia_renderer
from svan2d.skia.base import SkiaContext, SkiaRenderer, SkiaUnsupported
from svan2d.skia.support import check_scene

__all__ = [
    "SkiaRenderer",
    "SkiaContext",
    "SkiaUnsupported",
    "skia_renderer",
    "get_skia_renderer_for_state",
    "check_scene",
]
