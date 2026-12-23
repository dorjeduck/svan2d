"""Encodes frames into a video with ffmpeg."""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path
from types import TracebackType
from typing import IO

from svan2d.core.logger import get_logger

logger = get_logger()

H264 = "libx264"


def ffmpeg_available() -> bool:
    """Check if ffmpeg is available on the system."""
    try:
        subprocess.run(
            ["ffmpeg", "-version"], capture_output=True, check=True, timeout=5
        )
        return True
    except (OSError, subprocess.SubprocessError):
        return False


def encode_video(
    folder: Path, output_path: Path, framerate: int, codec: str = H264
) -> None:
    """Make a video of the PNG files write_frames wrote to a folder."""
    try:
        subprocess.run(
            [
                "ffmpeg",
                "-y",  # Overwrite output file
                "-framerate",
                str(framerate),
                "-i",
                str(folder / "frame_%04d.png"),  # FRAME_PATTERN, as ffmpeg writes it
                *_output_args(codec, output_path),
            ],
            capture_output=True,
            text=True,
            check=True,
            timeout=300,  # 5 minute timeout
        )
    except subprocess.CalledProcessError as e:
        raise _encoding_error(e.returncode, e.stderr) from e
    except subprocess.TimeoutExpired as e:
        logger.error("ffmpeg timed out after 5 minutes")
        raise RuntimeError("Video encoding timed out") from e


class VideoStream:
    """Makes a video of frames handed over as pixels, without files.

    Used as a context manager: leaving it waits for the video to be finished,
    and raises a RuntimeError with what ffmpeg says if that went wrong.
    """

    def __init__(
        self,
        output_path: Path,
        width: int,
        height: int,
        framerate: int,
        codec: str = H264,
    ) -> None:
        self._command = [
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
            *_output_args(codec, output_path),
        ]

    def __enter__(self) -> VideoStream:
        self._stderr: IO[bytes] = tempfile.TemporaryFile()
        try:
            self._ffmpeg = subprocess.Popen(
                self._command, stdin=subprocess.PIPE, stderr=self._stderr
            )
        except BaseException:
            self._stderr.close()
            raise
        return self

    def write(self, pixels: bytes | bytearray) -> None:
        """Add one frame: RGBA, row by row, not premultiplied."""
        assert self._ffmpeg.stdin is not None
        self._ffmpeg.stdin.write(pixels)

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> bool:
        with self._stderr:
            # A broken pipe means ffmpeg stopped early; its exit code and
            # stderr say why
            stopped_early = isinstance(exc, BrokenPipeError)
            if exc is not None and not stopped_early:
                self._ffmpeg.kill()
                self._ffmpeg.wait()
                return False

            assert self._ffmpeg.stdin is not None
            try:
                self._ffmpeg.stdin.close()
            except BrokenPipeError:
                pass
            self._ffmpeg.wait()
            if self._ffmpeg.returncode != 0:
                self._stderr.seek(0)
                raise _encoding_error(
                    self._ffmpeg.returncode,
                    self._stderr.read().decode(errors="replace"),
                )
            return stopped_early


def _encoding_error(returncode: int, stderr: str) -> RuntimeError:
    logger.error(f"ffmpeg failed with return code {returncode}")
    logger.error(f"stderr: {stderr}")
    return RuntimeError(f"Video encoding failed: {stderr}")


def _output_args(codec: str, output_path: Path) -> list[str]:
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
