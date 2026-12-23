from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

from svan2d.converter.converter import ConversionError
from svan2d.converter.svg_converter import SVGConverter


class ImageMagickSvgConverter(SVGConverter):
    """
    SVGConverter implementation using ImageMagick (convert command) for conversions.

    Requires ImageMagick to be installed on the system.
    Works with both ImageMagick 6 (convert) and ImageMagick 7 (magick convert).
    """

    formats = frozenset({"png", "pdf"})
    # A PDF holds the picture's pixels, so they are as many as its density says
    pdf_px_per_inch = 300

    def __init__(self, use_magick_prefix: bool = False):
        """
        Initialize the ImageMagick converter.

        Args:
            use_magick_prefix: If True, uses 'magick convert' (ImageMagick 7).
                             If False, uses 'convert' (ImageMagick 6).
        """
        self.use_magick_prefix = use_magick_prefix

    def _render(self, svg: str, path: str, format: str, width: int, height: int) -> None:
        if format == "pdf":
            options = ["-units", "PixelsPerInch", "-page", f"{width}x{height}"]
        else:
            options = ["-quality", "95"]  # High quality PNG

        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "frame.svg"
            source.write_text(svg, encoding="utf-8")
            command = [
                *(["magick", "convert"] if self.use_magick_prefix else ["convert"]),
                str(source),
                "-background",
                "white",
                "-flatten",  # Flatten layers to ensure white background
                "-resize",
                f"{width}x{height}!",  # Force exact dimensions
                "-density",
                str(self.pdf_px_per_inch),
                *options,
                path,
            ]
            try:
                subprocess.run(command, check=True, capture_output=True, text=True)
            except subprocess.CalledProcessError as e:
                raise ConversionError(f"ImageMagick conversion failed: {e.stderr}") from e
            except FileNotFoundError as e:
                raise ConversionError(
                    "ImageMagick not found. Please install ImageMagick:\n"
                    "  - Ubuntu/Debian: sudo apt-get install imagemagick\n"
                    "  - macOS: brew install imagemagick\n"
                    "  - Windows: Download from https://imagemagick.org/script/download.php"
                ) from e
