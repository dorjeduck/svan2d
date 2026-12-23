"""Abstract base class for converting SVG to other formats (PNG, PDF)."""
from __future__ import annotations

from abc import ABC, abstractmethod
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING

from svan2d.core.logger import get_logger

if TYPE_CHECKING:
    from svan2d.vscene.base_vscene import BaseVScene
    from svan2d.vscene.render_session import RenderSession

logger = get_logger()


class SVGConverter(ABC):
    """Abstract base class for converting SVG files to other formats like PNG and PDF."""

    @cached_property
    def _session(self) -> RenderSession:
        """One render session for every frame this converter makes an SVG of."""
        from svan2d.vscene.render_session import RenderSession

        return RenderSession()

    def convert(
        self,
        scene: BaseVScene,
        output_file: str,
        frame_time: float | None = 0.0,
        formats: list[str] | None = None,
        png_width_px: int | None = None,
        png_height_px: int | None = None,
        png_thumb_width_px: int | None = None,
        png_thumb_height_px: int | None = None,
        pdf_inch_width: float | None = None,
        pdf_inch_height: float | None = None,
        webp_quality: int | None = None,
        jpg_quality: int | None = None,
    ) -> dict:
        if formats is None:
            if output_file.lower().endswith(".png"):
                formats = ["png"]
            elif output_file.lower().endswith(".pdf"):
                formats = ["pdf"]
            elif output_file.lower().endswith(".webp"):
                formats = ["webp"]
            elif output_file.lower().endswith((".jpg", ".jpeg")):
                formats = ["jpg"]
            else:
                formats = ["png", "pdf"]

        output = {fmt: str(Path(output_file).with_suffix(f".{fmt}")) for fmt in formats}

        if "png_thumb" in formats:
            formats.remove("png_thumb")
            do_thumb = True
        else:
            do_thumb = False

        result = self._convert(
            scene,
            output,
            frame_time,
            formats,
            png_width_px=png_width_px,
            png_height_px=png_height_px,
            pdf_inch_width=pdf_inch_width,
            pdf_inch_height=pdf_inch_height,
            webp_quality=webp_quality,
            jpg_quality=jpg_quality,
        )

        # A conversion that failed carries an error and no files, so there is
        # nothing to make a thumbnail from — hand the error back rather than
        # reaching for a PNG that was never written.
        if not result.get("success"):
            return result

        if "png" in formats and do_thumb:

            try:
                from PIL import Image
            except ImportError:
                logger.warning(
                    "Pillow not installed. Skipping thumbnail generation. Install with: pip install Pillow"
                )
            else:
                thumb_path = Path(result["png"]).with_suffix(".thumb.png")
                # create thumbnail for result['png']

                png_thumb_width_px, png_thumb_height_px = self._infer_dimensions(
                    scene, png_thumb_width_px, png_thumb_height_px
                )

                assert png_thumb_width_px is not None
                assert png_thumb_height_px is not None

                with Image.open(result["png"]) as img:
                    img.thumbnail((png_thumb_width_px, png_thumb_height_px))
                    img.save(thumb_path)

                    result["png_thumb"] = str(thumb_path)

        return result

    def _convert(
        self,
        scene: BaseVScene,
        output: dict,
        frame_time: float | None = 0.0,
        formats: list | None = None,
        png_width_px: int | None = None,
        png_height_px: int | None = None,
        pdf_inch_width: float | None = None,
        pdf_inch_height: float | None = None,
        webp_quality: int | None = None,
        jpg_quality: int | None = None,
    ) -> dict:
        if formats is None:
            formats = ["png", "pdf"]

        success = True
        _pdf: dict | None = None
        _png: dict | None = None
        _webp: dict | None = None
        _jpg: dict | None = None

        ret = {}

        if "pdf" in formats:
            inch_width, inch_height = self._infer_dimensions(
                scene, pdf_inch_width, pdf_inch_height
            )
            _pdf = self._convert_to_pdf(
                scene,
                output["pdf"],
                frame_time=frame_time,
                inch_width=inch_width,
                inch_height=inch_height,
            )
            success = success and _pdf["success"]
            if _pdf["success"]:
                logger.debug(
                    f"PDF exported to {_pdf['output']} ({self.__class__.__name__})"
                )
                ret["pdf"] = _pdf["output"]

        if "png" in formats:

            width_px, height_px = self._infer_dimensions(
                scene, png_width_px, png_height_px
            )

            _png = self._convert_to_png(
                scene,
                output["png"],
                frame_time,
                width_px=width_px,
                height_px=height_px,
            )
            success = success and _png["success"]
            if _png["success"]:
                ret["png"] = _png["output"]
                logger.debug(
                    f"PNG exported to {_png['output']} ({self.__class__.__name__})"
                )

        if "webp" in formats:
            width_px, height_px = self._infer_dimensions(
                scene, png_width_px, png_height_px
            )

            _webp = self._convert_to_webp(
                scene,
                output["webp"],
                frame_time,
                width_px=width_px,
                height_px=height_px,
                quality=webp_quality,
            )
            success = success and _webp["success"]
            if _webp["success"]:
                ret["webp"] = _webp["output"]
                logger.debug(
                    f"WebP exported to {_webp['output']} ({self.__class__.__name__})"
                )

        if "jpg" in formats:
            width_px, height_px = self._infer_dimensions(
                scene, png_width_px, png_height_px
            )

            _jpg = self._convert_to_jpg(
                scene,
                output["jpg"],
                frame_time,
                width_px=width_px,
                height_px=height_px,
                quality=jpg_quality,
            )
            success = success and _jpg["success"]
            if _jpg["success"]:
                ret["jpg"] = _jpg["output"]
                logger.debug(
                    f"JPEG exported to {_jpg['output']} ({self.__class__.__name__})"
                )

        if success:
            return {
                "success": True,
                "png": ret.get("png"),
                "pdf": ret.get("pdf"),
                "webp": ret.get("webp"),
                "jpg": ret.get("jpg"),
            }
        else:
            errors = ""
            if _pdf is not None:
                if not _pdf.get("success", False):
                    errors += f"PDF Error: {_pdf.get('error', 'Unknown error')}\n"
            if _png is not None:
                if not _png.get("success", False):
                    errors += f"PNG Error: {_png.get('error', 'Unknown error')}\n"
            if _webp is not None:
                if not _webp.get("success", False):
                    errors += f"WebP Error: {_webp.get('error', 'Unknown error')}\n"
            if _jpg is not None:
                if not _jpg.get("success", False):
                    errors += f"JPEG Error: {_jpg.get('error', 'Unknown error')}\n"
            logger.error(f"SVG export error {errors}")
            return {"success": False, "error": errors}

    @abstractmethod
    def _convert_to_png(
        self,
        scene: BaseVScene,
        output_file: str,
        frame_time: float | None = 0.0,
        width_px: int | None = None,
        height_px: int | None = None,
    ) -> dict:
        pass

    @abstractmethod
    def _convert_to_pdf(
        self,
        scene: BaseVScene,
        output_file: str,
        frame_time: float | None = 0.0,
        inch_width: int | None = None,
        inch_height: int | None = None,
    ) -> dict:
        pass

    @abstractmethod
    def _convert_to_webp(
        self,
        scene: BaseVScene,
        output_file: str,
        frame_time: float | None = 0.0,
        width_px: int | None = None,
        height_px: int | None = None,
        quality: int | None = None,
    ) -> dict:
        pass

    def _convert_to_jpg(
        self,
        scene: BaseVScene,
        output_file: str,
        frame_time: float | None = 0.0,
        width_px: int | None = None,
        height_px: int | None = None,
        quality: int | None = None,
    ) -> dict:
        return {
            "success": False,
            "error": f"{self.__class__.__name__} does not support JPEG; use the Skia converter.",
        }

    def svg_html(self, svg_content):
        """
        Wrap SVG in HTML with optimized text rendering.
        """
        return f"""
        <!DOCTYPE html>
        <html>
        <head>
            <style>
                * {{ 
                    margin: 0; 
                    padding: 0; 
                    box-sizing: border-box;
                    -webkit-font-smoothing: antialiased;
                    -moz-osx-font-smoothing: grayscale;
                }}
                html, body {{ 
                    width: 100%; 
                    height: 100%; 
                    overflow: hidden;
                }}
                body {{ 
                    margin: 0; 
                    padding: 0; 
                    background: white; 
                }}
                svg {{ 
                    display: block;
                    width: 100%;
                    height: 100%;
                    shape-rendering: crispEdges;
                    text-rendering: geometricPrecision;
                }}
            </style>
        </head>
        <body>
            {svg_content}
        </body>
        </html>
        """

    @staticmethod
    def _round_to_even(value: int | float) -> int:
        """Round a value to the nearest even integer.

        Video codecs like h264 require even dimensions.
        """
        rounded = int(round(value))
        if rounded % 2 != 0:
            rounded += 1
        return rounded

    def _infer_dimensions(self, scene, width, height):
        """
        Infer missing width or height based on aspect ratio.
        Returns integer pixel dimensions, rounded to even for video codec compatibility.
        """
        if width is None and height is None:
            return self._round_to_even(scene.width), self._round_to_even(scene.height)
        elif width is not None and height is None:
            height = self._round_to_even(width * (scene.height / scene.width))
        elif height is not None and width is None:
            width = self._round_to_even(height * (scene.width / scene.height))
        return self._round_to_even(width), self._round_to_even(height)

    def render_svg_to_png(
        self,
        svg_content: str,
        output_path: str,
        width: int,
        height: int,
    ) -> bool:
        """Render SVG content directly to PNG file.

        Used for parallel rendering where SVG content is pre-generated.

        Args:
            svg_content: SVG string to render.
            output_path: Output PNG file path.
            width: Output width in pixels.
            height: Output height in pixels.
        """
        # Default implementation - subclasses should override for efficiency
        raise NotImplementedError(
            f"{self.__class__.__name__} does not support direct SVG rendering"
        )

    def _get_write_scaled_svg_content(
        self,
        scene: BaseVScene,
        frame_time: float,
        width: int,
        height: int,
        filename: str | None = None,
        log: bool = True,
    ):
        """Generate scaled SVG content fitting within the target dimensions (aspect-ratio preserved)."""
        # Use MIN to fit content within bounds (not MAX which causes overflow)
        scale = min(
            width / scene.width,
            height / scene.height,
        )

        return scene.to_svg(
            render_scale=scale,
            frame_time=frame_time,
            width=width,
            height=height,
            filename=filename,
            log=log,
            session=self._session,
        )
