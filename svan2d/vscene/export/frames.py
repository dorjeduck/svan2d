"""The frames of a film: which there are, at what times, and their files."""

from __future__ import annotations

import tempfile
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from svan2d.converter.converter import ConversionError, Converter
from svan2d.converter.size import pixel_size
from svan2d.converter.svg_converter import SVGConverter
from svan2d.core.logger import get_logger
from svan2d.core.mutable_point2d import reset_point_pool
from svan2d.vscene.base_vscene import BaseVScene
from svan2d.vscene.render_session import RenderSession

logger = get_logger()

# How the frame files of a film are called
FRAME_PATTERN = "frame_{:04d}"

# Called with how many frames are done, and of how many
ProgressCallback = Callable[[int, int], None]


@dataclass(frozen=True)
class FrameRange:
    """The frames of a film that fall inside a slice of its timeline.

    The frames keep the times they have in the whole film, so a slice shows
    exactly what the finished film shows there and plays at the same speed.
    Rendering a slice is a way of seeing part of a film sooner, not a way of
    making a different one. They are counted from the slice's start.
    """

    total_frames: int
    time_range: tuple[float, float] = (0.0, 1.0)

    def __post_init__(self) -> None:
        if self.total_frames < 1:
            raise ValueError(f"total_frames must be >= 1, got {self.total_frames}")
        start, end = self.time_range
        if not 0.0 <= start <= end <= 1.0:
            raise ValueError(
                f"time_range must be a rising pair inside 0..1, got {self.time_range}"
            )
        if not self.times:
            raise ValueError(
                f"time_range {self.time_range} holds none of the "
                f"{self.total_frames} frames"
            )

    @cached_property
    def times(self) -> list[float]:
        """The time of each frame, 0 to 1."""
        start, end = self.time_range
        last = self.total_frames - 1
        times = (i / last if last else 0.0 for i in range(self.total_frames))
        return [t for t in times if start <= t <= end]

    def __len__(self) -> int:
        return len(self.times)

    def steps(self, progress: ProgressCallback | None) -> Iterator[tuple[int, float]]:
        """Each frame's number and time, to make it now: reports the progress."""
        for frame_num, t in enumerate(self.times):
            reset_point_pool()
            report_progress(progress, frame_num, len(self))
            yield frame_num, t

    def spread(self, count: int) -> list[int]:
        """The numbers of some frames: the middle one, or evenly spaced from
        start to end."""
        if count == 1:
            return [len(self) // 2]
        last = len(self) - 1
        return sorted({int(i * last / (count - 1)) for i in range(count)})


def report_progress(progress: ProgressCallback | None, done: int, total: int) -> None:
    """Tell the callback, or without one log every tenth of the way."""
    if progress:
        progress(done, total)
    elif done % max(1, total // 10) == 0:
        logger.info(
            f"Frame generation progress: {done / total * 100:.0f}% ({done}/{total})"
        )


def frame_files(folder: Path, count: int) -> list[Path]:
    """The PNG files of a film's frames in a folder, in order."""
    return [folder / f"{FRAME_PATTERN.format(i)}.png" for i in range(count)]


def write_frames(
    scene: BaseVScene,
    converter: Converter,
    frames: FrameRange,
    folder: Path,
    pattern: str,
    format: str,
    width: int | None = None,
    height: int | None = None,
    keep_svg: bool = False,
    progress: ProgressCallback | None = None,
) -> Iterator[tuple[int, float]]:
    """Write each frame to its file, in a format "svg", "png" or "pdf".

    Args:
        width, height: Size of PNG frames in pixels.
        keep_svg: Write each frame's SVG beside its file.

    Yields:
        Each frame's number and time, once it is written.

    Raises:
        RuntimeError: At the first frame that can't be converted: a missing
            frame would leave a gap in the sequence, or end the video there.
    """
    size = {"png_width_px": width, "png_height_px": height} if format == "png" else {}
    session = RenderSession()
    for frame_num, t in frames.steps(progress):
        path = folder / pattern.format(frame_num)
        if format == "svg" or keep_svg:
            Path(f"{path}.svg").write_text(
                scene.to_svg(frame_time=t, log=False, session=session),
                encoding="utf-8",
            )
        if format != "svg":
            try:
                converter.convert(
                    scene, f"{path}.{format}", frame_time=t, formats=[format], **size
                )
            except ConversionError as e:
                raise RuntimeError(
                    f"Frame {frame_num} (t={t:.4f}) could not be converted: {e}"
                ) from e
        yield frame_num, t


def write_png_frames_in_parallel(
    scene: BaseVScene,
    converter: SVGConverter,
    frames: FrameRange,
    folder: Path,
    pattern: str,
    width: int | None,
    height: int | None,
    workers: int,
    progress: ProgressCallback | None = None,
) -> Iterator[tuple[int, float]]:
    """Like write_frames, with several PNGs rendered at once.

    First makes every frame's SVG, one after the other and in files, to need
    little memory, then renders them all. Reports the progress of both, and
    yields the frames when all are written.
    """
    size = pixel_size(scene, width, height)

    with tempfile.TemporaryDirectory(prefix="_svg_", dir=folder) as svg_folder:
        logger.info("Phase 1: Generating SVG files...")
        started = time.time()
        svg_files = []
        for frame_num, t in frames.steps(progress):
            svg_file = Path(svg_folder) / f"{frame_num}.svg"
            svg_file.write_text(
                converter.scaled_svg(scene, t, *size), encoding="utf-8"
            )
            svg_files.append(svg_file)
        svg_time = time.time() - started

        logger.info(
            f"Phase 2: Converting {len(frames)} SVGs to PNG with {workers} "
            "parallel workers..."
        )

        def render(frame_num: int) -> None:
            converter.render_svg_to_png(
                svg_files[frame_num].read_text(encoding="utf-8"),
                f"{folder / pattern.format(frame_num)}.png",
                *size,
            )

        failed: dict[int, ConversionError] = {}
        with ThreadPoolExecutor(max_workers=workers) as executor:
            futures = {executor.submit(render, i): i for i in range(len(frames))}
            for done, future in enumerate(as_completed(futures), start=1):
                try:
                    future.result()
                except ConversionError as e:
                    failed[futures[future]] = e
                report_progress(progress, done, len(frames))

    if failed:
        first = failed[min(failed)]
        raise RuntimeError(
            f"Frame {', '.join(map(str, sorted(failed)))} could not be converted: "
            f"{first}"
        ) from first

    logger.debug(
        f"SVG: {svg_time:.2f}s, PNG: {time.time() - started - svg_time:.2f}s"
    )
    yield from enumerate(frames.times)
