from __future__ import annotations

from svan2d.converter.svg_converter import SVGConverter


class ResvgSvgConverter(SVGConverter):
    """SVGConverter implementation using the Rust `resvg` library via `resvg-py`.

    PNG only. PDF is not supported by resvg; use Cairo or Playwright for PDF.

    Custom fonts can be supplied via `font_files` (explicit paths) or
    `font_dirs` (scanned for font files). Both lists are passed through to
    resvg's fontdb. By default, system fonts are also scanned; pass
    `skip_system_fonts=True` to render with only the supplied fonts.
    """

    formats = frozenset({"png"})
    parallel = True

    def __init__(
        self,
        font_files: list[str] | None = None,
        font_dirs: list[str] | None = None,
        skip_system_fonts: bool = False,
    ) -> None:
        self.font_files = font_files
        self.font_dirs = font_dirs
        self.skip_system_fonts = skip_system_fonts

    def _render(self, svg: str, path: str, format: str, width: int, height: int) -> None:
        import resvg_py

        png = resvg_py.svg_to_bytes(
            svg_string=svg,
            width=width,
            height=height,
            font_files=self.font_files,
            font_dirs=self.font_dirs,
            skip_system_fonts=self.skip_system_fonts,
        )
        with open(path, "wb") as f:
            f.write(png)
