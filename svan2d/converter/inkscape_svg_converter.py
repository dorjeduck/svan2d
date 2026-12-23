from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

from svan2d.converter.svg_converter import SVGConverter


class InkscapeSvgConverter(SVGConverter):
    """SVGConverter implementation using Inkscape CLI for conversions."""

    formats = frozenset({"png", "pdf"})

    def _render(self, svg: str, path: str, format: str, width: int, height: int) -> None:
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "frame.svg"
            source.write_text(svg, encoding="utf-8")
            subprocess.run(
                [
                    "inkscape",
                    str(source),
                    f"--export-type={format}",
                    f"--export-width={width}",
                    f"--export-height={height}",
                    f"--export-filename={path}",
                ],
                check=True,
            )
