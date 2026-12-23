from __future__ import annotations

import cairosvg

from svan2d.converter.svg_converter import SVGConverter


class CairoSvgConverter(SVGConverter):
    """SVGConverter implementation using cairosvg for conversions."""

    formats = frozenset({"png", "pdf"})
    parallel = True

    def _render(self, svg: str, path: str, format: str, width: int, height: int) -> None:
        render = cairosvg.svg2pdf if format == "pdf" else cairosvg.svg2png
        render(
            bytestring=svg.encode("utf-8"),
            write_to=path,
            output_width=width,
            output_height=height,
        )
