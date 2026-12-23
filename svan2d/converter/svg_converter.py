"""Base class of the converters that work from a frame's SVG."""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Iterator
from contextlib import contextmanager
from functools import cached_property
from typing import TYPE_CHECKING, ClassVar

from svan2d.converter.converter import ConversionError, Converter
from svan2d.converter.size import UNITS_PER_INCH

if TYPE_CHECKING:
    from svan2d.vscene.base_vscene import BaseVScene
    from svan2d.vscene.render_session import RenderSession


class SVGConverter(Converter):
    """Converts a frame by way of its SVG: a subclass only renders SVG text.

    Whatever goes wrong on the way is a ConversionError.
    """

    # Whether render_svg_to_png may run in several threads at once
    parallel: ClassVar[bool] = False

    # Resolution of the SVG a PDF is made from
    pdf_px_per_inch: ClassVar[int] = UNITS_PER_INCH

    @cached_property
    def _session(self) -> RenderSession:
        """One render session for every frame this converter makes an SVG of."""
        from svan2d.vscene.render_session import RenderSession

        return RenderSession()

    @abstractmethod
    def _render(self, svg: str, path: str, format: str, width: int, height: int) -> None:
        """Render SVG text to one file, a "png" or, if it writes them, a "pdf"."""

    def render_svg_to_png(self, svg: str, path: str, width: int, height: int) -> None:
        """Render SVG text made elsewhere to a PNG file, for parallel rendering."""
        with self._conversion_errors():
            self._render(svg, path, "png", width, height)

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
        with self._conversion_errors():
            svg = self._scaled_svg(scene, frame_time, width, height)
            self._render(svg, path, format, width, height)

    def _write_pdf(
        self,
        scene: BaseVScene,
        path: str,
        frame_time: float,
        inch_width: float,
        inch_height: float,
    ) -> None:
        width = round(inch_width * self.pdf_px_per_inch)
        height = round(inch_height * self.pdf_px_per_inch)
        with self._conversion_errors():
            svg = self._scaled_svg(scene, frame_time, width, height)
            self._render(svg, path, "pdf", width, height)

    @contextmanager
    def _conversion_errors(self) -> Iterator[None]:
        try:
            yield
        except ConversionError:
            raise
        except Exception as e:
            raise ConversionError(f"{type(self).__name__}: {e}") from e

    def _scaled_svg(
        self, scene: BaseVScene, frame_time: float, width: int, height: int
    ) -> str:
        """The frame's SVG, fitted into the size with its proportions kept."""
        return scene.to_svg(
            render_scale=min(width / scene.width, height / scene.height),
            frame_time=frame_time,
            width=width,
            height=height,
            log=False,
            session=self._session,
        )
