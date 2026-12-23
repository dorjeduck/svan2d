"""Base classes of the converters: they turn a frame of a scene into picture files."""

from __future__ import annotations

import tempfile
from abc import ABC, abstractmethod
from collections.abc import Iterable
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar

from svan2d.converter.size import page_size, pixel_size

if TYPE_CHECKING:
    from svan2d.vscene.base_vscene import BaseVScene

# Every format a converter can write, by its name for people, and who writes it
_FORMATS = {
    "png": ("PNG", "any converter"),
    "pdf": ("PDF", "CairoSVG, Inkscape, ImageMagick or Playwright"),
    "webp": ("WebP", "the Skia converter"),
    "jpg": ("JPEG", "the Skia converter"),
}

_FORMATS_BY_EXTENSION = {
    ".png": ["png"],
    ".pdf": ["pdf"],
    ".webp": ["webp"],
    ".jpg": ["jpg"],
    ".jpeg": ["jpg"],
}


class ConversionError(RuntimeError):
    """A file that was asked for could not be written."""


class Converter(ABC):
    """Turns a frame of a scene into picture files.

    A subclass states the ``formats`` it writes and writes one file at a time.
    What is asked of it here is either on disk afterwards, or an error.
    """

    formats: ClassVar[frozenset[str]]

    def convert(
        self,
        scene: BaseVScene,
        output_file: str,
        frame_time: float = 0.0,
        formats: Iterable[str] | None = None,
        png_width_px: int | None = None,
        png_height_px: int | None = None,
        png_thumb_width_px: int | None = None,
        png_thumb_height_px: int | None = None,
        pdf_inch_width: float | None = None,
        pdf_inch_height: float | None = None,
        webp_quality: int | None = None,
        jpg_quality: int | None = None,
    ) -> dict[str, str]:
        """Write the scene as it is at a time, in each of the formats.

        Args:
            scene: The scene to convert.
            output_file: Path of the files; each gets the extension of its format.
            frame_time: Time to convert, 0 to 1.
            formats: "png", "pdf", "webp", "jpg", and "png_thumb" for a small PNG
                beside them. None takes the extension's, or PNG and PDF.
            png_width_px, png_height_px: Size of the PNG, WebP and JPEG.
            png_thumb_width_px, png_thumb_height_px: Size the thumbnail fits in.
            pdf_inch_width, pdf_inch_height: Size of the PDF page.
            webp_quality: 0-100, None for lossless.
            jpg_quality: 0-100, required for JPEG.

        Returns:
            The path of each file, by its format.

        Raises:
            ConversionError: If one of them could not be written. A format this
                converter doesn't write is refused before anything is written.
        """
        path = Path(output_file)
        wanted = (
            list(formats)
            if formats is not None
            else _FORMATS_BY_EXTENSION.get(path.suffix.lower(), ["png", "pdf"])
        )
        self._check_formats(wanted)

        width, height = pixel_size(scene, png_width_px, png_height_px)
        quality = {"webp": webp_quality, "jpg": jpg_quality}

        files: dict[str, str] = {}
        for format in wanted:
            if format == "png_thumb":
                continue
            target = str(path.with_suffix(f".{format}"))
            if format == "pdf":
                page = page_size(scene, pdf_inch_width, pdf_inch_height)
                self._write_pdf(scene, target, frame_time, *page)
            else:
                self._write_picture(
                    scene, target, format, frame_time, width, height, quality.get(format)
                )
            files[format] = target

        if "png_thumb" in wanted:
            thumbnail = str(path.with_suffix(".thumb.png"))
            bounds = pixel_size(scene, png_thumb_width_px, png_thumb_height_px)
            if "png" in files:
                _write_thumbnail(files["png"], thumbnail, bounds)
            else:
                with tempfile.TemporaryDirectory() as folder:
                    full = str(Path(folder) / "full.png")
                    self._write_picture(
                        scene, full, "png", frame_time, width, height, None
                    )
                    _write_thumbnail(full, thumbnail, bounds)
            files["png_thumb"] = thumbnail

        return files

    def _check_formats(self, wanted: Iterable[str]) -> None:
        for format in wanted:
            needed = "png" if format == "png_thumb" else format
            if needed not in self.formats:
                name, writers = _FORMATS.get(needed, (needed, "no converter"))
                raise ConversionError(
                    f"{type(self).__name__} does not write {name}; {writers} does."
                )

    @abstractmethod
    def _write_picture(
        self,
        scene: BaseVScene,
        path: str,
        format: str,
        frame_time: float,
        width: int,
        height: int,
        quality: int | None,
    ) -> None:
        """Write one PNG, WebP or JPEG file, of a size in pixels."""

    def _write_pdf(
        self,
        scene: BaseVScene,
        path: str,
        frame_time: float,
        inch_width: float,
        inch_height: float,
    ) -> None:
        """Write one PDF file. For converters with "pdf" among their formats."""
        raise NotImplementedError


class PixelConverter(Converter):
    """A converter that draws in memory and can hand over a frame's pixels, so a
    video needs no picture files."""

    @abstractmethod
    def frame_pixels(
        self, scene: BaseVScene, frame_time: float, width_px: int, height_px: int
    ) -> bytes | bytearray:
        """One frame's pixels: RGBA, row by row, not premultiplied."""


def _write_thumbnail(picture: str, path: str, bounds: tuple[int, int]) -> None:
    from PIL import Image

    with Image.open(picture) as image:
        image.thumbnail(bounds)
        image.save(path)
