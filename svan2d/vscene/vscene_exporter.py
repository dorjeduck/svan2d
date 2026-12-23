"""Unified exporter for VScene - handles static and animated exports"""

from __future__ import annotations

import shutil
import tempfile
import time
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from importlib import import_module
from pathlib import Path

from svan2d.converter.converter import ConversionError, Converter, PixelConverter
from svan2d.converter.converter_type import ConverterType
from svan2d.converter.size import pixel_size
from svan2d.converter.svg_converter import SVGConverter
from svan2d.core.logger import get_logger
from svan2d.vscene.base_vscene import BaseVScene
from svan2d.vscene.export.frames import (
    FRAME_PATTERN,
    FrameRange,
    ProgressCallback,
    frame_files,
    write_frames,
    write_png_frames_in_parallel,
)
from svan2d.vscene.export.gif import encode_gif
from svan2d.vscene.export.html import html_page, playing_html, without_page
from svan2d.vscene.export.video import (
    H264,
    VideoStream,
    encode_video,
    ffmpeg_available,
)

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
    DEFAULT_FRAME_PATTERN = FRAME_PATTERN
    DEFAULT_FRAMERATE = 30
    DEFAULT_CODEC = H264
    SUPPORTED_FORMATS = {"svg", "png", "pdf", "png_thumb", "webp", "jpg"}
    SUPPORTED_FRAME_FORMATS = {"svg", "png", "pdf"}
    SUPPORTED_VIDEO_CODECS = {"libx264", "libx265", "vp9"}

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

    def _init_converter(self, converter: ConverterType) -> Converter:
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

    @staticmethod
    def _validate_framerate(framerate: int) -> None:
        if framerate < 1:
            raise ValueError(f"framerate must be >= 1, got {framerate}")

    def _validate_video_params(
        self, framerate: int, num_thumbnails: int, codec: str
    ) -> None:
        """Validate video export parameters"""
        self._validate_framerate(framerate)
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

            try:
                converted = self.converter.convert(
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
            except ConversionError as e:
                logger.error(f"Export failed: {e}")
                return ExportResult(success=False, files={}, error=str(e))

            files.update(converted)
            for fmt, path in converted.items():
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
        progress_callback: ProgressCallback | None = None,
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
        frames = FrameRange(total_frames, time_range)
        self._validate_framerate(framerate)

        # Setup output path
        output_path = self._generate_output_path(filename, ".gif")
        base_name = output_path.stem

        # Setup frame directory
        frames_dir, temp_context = self._setup_frame_dir(
            base_name, cleanup_intermediate_files, prefix="svan2d_gif_frames_"
        )

        try:
            # Generate PNG frames
            logger.info(f"Generating {len(frames)} frames for GIF...")
            for _ in self.to_frames(
                output_dir=str(frames_dir),
                total_frames=total_frames,
                format="png",
                png_width_px=png_width_px,
                png_height_px=png_height_px,
                progress_callback=progress_callback,
                time_range=time_range,
            ):
                pass

            logger.info("Creating GIF from frames...")
            encode_gif(
                frame_files(frames_dir, len(frames)),
                output_path,
                framerate,
                loop,
                optimize,
            )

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
        # Validation
        if total_frames < 2:
            raise ValueError(f"total_frames must be >= 2, got {total_frames}")
        frames = FrameRange(total_frames, time_range)
        self._validate_framerate(framerate)

        output_path = self._generate_output_path(filename, ".html")
        play_interval_ms = int(1000 / framerate)

        # Generate HTML based on mode
        if interactive:
            from svan2d.vscene.preview import PreviewRenderer

            logger.info(f"Generating interactive HTML with {len(frames)} frames...")
            content = (
                PreviewRenderer(self.scene)
                ._render_navigator(
                    times=frames.times, play_interval_ms=play_interval_ms
                )
                .data
            )
            assert content is not None
        else:
            logger.info(f"Generating animation-only HTML with {len(frames)} frames...")
            content = playing_html(self.scene, frames.times, play_interval_ms)

        # IPython.display.HTML or other sources may have added document wrappers
        content = without_page(content)

        output_path.write_text(
            content if embeddable else html_page(content), encoding="utf-8"
        )
        logger.info(f'HTML exported to "{output_path}"')
        return str(output_path)

    def to_frames(
        self,
        output_dir: str,
        filename_pattern: str = DEFAULT_FRAME_PATTERN,
        total_frames: int = 60,
        format: str = "svg",
        png_width_px: int | None = None,
        png_height_px: int | None = None,
        cleanup_svg_after_png_conversion: bool = True,
        progress_callback: ProgressCallback | None = None,
        parallel_workers: int = 0,
        time_range: tuple[float, float] = (0.0, 1.0),
    ) -> Iterator[tuple[int, float]]:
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
        frames = FrameRange(total_frames, time_range)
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

        logger.info(f"Generating {len(frames)} frames in {format} format...")

        # Use parallel rendering for PNG if requested and converter supports it
        # Minimum 2 workers needed for parallelism benefit
        parallel = format == "png" and parallel_workers >= 2
        if (
            parallel
            and isinstance(self.converter, SVGConverter)
            and self.converter.parallel
        ):
            yield from write_png_frames_in_parallel(
                self.scene,
                self.converter,
                frames,
                frames_dir,
                filename_pattern,
                png_width_px,
                png_height_px,
                parallel_workers,
                progress_callback,
            )
        else:
            if parallel:
                logger.warning(
                    "Parallel rendering not supported for "
                    f"{type(self.converter).__name__}, using sequential."
                )
            yield from write_frames(
                self.scene,
                self.converter,
                frames,
                frames_dir,
                filename_pattern,
                format,
                png_width_px,
                png_height_px,
                keep_svg=format == "png" and not cleanup_svg_after_png_conversion,
                progress=progress_callback,
            )

        logger.info(
            f"Frame generation complete: {len(frames)} frames in "
            f"{time.time() - started:.2f}s ({frames_dir})"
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
        progress_callback: ProgressCallback | None = None,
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
        frames = FrameRange(total_frames, time_range)
        self._validate_video_params(framerate, num_thumbnails, codec)

        if not ffmpeg_available():
            raise RuntimeError(
                "ffmpeg is required for video export but is not available"
            )

        # Setup output path
        output_path = self._generate_output_path(filename, ".mp4")
        thumbnails_dir = self.output_dir / f"{output_path.stem}_thumbnails"
        thumbnails = {
            i: thumbnails_dir / f"thumbnail_{i:04d}.png"
            for i in frames.spread(num_thumbnails)
        }

        # A converter that draws in memory streams its frames into ffmpeg,
        # unless the frame files themselves are wanted.
        if cleanup_intermediate_files and isinstance(self.converter, PixelConverter):
            size = pixel_size(self.scene, png_width_px, png_height_px)
            self._stream_mp4(
                self.converter,
                frames,
                VideoStream(output_path, *size, framerate, codec),
                size,
                thumbnails,
                progress_callback,
            )
        else:
            # Setup frame directory
            frames_dir, temp_context = self._setup_frame_dir(
                output_path.stem, cleanup_intermediate_files
            )
            try:
                logger.info(f"Generating {len(frames)} frames for video...")
                for _ in self.to_frames(
                    output_dir=str(frames_dir),
                    total_frames=total_frames,
                    format="png",
                    png_width_px=png_width_px,
                    png_height_px=png_height_px,
                    progress_callback=progress_callback,
                    parallel_workers=parallel_workers,
                    time_range=time_range,
                ):
                    pass

                logger.info("Encoding video with ffmpeg...")
                encode_video(frames_dir, output_path, framerate, codec)

                files = frame_files(frames_dir, len(frames))
                for i, thumbnail in thumbnails.items():
                    thumbnail.parent.mkdir(exist_ok=True)
                    shutil.copy(files[i], thumbnail)
            finally:
                # Cleanup temporary directory if it exists
                if temp_context:
                    temp_context.cleanup()

        if thumbnails:
            logger.info(f"{len(thumbnails)} thumbnails saved to {thumbnails_dir}")
        logger.info(f'Video exported to "{output_path}"')
        return str(output_path)

    def _stream_mp4(
        self,
        converter: PixelConverter,
        frames: FrameRange,
        video: VideoStream,
        size: tuple[int, int],
        thumbnails: dict[int, Path],
        progress_callback: ProgressCallback | None,
    ) -> None:
        """Draw each frame and hand its pixels straight to ffmpeg.

        For a converter that draws in memory: no SVG is made and no PNG
        written, whose compression alone costs far more than drawing a frame.
        The video is the one the PNG route makes. Thumbnails are written as
        their frames come by.
        """
        logger.info(f"Generating {len(frames)} frames for video, streamed into ffmpeg...")
        started = time.time()
        with video:
            for frame_num, t in frames.steps(progress_callback):
                video.write(converter.frame_pixels(self.scene, t, *size))
                if frame_num in thumbnails:
                    thumbnail = thumbnails[frame_num]
                    thumbnail.parent.mkdir(exist_ok=True)
                    converter.convert(
                        self.scene,
                        str(thumbnail),
                        frame_time=t,
                        formats=["png"],
                        png_width_px=size[0],
                        png_height_px=size[1],
                    )
        logger.info(
            f"Frame generation complete: {len(frames)} frames in "
            f"{time.time() - started:.2f}s (streamed into ffmpeg)"
        )
