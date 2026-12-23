"""Unified exporter for VScene - handles static and animated exports"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import time
import uuid
from collections.abc import Callable, Generator
from dataclasses import dataclass
from datetime import datetime
from importlib import import_module
from pathlib import Path

from svan2d.converter.converter_type import ConverterType
from svan2d.core.logger import get_logger
from svan2d.core.mutable_point2d import reset_point_pool
from svan2d.vscene.base_vscene import BaseVScene
from svan2d.vscene.render_session import RenderSession

logger = get_logger()


@dataclass
class ExportResult:
    """Result of an export operation"""

    success: bool
    files: dict[str, str]  # format -> file path
    error: str | None = None


class VSceneExporter:
    """Unified exporter for VScene supporting static and animated exports.

    Handles:
    - Static exports: SVG, PNG, PDF at specific time points
    - Animation exports: Frame sequences and video files
    """

    # Constants
    DEFAULT_FRAME_PATTERN = "frame_{:04d}"
    DEFAULT_FRAMERATE = 30
    DEFAULT_CODEC = "libx264"
    SUPPORTED_FORMATS = {"svg", "png", "pdf", "png_thumb", "webp", "jpg"}
    SUPPORTED_FRAME_FORMATS = {"svg", "png", "pdf"}
    SUPPORTED_VIDEO_CODECS = {"libx264", "libx265", "vp9"}

    @staticmethod
    def _round_to_even(value: int | float) -> int:
        """Round a value to the nearest even integer.

        Video codecs like h264 require even dimensions.
        """
        rounded = int(round(value))
        if rounded % 2 != 0:
            rounded += 1
        return rounded

    def __init__(
        self,
        scene: BaseVScene,
        output_dir: str | None = ".",
        converter: ConverterType = ConverterType.PLAYWRIGHT_HTTP,
        timestamp_files: bool = False,
    ) -> None:
        """Initialize exporter

        Args:
            scene: The VScene, VSceneComposite or VSceneSequence to export.
            output_dir: Directory to save exported files.
            converter: ConverterType enum for PNG/PDF conversion.
            timestamp_files: Whether to prefix filenames with timestamps.
        """
        self.scene = scene
        if output_dir is None:
            output_dir = "."
        self.output_dir = (
            Path(output_dir) if not isinstance(output_dir, Path) else output_dir
        )
        self.timestamp_files = timestamp_files
        self.converter = self._init_converter(converter)

    # ========================================================================
    # INITIALIZATION & VALIDATION
    # ========================================================================

    # Where each converter lives, so only the chosen one is ever imported: they
    # each pull in their own optional dependency, and a missing cairosvg must
    # not stop a render that asked for playwright.
    CONVERTER_MODULES = {
        ConverterType.CAIROSVG: ("cairo_svg_converter", "CairoSvgConverter"),
        ConverterType.INKSCAPE: ("inkscape_svg_converter", "InkscapeSvgConverter"),
        ConverterType.IMAGEMAGICK: (
            "imagemagick_svg_converter",
            "ImageMagickSvgConverter",
        ),
        ConverterType.PLAYWRIGHT: ("playwright_svg_converter", "PlaywrightSvgConverter"),
        ConverterType.PLAYWRIGHT_HTTP: (
            "playwright_http_svg_converter",
            "PlaywrightHttpSvgConverter",
        ),
        ConverterType.RESVG: ("resvg_svg_converter", "ResvgSvgConverter"),
        ConverterType.RESVG_HTTP: ("resvg_http_svg_converter", "ResvgHttpSvgConverter"),
        ConverterType.SKIA: ("skia_svg_converter", "SkiaSvgConverter"),
    }

    def _init_converter(self, converter: ConverterType):
        """Initialize converter instance based on type"""
        entry = self.CONVERTER_MODULES.get(converter)
        if entry is None:
            available = ", ".join(sorted(self.CONVERTER_MODULES))
            raise ValueError(
                f"Unknown converter '{converter}'. Available: {available}"
            )

        module_name, class_name = entry
        module = import_module(f"svan2d.converter.{module_name}")
        return getattr(module, class_name)()

    def _validate_formats(self, formats: list[str]) -> None:
        """Validate that requested formats are supported"""
        invalid = set(formats) - self.SUPPORTED_FORMATS
        if invalid:
            raise ValueError(
                f"Unsupported formats -> :  {invalid}. Supported: {self.SUPPORTED_FORMATS}"
            )

    def _validate_video_params(
        self, total_frames: int, framerate: int, num_thumbnails: int, codec: str
    ) -> None:
        """Validate video export parameters"""
        if total_frames < 1:
            raise ValueError(f"total_frames must be >= 1, got {total_frames}")
        if framerate < 1:
            raise ValueError(f"framerate must be >= 1, got {framerate}")
        if num_thumbnails < 0:
            raise ValueError(f"num_thumbnails must be >= 0, got {num_thumbnails}")
        if codec not in self.SUPPORTED_VIDEO_CODECS:
            logger.warning(
                f"Codec '{codec}' not in known codecs {self.SUPPORTED_VIDEO_CODECS}"
            )

    def _validate_dimensions(
        self,
        png_width_px: int | None,
        png_height_px: int | None,
        pdf_inch_width: float | None,
        pdf_inch_height: float | None,
    ) -> None:
        """Validate dimension parameters"""
        if png_width_px is not None and png_width_px < 1:
            raise ValueError(f"png_width_px must be >= 1, got {png_width_px}")
        if png_height_px is not None and png_height_px < 1:
            raise ValueError(f"png_height_px must be >= 1, got {png_height_px}")
        if pdf_inch_width is not None and pdf_inch_width <= 0:
            raise ValueError(f"pdf_inch_width must be > 0, got {pdf_inch_width}")
        if pdf_inch_height is not None and pdf_inch_height <= 0:
            raise ValueError(f"pdf_inch_height must be > 0, got {pdf_inch_height}")

    # ========================================================================
    # HELPER METHODS
    # ========================================================================

    def _generate_output_path(
        self, filename: str, extension: str | None = None
    ) -> Path:
        """Generate output path with optional timestamp

        Args:
            filename: Base filename (can include extension)
            extension: Override extension (e.g., ".mp4")

        Returns:
            Full output path
        """
        path = Path(filename)

        if self.timestamp_files:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            suffix = uuid.uuid4().hex[:8]
            stem = f"{path.stem}_{timestamp}_{suffix}"
        else:
            stem = path.stem

        # Use provided extension or original
        ext = extension if extension else path.suffix
        if not ext.startswith(".") and len(ext) > 0:
            ext = f".{ext}"

        output_path = self.output_dir / f"{stem}{ext}"
        output_path.parent.mkdir(parents=True, exist_ok=True)

        return output_path

    def _needs_converter(self, formats: list[str]) -> list[str]:
        """Get formats that require converter (non-SVG)"""
        return [fmt for fmt in formats if fmt != "svg"]

    def _calculate_frame_time(
        self,
        frame_num: int,
        total_frames: int,
    ) -> float:
        """Calculate normalized time for a frame number

        Args:
            frame_num: Current frame number (0-indexed)
            total_frames: Total number of frames

        Returns:
            Time value between 0.0 and 1.0
        """
        return frame_num / (total_frames - 1) if total_frames > 1 else 0.0

    def _frames_in_range(
        self, total_frames: int, time_range: tuple[float, float]
    ) -> list[int]:
        """Which of a film's frames fall inside a slice of its timeline.

        The frames keep the times they have in the whole film, so a slice
        shows exactly what the finished film shows there and plays at the same
        speed. Rendering a slice is a way of seeing part of a film sooner, not
        a way of making a different one.
        """
        start, end = time_range
        return [
            frame_num
            for frame_num in range(total_frames)
            if start <= self._calculate_frame_time(frame_num, total_frames) <= end
        ]

    @staticmethod
    def _validate_time_range(time_range: tuple[float, float]) -> None:
        """Check a requested slice of the timeline is one the scene has"""
        start, end = time_range
        if not 0.0 <= start <= end <= 1.0:
            raise ValueError(
                f"time_range must be a rising pair inside 0..1, got {time_range}"
            )

    def _infer_formats_from_extension(self, extension: str) -> list[str]:
        """Infer export formats from file extension"""
        ext = extension.lower().lstrip(".")

        if ext == "svg":
            return ["svg"]
        elif ext == "png":
            return ["png"]
        elif ext == "pdf":
            return ["pdf"]
        elif ext == "webp":
            return ["webp"]
        elif ext in ("jpg", "jpeg"):
            return ["jpg"]
        else:
            raise ValueError(
                f"Unsupported file extension '.{ext}'. "
                f"Use one of: {', '.join(f'.{fmt}' for fmt in self.SUPPORTED_FORMATS)}"
            )

    def _log_progress(self, frame_num: int, total_frames: int, step: int = 10) -> None:
        """Log frame generation progress"""
        if frame_num % max(1, total_frames // step) == 0:
            progress = (frame_num / total_frames) * 100
            logger.info(
                f"Frame generation progress: {progress:.0f}% ({frame_num}/{total_frames})"
            )

    def _setup_frame_dir(
        self,
        base_name: str,
        use_temp: bool,
        prefix: str = "svan2d_frames_",
    ) -> tuple[Path, tempfile.TemporaryDirectory | None]:
        """Set up a frame output directory, optionally temporary.

        Returns:
            (frames_dir, temp_context) — temp_context is None if not temporary.
            Caller must call temp_context.cleanup() when done.
        """
        if use_temp:
            temp_context = tempfile.TemporaryDirectory(prefix=prefix)
            return Path(temp_context.name), temp_context
        frames_dir = self.output_dir / f"{base_name}_frames"
        frames_dir.mkdir(parents=True, exist_ok=True)
        return frames_dir, None

    def _converter_supports_parallel(self) -> bool:
        """Check if the converter supports parallel rendering via render_svg_to_png."""
        from svan2d.converter.svg_converter import SVGConverter

        method = getattr(type(self.converter), "render_svg_to_png", None)
        base_method = getattr(SVGConverter, "render_svg_to_png", None)
        return method is not None and method is not base_method

    def _step_frames(
        self,
        total_frames: int,
        progress_callback: Callable[[int, int], None] | None,
        time_range: tuple[float, float],
    ) -> Generator[tuple[int, float], None, None]:
        """Step through the frames of a slice of the timeline.

        Handles pool reset, time calculation, and progress tracking.

        Yields:
            (frame_num, frame_time) for each frame.
        """
        frames = self._frames_in_range(total_frames, time_range)
        for output_num, frame_num in enumerate(frames):
            reset_point_pool()
            if progress_callback:
                progress_callback(output_num, len(frames))
            else:
                self._log_progress(output_num, len(frames))
            yield output_num, self._calculate_frame_time(frame_num, total_frames)

    def _generate_svg_frames(
        self,
        total_frames: int,
        progress_callback: Callable[[int, int], None] | None,
        *,
        time_range: tuple[float, float] = (0.0, 1.0),
        render_scale: float | None = None,
        width: float | None = None,
        height: float | None = None,
    ) -> Generator[tuple[int, float, str], None, None]:
        """Generate SVG content for each frame.

        Yields:
            (frame_num, frame_time, svg_content) for each frame.
        """
        session = RenderSession()
        for output_num, t in self._step_frames(
            total_frames, progress_callback, time_range
        ):
            kwargs: dict = {"frame_time": t, "log": False, "session": session}
            if render_scale is not None:
                kwargs["render_scale"] = render_scale
            if width is not None:
                kwargs["width"] = width
            if height is not None:
                kwargs["height"] = height

            svg_content = self.scene.to_svg(**kwargs)
            yield output_num, t, svg_content

    def _convert_frame(
        self, frame_num: int, t: float, output_file: Path, format: str, **size: int | None
    ) -> None:
        """Convert one frame of a sequence, or stop: a missing frame would
        leave a gap in the sequence, or end the video there."""
        result = self.converter.convert(
            self.scene, str(output_file), frame_time=t, formats=[format], **size
        )
        if not result.get("success", True):
            raise RuntimeError(
                f"Frame {frame_num} (t={t:.4f}) could not be converted: "
                f"{result.get('error') or 'conversion failed'}"
            )

    # ========================================================================
    # STATIC EXPORTS
    # ========================================================================

    def export(
        self,
        filename: str,
        frame_time: float = 0.0,
        formats: list[str] | None = None,
        png_width_px: int | None = None,
        png_height_px: int | None = None,
        png_thumbnail_width_px: int | None = None,
        png_thumbnail_height_px: int | None = None,
        pdf_inch_width: float | None = None,
        pdf_inch_height: float | None = None,
        webp_quality: int | None = None,
        jpg_quality: int | None = None,
    ) -> ExportResult:
        """Export scene at specific time point to various formats.

        Args:
            filename: Output filename (extension determines default format)
            frame_time: Time point to render (0.0 to 1.0)
            formats: List of formats to export (e.g. ["png", "pdf", "svg"])
            png_width_px: Width in pixels for PNG export
            png_height_px: Height in pixels for PNG export
            png_thumbnail_width_px: Width for PNG thumbnail
            png_thumbnail_height_px: Height for PNG thumbnail
            pdf_inch_width: Width in inches for PDF export
            pdf_inch_height: Height in inches for PDF export
            webp_quality: WebP quality 0-100 (None = lossless). WebP is only
                supported by the Skia converter.
            jpg_quality: JPEG quality 0-100, required for "jpg". JPEG is only
                supported by the Skia converter.

        Returns:
            ExportResult with paths to exported files
        """

        # Validate frame_time
        if not 0.0 <= frame_time <= 1.0:
            raise ValueError(
                f"frame_time must be between 0.0 and 1.0, got {frame_time}"
            )

        # Infer formats from extension if not specified
        path = Path(filename)
        if formats is None:
            try:
                formats = self._infer_formats_from_extension(path.suffix)
            except ValueError as e:
                return ExportResult(success=False, files={}, error=str(e))

        # Validate formats and dimensions
        try:
            self._validate_formats(formats)
            self._validate_dimensions(
                png_width_px, png_height_px, pdf_inch_width, pdf_inch_height
            )
        except ValueError as e:
            return ExportResult(success=False, files={}, error=str(e))

        files = {}

        # Handle SVG export (native)
        if "svg" in formats:
            svg_path = self._generate_output_path(filename, ".svg")
            self.scene.to_svg(filename=str(svg_path), frame_time=frame_time)
            files["svg"] = str(svg_path)

        # Handle PNG/PDF exports (via converter)
        converter_formats = self._needs_converter(formats)
        if converter_formats:
            output_path = self._generate_output_path(filename)

            conv_results = self.converter.convert(
                self.scene,
                str(output_path),
                frame_time=frame_time,
                formats=converter_formats,
                png_width_px=png_width_px,
                png_height_px=png_height_px,
                png_thumb_width_px=png_thumbnail_width_px,
                png_thumb_height_px=png_thumbnail_height_px,
                pdf_inch_width=pdf_inch_width,
                pdf_inch_height=pdf_inch_height,
                webp_quality=webp_quality,
                jpg_quality=jpg_quality,
            )

            if conv_results:
                # The converter reports its own outcome in the same dictionary
                # it returns the files in. A failure there is a failure here:
                # passing it off as success leaves the caller to discover the
                # missing files on its own.
                if not conv_results.get("success", True):
                    return ExportResult(
                        success=False,
                        files={},
                        error=conv_results.get("error") or "conversion failed",
                    )

                files.update(conv_results)
                for fmt, path in conv_results.items():
                    if fmt.upper() != "SUCCESS" and path:
                        logger.info(f'{fmt.upper()} exported to "{path}"')

        return ExportResult(success=True, files=files)

    def to_png(
        self,
        filename: str,
        frame_time: float = 0.0,
        png_width_px: int | None = None,
        png_height_px: int | None = None,
    ) -> str:
        """Export scene to PNG at specific time point.

        Convenience method for PNG-only export.

        Args:
            filename: Output filename
            frame_time: Time point to render (0.0 to 1.0)
            png_width_px: Width in pixels
            png_height_px: Height in pixels

        Returns:
            Path to exported PNG file
        """
        result = self.export(
            filename,
            frame_time=frame_time,
            formats=["png"],
            png_width_px=png_width_px,
            png_height_px=png_height_px,
        )

        if not result.success:
            raise RuntimeError(f"PNG export failed: {result.error}")

        png_path = result.files.get("png")
        assert png_path is not None
        return png_path

    def to_pdf(
        self,
        filename: str,
        frame_time: float = 0.0,
        pdf_inch_width: float | None = None,
        pdf_inch_height: float | None = None,
    ) -> str:
        """Export scene to PDF at specific time point.

        Convenience method for PDF-only export.

        Args:
            filename: Output filename
            frame_time: Time point to render (0.0 to 1.0)
            pdf_inch_width: Width in inches
            pdf_inch_height: Height in inches

        Returns:
            Path to exported PDF file
        """
        result = self.export(
            filename,
            frame_time=frame_time,
            formats=["pdf"],
            pdf_inch_width=pdf_inch_width,
            pdf_inch_height=pdf_inch_height,
        )

        if not result.success:
            raise RuntimeError(f"PDF export failed: {result.error}")

        pdf_path = result.files.get("pdf")
        assert pdf_path is not None
        return pdf_path

    def to_webp(
        self,
        filename: str,
        frame_time: float = 0.0,
        png_width_px: int | None = None,
        png_height_px: int | None = None,
        webp_quality: int | None = None,
    ) -> str:
        """Export scene to WebP at specific time point.

        Convenience method for WebP-only export. Only the Skia converter
        supports WebP.

        Args:
            filename: Output filename
            frame_time: Time point to render (0.0 to 1.0)
            png_width_px: Width in pixels
            png_height_px: Height in pixels
            webp_quality: WebP quality 0-100 (None = lossless)

        Returns:
            Path to exported WebP file
        """
        result = self.export(
            filename,
            frame_time=frame_time,
            formats=["webp"],
            png_width_px=png_width_px,
            png_height_px=png_height_px,
            webp_quality=webp_quality,
        )

        if not result.success:
            raise RuntimeError(f"WebP export failed: {result.error}")

        webp_path = result.files.get("webp")
        assert webp_path is not None
        return webp_path

    # ========================================================================
    # ANIMATION EXPORTS
    # ========================================================================

    def to_gif(
        self,
        filename: str,
        total_frames: int = 60,
        framerate: int = DEFAULT_FRAMERATE,
        png_width_px: int | None = None,
        png_height_px: int | None = None,
        loop: int = 0,
        optimize: bool = True,
        cleanup_intermediate_files: bool = True,
        progress_callback: Callable[[int, int], None] | None = None,
        time_range: tuple[float, float] = (0.0, 1.0),
    ) -> str:
        """Export scene as animated GIF file.

        Args:
            filename: Output GIF filename (without extension)
            total_frames: Number of frames to generate
            framerate: Animation framerate (fps)
            png_width_px: Width for frames
            png_height_px: Height for frames
            loop: Number of loops (0 = infinite)
            optimize: Optimize GIF file size
            cleanup_intermediate_files: Whether to delete frame images after encoding
            progress_callback: Optional callback(frame_num, total_frames) for progress tracking
            time_range: Slice of the 0..1 timeline to render. Only the frames
                falling inside it are made, at the times they have in the
                whole film, so the result is that stretch of the film

        Returns:
            Path to the exported GIF file
        """
        try:
            from PIL import Image
        except ImportError:
            raise RuntimeError(
                "Pillow (PIL) is required for GIF export. Install with: pip install Pillow"
            )

        # Validation
        if total_frames < 1:
            raise ValueError(f"total_frames must be >= 1, got {total_frames}")
        if framerate < 1:
            raise ValueError(f"framerate must be >= 1, got {framerate}")

        # Setup output path
        output_path = self._generate_output_path(filename, ".gif")
        base_name = output_path.stem

        # Setup frame directory
        frames_dir, temp_context = self._setup_frame_dir(
            base_name, cleanup_intermediate_files, prefix="svan2d_gif_frames_"
        )

        try:
            # Generate PNG frames
            logger.info(f"Generating {total_frames} frames for GIF...")

            for frame_num, t in self.to_frames(
                output_dir=str(frames_dir),
                filename_pattern=self.DEFAULT_FRAME_PATTERN,
                total_frames=total_frames,
                format="png",
                png_width_px=png_width_px,
                png_height_px=png_height_px,
                progress_callback=progress_callback,
                time_range=time_range,
            ):
                pass

            # Load all frames
            logger.info("Creating GIF from frames...")
            frames = []
            for i in range(total_frames):
                frame_path = frames_dir / f"frame_{i:04d}.png"
                if frame_path.exists():
                    frames.append(Image.open(frame_path))
                else:
                    logger.warning(f"Frame {frame_path} not found")

            if not frames:
                raise RuntimeError("No frames were generated")

            # Calculate duration per frame in milliseconds
            duration_ms = int(1000 / framerate)

            # Save as GIF
            frames[0].save(
                output_path,
                save_all=True,
                append_images=frames[1:],
                duration=duration_ms,
                loop=loop,
                optimize=optimize,
            )

            # Close all image handles
            for frame in frames:
                frame.close()

        finally:
            # Cleanup temporary directory if it exists
            if temp_context:
                temp_context.cleanup()

        logger.info(f'GIF exported to "{output_path}"')
        return str(output_path)

    def to_html(
        self,
        filename: str,
        total_frames: int = 60,
        framerate: int = DEFAULT_FRAMERATE,
        interactive: bool = True,
        embeddable: bool = False,
        time_range: tuple[float, float] = (0.0, 1.0),
    ) -> str:
        """Export scene as self-contained HTML file.

        Creates a single HTML file with embedded SVG frames and JavaScript.
        Perfect for embedding animations in websites - no external dependencies.

        Args:
            filename: Output HTML filename (without extension)
            total_frames: Number of frames to generate
            framerate: Playback framerate (fps)
            interactive: If True, includes controls (play/pause, slider).
                        If False, creates auto-playing looping animation.
            embeddable: If True, exports only the content (no <html>, <head>, <body> tags)
                       for direct embedding into existing webpages. If False, exports
                       a complete standalone HTML document.
            time_range: Slice of the 0..1 timeline to render. Only the frames
                falling inside it are made, at the times they have in the
                whole film, so the result is that stretch of the film

        Returns:
            Path to the exported HTML file
        """
        from svan2d.vscene.preview import PreviewRenderer

        # Validation
        self._validate_time_range(time_range)
        if total_frames < 2:
            raise ValueError(f"total_frames must be >= 2, got {total_frames}")
        if framerate < 1:
            raise ValueError(f"framerate must be >= 1, got {framerate}")

        # Setup output path
        output_path = self._generate_output_path(filename, ".html")

        # Generate times for frames
        times = [
            self._calculate_frame_time(i, total_frames)
            for i in self._frames_in_range(total_frames, time_range)
        ]

        # Calculate play interval from framerate
        play_interval_ms = int(1000 / framerate)

        # Generate HTML based on mode
        if interactive:
            logger.info(f"Generating interactive HTML with {total_frames} frames...")
            preview_renderer = PreviewRenderer(self.scene)
            html_obj = preview_renderer._render_navigator(
                times=times, play_interval_ms=play_interval_ms
            )
            html_content = html_obj.data
        else:
            logger.info(f"Generating animation-only HTML with {total_frames} frames...")
            html_content = self._generate_animation_html(times, play_interval_ms)

        # Clean html_content of any html/body/head wrapper tags if present
        # (in case IPython.display.HTML or other sources added document wrappers)
        # Only clean if we detect wrapper tags to avoid unnecessary modifications
        import re

        assert html_content is not None

        if any(
            tag in html_content.lower()
            for tag in ["<!doctype", "<html", "<body", "<head"]
        ):
            html_content = re.sub(
                r"<!DOCTYPE[^>]*>", "", html_content, flags=re.IGNORECASE
            )
            html_content = re.sub(
                r"</?html[^>]*>", "", html_content, flags=re.IGNORECASE
            )
            html_content = re.sub(
                r"<head>.*?</head>", "", html_content, flags=re.IGNORECASE | re.DOTALL
            )
            html_content = re.sub(
                r"</?body[^>]*>", "", html_content, flags=re.IGNORECASE
            )
            html_content = html_content.strip()
            logger.debug("Cleaned HTML wrapper tags from content before embedding")

        # Choose output format based on embeddable flag
        if embeddable:
            # Export only the content for embedding into existing pages
            final_html = html_content
            logger.info(f"Exporting embeddable HTML fragment (no document wrapper)")
        else:
            # Wrap in complete HTML document for standalone use
            final_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Svan2D Animation</title>
    <style>
        body {{
            margin: 0;
            padding: 20px;
            display: flex;
            justify-content: center;
            align-items: center;
            min-height: 100vh;
            background: #f5f5f5;
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
        }}
    </style>
</head>
<body>
    {html_content}
</body>
</html>
"""
        assert final_html is not None

        # Write to file
        output_path.write_text(final_html, encoding="utf-8")
        logger.info(f'HTML exported to "{output_path}"')
        return str(output_path)

    def _generate_animation_html(
        self, times: list[float], play_interval_ms: int
    ) -> str:
        """Generate simple auto-playing animation HTML without controls.

        Args:
            times: List of time points to render
            play_interval_ms: Milliseconds between frames

        Returns:
            HTML string with embedded SVG frames and auto-play script
        """
        import uuid

        preview_id = str(uuid.uuid4())[:8]
        num_frames = len(times)

        # Generate all SVG frames
        frames_html = []
        session = RenderSession()
        for i, t in enumerate(times):
            svg = self.scene.to_svg(frame_time=t, log=False, session=session)
            active = "active" if i == 0 else ""
            frames_html.append(
                f"""
                <div class="frame-{preview_id} {active}" id="frame-{preview_id}-{i}">
                    {svg}
                </div>
            """
            )

        # Build complete HTML with minimal styling and auto-play
        html = f"""
            <style>
                .animation-container-{preview_id} {{
                    display: inline-block;
                }}
                .frame-{preview_id} {{
                    display: none;
                }}
                .frame-{preview_id}.active {{
                    display: block;
                }}
            </style>
            <div class="animation-container-{preview_id}">
                {''.join(frames_html)}
            </div>
            <script>
                (function() {{
                    let currentFrame = 0;
                    const totalFrames = {num_frames};
                    const interval = {play_interval_ms};

                    function showFrame(index) {{
                        const frames = document.querySelectorAll('.frame-{preview_id}');
                        frames.forEach(f => f.classList.remove('active'));
                        if (frames[index]) {{
                            frames[index].classList.add('active');
                        }}
                    }}

                    function nextFrame() {{
                        currentFrame = (currentFrame + 1) % totalFrames;
                        showFrame(currentFrame);
                    }}

                    // Auto-start animation
                    setInterval(nextFrame, interval);
                }})();
            </script>
        """

        return html

    def to_frames(
        self,
        output_dir: str,
        filename_pattern: str = DEFAULT_FRAME_PATTERN,
        total_frames: int = 60,
        format: str = "svg",
        png_width_px: int | None = None,
        png_height_px: int | None = None,
        cleanup_svg_after_png_conversion: bool = True,
        progress_callback: Callable[[int, int], None] | None = None,
        parallel_workers: int = 0,
        time_range: tuple[float, float] = (0.0, 1.0),
    ):
        """Export animation as frame sequence.

        Args:
            output_dir: Directory to save frames
            filename_pattern: Pattern for frame filenames (must include format placeholder like {:04d})
            total_frames: Number of frames to generate
            format: Format for frames ("svg", "png", or "pdf")
            png_width_px: Width for PNG frames
            png_height_px: Height for PNG frames
            cleanup_svg_after_png_conversion: If format is PNG, False writes each frame's SVG beside it
                (not with parallel workers)
            progress_callback: Optional callback(frame_num, total_frames) for progress tracking
            parallel_workers: Number of parallel workers for PNG conversion (0=sequential, requires render_svg_to_png support)
            time_range: Slice of the 0..1 timeline to render. Only the frames
                falling inside it are made, at the times they have in the
                whole film, so the result is that stretch of the film.

        Yields:
            Tuple of (frame_num, frame_time) for progress tracking
        """
        # Validation
        self._validate_time_range(time_range)
        if total_frames < 1:
            raise ValueError(f"total_frames must be >= 1, got {total_frames}")
        if format not in self.SUPPORTED_FRAME_FORMATS:
            raise ValueError(
                f"format must be one of {self.SUPPORTED_FRAME_FORMATS}, got '{format}'"
            )
        if "{" not in filename_pattern:
            raise ValueError(
                f"filename_pattern must include format placeholder like {{:04d}}"
            )

        frames_dir = Path(output_dir)
        frames_dir.mkdir(parents=True, exist_ok=True)
        started = time.time()

        # Use parallel rendering for PNG if requested and converter supports it
        # Minimum 2 workers needed for parallelism benefit
        if format == "png" and parallel_workers >= 2:
            if self._converter_supports_parallel():
                yield from self._to_frames_parallel(
                    frames_dir,
                    filename_pattern,
                    total_frames,
                    png_width_px,
                    png_height_px,
                    parallel_workers,
                    progress_callback,
                    time_range,
                )
                return
            else:
                logger.warning(
                    f"Parallel rendering not supported for {type(self.converter).__name__}, "
                    "using sequential. Converter must implement render_svg_to_png."
                )

        logger.info(f"Generating {total_frames} frames in {format} format...")

        write_svg = format == "svg" or (
            format == "png" and not cleanup_svg_after_png_conversion
        )

        session = RenderSession()
        for frame_num, t in self._step_frames(
            total_frames, progress_callback, time_range
        ):
            filename = filename_pattern.format(frame_num)

            if write_svg:
                (frames_dir / f"{filename}.svg").write_text(
                    self.scene.to_svg(frame_time=t, log=False, session=session),
                    encoding="utf-8",
                )

            if format == "png":
                self._convert_frame(
                    frame_num,
                    t,
                    frames_dir / f"{filename}.png",
                    "png",
                    png_width_px=png_width_px,
                    png_height_px=png_height_px,
                )
            elif format == "pdf":
                self._convert_frame(frame_num, t, frames_dir / f"{filename}.pdf", "pdf")

            yield frame_num, t

        logger.info(
            f"Frame generation complete: {total_frames} frames in "
            f"{time.time() - started:.2f}s ({frames_dir})"
        )

    def _to_frames_parallel(
        self,
        frames_dir: Path,
        filename_pattern: str,
        total_frames: int,
        png_width_px: int | None,
        png_height_px: int | None,
        parallel_workers: int,
        progress_callback: Callable[[int, int], None] | None = None,
        time_range: tuple[float, float] = (0.0, 1.0),
    ):
        """Generate PNG frames with parallel conversion using temp files.

        Phase 1: Generate SVGs sequentially, write to temp files (minimal memory)
        Phase 2: Convert all SVGs to PNGs in parallel
        Phase 3: Clean up temp SVG files
        """
        from concurrent.futures import ThreadPoolExecutor, as_completed

        # Infer dimensions (ensure even for video codec compatibility)
        width = png_width_px or self.scene.width
        height = png_height_px
        if height is None:
            height = self._round_to_even(width * (self.scene.height / self.scene.width))

        # Calculate scale for SVG generation
        scale = min(width / self.scene.width, height / self.scene.height)

        total_start = time.time()

        # Create temp directory for SVG files
        svg_temp_dir = frames_dir / "_temp_svg"
        svg_temp_dir.mkdir(exist_ok=True)

        logger.debug(f"Writing svg to tmp dir: {svg_temp_dir}")

        # Phase 1: Generate SVGs and write to temp files immediately
        logger.info("Phase 1: Generating SVG files...")
        svg_start = time.time()
        frame_data: list[tuple[int, float, str, str]] = []

        for frame_num, t, svg_content in self._generate_svg_frames(
            total_frames,
            progress_callback,
            time_range=time_range,
            render_scale=scale,
            width=width,
            height=height,
        ):
            filename = filename_pattern.format(frame_num)
            svg_path = svg_temp_dir / f"{filename}.svg"
            png_path = frames_dir / f"{filename}.png"

            svg_path.write_text(svg_content, encoding="utf-8")
            frame_data.append((frame_num, t, str(svg_path), str(png_path)))

        svg_time = time.time() - svg_start
        logger.info(f"Phase 1 complete: {svg_time:.2f}s")

        # Phase 2: Convert all SVGs to PNGs in parallel
        workers_info = (
            f" with {parallel_workers} parallel workers" if parallel_workers > 1 else ""
        )
        logger.info(f"Phase 2: Converting {total_frames} SVGs to PNG{workers_info}...")
        png_start = time.time()

        def convert_frame(data):
            frame_num, t, svg_path, png_path = data
            # Read SVG from temp file
            with open(svg_path, "r", encoding="utf-8") as f:
                svg_content = f.read()
            success = self.converter.render_svg_to_png(
                svg_content, png_path, width, height
            )
            return frame_num, t, success

        completed = {}
        failed = []
        frames_done = 0

        with ThreadPoolExecutor(max_workers=parallel_workers) as executor:
            futures = {
                executor.submit(convert_frame, data): data[0] for data in frame_data
            }

            for future in as_completed(futures):
                frame_num, t, success = future.result()
                completed[frame_num] = (frame_num, t)

                if not success:
                    failed.append(frame_num)

                frames_done += 1
                if progress_callback:
                    progress_callback(frames_done, total_frames)
                else:
                    self._log_progress(frames_done, total_frames)

        png_time = time.time() - png_start
        logger.info(f"Phase 2 complete: {png_time:.2f}s")

        # Phase 3: Clean up temp SVG files
        logger.debug("Cleaning up temp SVG files...")
        for _, _, svg_path, _ in frame_data:
            try:
                Path(svg_path).unlink()
            except OSError:
                pass
        try:
            svg_temp_dir.rmdir()
        except OSError:
            pass

        if failed:
            raise RuntimeError(
                f"Frame {', '.join(map(str, sorted(failed)))} could not be converted"
            )

        # Yield results in frame order
        for frame_num in range(total_frames):
            if frame_num in completed:
                yield completed[frame_num]

        total_time = time.time() - total_start
        logger.info(
            f"Frame generation complete: {total_frames} frames in {total_time:.2f}s "
            f"(SVG: {svg_time:.2f}s, PNG: {png_time:.2f}s)"
        )

    def to_mp4(
        self,
        filename: str,
        total_frames: int = 60,
        framerate: int = DEFAULT_FRAMERATE,
        png_width_px: int | None = None,
        png_height_px: int | None = None,
        cleanup_intermediate_files: bool = True,
        codec: str = DEFAULT_CODEC,
        num_thumbnails: int = 0,
        progress_callback: Callable[[int, int], None] | None = None,
        parallel_workers: int = 0,
        time_range: tuple[float, float] = (0.0, 1.0),
    ) -> str:
        """Export scene as MP4 video file, with optional thumbnail generation.

        With the Skia converter the frames are streamed into ffmpeg rather than
        written as PNGs first (unless cleanup_intermediate_files is off, which
        asks for the frame files); parallel_workers then has nothing to do.

        Args:
            filename: Output video filename (without extension)
            total_frames: Number of frames to generate
            framerate: Video framerate (fps)
            png_width_px: Width for video frames
            png_height_px: Height for video frames
            cleanup_intermediate_files: Whether to delete frame images after encoding
            codec: Video codec (default: libx264 for MP4)
            num_thumbnails: Number of thumbnails to generate (0 = none, 1 = middle, 2 = start/end, etc.)
            progress_callback: Optional callback(frame_num, total_frames) for progress tracking
            parallel_workers: Number of parallel workers for PNG conversion (0=sequential, requires render_svg_to_png support)
            time_range: Slice of the 0..1 timeline to render. Only the frames
                falling inside it are made, at the times they have in the
                whole film, so the result is that stretch of the film

        Returns:
            Path to the exported video file
        """
        # Validation
        self._validate_video_params(total_frames, framerate, num_thumbnails, codec)

        if not self._check_ffmpeg_available():
            raise RuntimeError(
                "ffmpeg is required for video export but is not available"
            )

        # Setup output path
        output_path = self._generate_output_path(filename, ".mp4")
        base_name = output_path.stem

        # A converter that draws in memory streams its frames into ffmpeg,
        # unless the frame files themselves are wanted.
        if cleanup_intermediate_files and hasattr(self.converter, "frame_pixels"):
            return self._stream_mp4(
                output_path,
                base_name,
                total_frames,
                framerate,
                png_width_px,
                png_height_px,
                codec,
                num_thumbnails,
                progress_callback,
                time_range,
            )

        # Setup frame directory
        frames_dir, temp_context = self._setup_frame_dir(
            base_name, cleanup_intermediate_files
        )

        try:
            # Generate PNG frames
            logger.info(f"Generating {total_frames} frames for video...")

            frame_times = []  # Track for thumbnail generation
            for frame_num, t in self.to_frames(
                output_dir=str(frames_dir),
                filename_pattern=self.DEFAULT_FRAME_PATTERN,
                total_frames=total_frames,
                format="png",
                png_width_px=png_width_px,
                png_height_px=png_height_px,
                progress_callback=progress_callback,
                parallel_workers=parallel_workers,
                time_range=time_range,
            ):
                frame_times.append(t)

            # Create video with ffmpeg
            logger.info("Encoding video with ffmpeg...")
            encoding_started = time.time()
            self._create_video_from_pngs(frames_dir, output_path, framerate, codec)
            encoding_time = time.time() - encoding_started

            # Generate thumbnails if requested
            if num_thumbnails > 0:
                self._generate_thumbnails(
                    frames_dir, base_name, total_frames, num_thumbnails
                )

        finally:
            # Cleanup temporary directory if it exists
            if temp_context:
                temp_context.cleanup()

        logger.info(f'Video exported to "{output_path}" (encoding {encoding_time:.2f}s)')
        return str(output_path)

    def _stream_mp4(
        self,
        output_path: Path,
        base_name: str,
        total_frames: int,
        framerate: int,
        png_width_px: int | None,
        png_height_px: int | None,
        codec: str,
        num_thumbnails: int,
        progress_callback: Callable[[int, int], None] | None,
        time_range: tuple[float, float],
    ) -> str:
        """Draw each frame and hand its pixels straight to ffmpeg.

        For a converter that draws in memory (one with `frame_pixels`): no SVG
        is made and no PNG written, whose compression alone costs far more
        than drawing a frame. The video is the one the PNG route makes.
        Thumbnails are written as their frames come by.
        """
        width, height = self.converter._infer_dimensions(
            self.scene, png_width_px, png_height_px
        )
        frames = self._frames_in_range(total_frames, time_range)
        thumbnails = (
            set(self._thumbnail_indices(total_frames, num_thumbnails))
            if num_thumbnails > 0
            else set()
        )
        thumb_dir = self.output_dir / f"{base_name}_thumbnails"

        cmd = [
            "ffmpeg",
            "-y",  # Overwrite output file
            "-loglevel",
            "error",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgba",
            "-s",
            f"{width}x{height}",
            "-framerate",
            str(framerate),
            "-i",
            "-",
            *self._ffmpeg_output_args(codec, output_path),
        ]

        logger.info(f"Generating {len(frames)} frames for video, streamed into ffmpeg...")
        started = time.time()
        thumbnails_written = 0
        with tempfile.TemporaryFile() as stderr_file:
            ffmpeg = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=stderr_file)
            assert ffmpeg.stdin is not None
            try:
                for output_num, frame_num in enumerate(frames):
                    reset_point_pool()
                    t = self._calculate_frame_time(frame_num, total_frames)
                    if progress_callback:
                        progress_callback(output_num, len(frames))
                    else:
                        self._log_progress(output_num, len(frames))

                    ffmpeg.stdin.write(
                        self.converter.frame_pixels(self.scene, t, width, height)
                    )
                    if output_num in thumbnails:
                        thumb_dir.mkdir(parents=True, exist_ok=True)
                        self.converter.convert(
                            self.scene,
                            str(thumb_dir / f"thumbnail_{output_num:04d}.png"),
                            frame_time=t,
                            formats=["png"],
                            png_width_px=width,
                            png_height_px=height,
                        )
                        thumbnails_written += 1
                ffmpeg.stdin.close()
            except BrokenPipeError:
                pass  # ffmpeg stopped early; its exit code and stderr say why
            except BaseException:
                ffmpeg.kill()
                ffmpeg.wait()
                raise
            generation_time = time.time() - started
            logger.info(
                f"Frame generation complete: {len(frames)} frames in "
                f"{generation_time:.2f}s (streamed into ffmpeg)"
            )

            ffmpeg.wait()
            encoding_time = time.time() - started - generation_time
            if ffmpeg.returncode != 0:
                stderr_file.seek(0)
                stderr = stderr_file.read().decode(errors="replace")
                logger.error(f"ffmpeg failed with return code {ffmpeg.returncode}")
                logger.error(f"stderr: {stderr}")
                raise RuntimeError(f"Video encoding failed: {stderr}")

        if thumbnails_written:
            logger.info(f"{thumbnails_written} thumbnails saved to {thumb_dir}")
        logger.info(f'Video exported to "{output_path}" (encoding {encoding_time:.2f}s)')
        return str(output_path)

    @staticmethod
    def _thumbnail_indices(total_frames: int, num_thumbnails: int) -> list[int]:
        """Which frames become thumbnails: the middle one, or evenly spaced
        from start to end."""
        if num_thumbnails == 1:
            return [total_frames // 2]
        return [
            int(i * (total_frames - 1) / (num_thumbnails - 1))
            for i in range(num_thumbnails)
        ]

    def _generate_thumbnails(
        self,
        frames_dir: Path,
        base_name: str,
        total_frames: int,
        num_thumbnails: int,
    ) -> None:
        """Generate thumbnails from frame sequence

        Args:
            frames_dir: Directory containing frame PNG files
            base_name: Base name for thumbnail directory
            total_frames: Total number of frames
            num_thumbnails: Number of thumbnails to generate
        """
        thumbnail_indices = self._thumbnail_indices(total_frames, num_thumbnails)

        # Create thumbnail directory
        thumb_dir = self.output_dir / f"{base_name}_thumbnails"
        thumb_dir.mkdir(parents=True, exist_ok=True)

        # Copy thumbnail frames
        copied_count = 0
        for idx in thumbnail_indices:
            src = frames_dir / f"frame_{idx:04d}.png"
            dst = thumb_dir / f"thumbnail_{idx:04d}.png"

            if src.exists():
                try:
                    shutil.copy(src, dst)
                    copied_count += 1
                except OSError as e:
                    logger.warning(f"Failed to copy thumbnail {src}: {e}")
            else:
                logger.warning(f"Frame {src} not found for thumbnail")

        if copied_count > 0:
            logger.info(f"{copied_count} thumbnails saved to {thumb_dir}")
        else:
            logger.warning("No thumbnails were generated")

    @staticmethod
    def _ffmpeg_output_args(codec: str, output_path: Path) -> list[str]:
        """How ffmpeg encodes the video, whatever the frames come in as."""
        return [
            "-c:v",
            codec,
            "-vf",
            "scale=out_color_matrix=bt709:out_range=tv,"
            "setparams=range=tv:colorspace=bt709:color_trc=bt709:color_primaries=bt709",
            "-pix_fmt",
            "yuv420p",
            "-color_range",
            "tv",
            "-colorspace",
            "bt709",
            "-color_trc",
            "bt709",
            "-color_primaries",
            "bt709",
            str(output_path),
        ]

    def _create_video_from_pngs(
        self,
        png_dir: Path,
        output_path: Path,
        framerate: int,
        codec: str,
    ) -> None:
        """Create video from PNG frames using ffmpeg

        Args:
            png_dir: Directory containing PNG frames
            output_path: Output video file path
            framerate: Video framerate
            codec: Video codec to use
        """
        input_pattern = str(png_dir / "frame_%04d.png")

        cmd = [
            "ffmpeg",
            "-y",  # Overwrite output file
            "-framerate",
            str(framerate),
            "-i",
            input_pattern,
            *self._ffmpeg_output_args(codec, output_path),
        ]

        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                check=True,
                timeout=300,  # 5 minute timeout
            )
            logger.debug("Video encoding complete")

        except subprocess.CalledProcessError as e:
            logger.error(f"ffmpeg failed with return code {e.returncode}")
            logger.error(f"stderr: {e.stderr}")
            raise RuntimeError(f"Video encoding failed: {e.stderr}")

        except subprocess.TimeoutExpired:
            logger.error("ffmpeg timed out after 5 minutes")
            raise RuntimeError("Video encoding timed out")

        except Exception as e:
            logger.error(f"Unexpected error during video encoding: {e}")
            raise

    def _check_ffmpeg_available(self) -> bool:
        """Check if ffmpeg is available on the system

        Returns:
            True if ffmpeg is available
        """
        try:
            subprocess.run(
                ["ffmpeg", "-version"], capture_output=True, check=True, timeout=5
            )
            return True
        except (
            subprocess.CalledProcessError,
            FileNotFoundError,
            subprocess.TimeoutExpired,
        ):
            return False
