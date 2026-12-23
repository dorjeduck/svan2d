"""Encodes frames into an animated GIF."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from PIL.Image import Image as Picture


def encode_gif(
    files: Sequence[Path],
    output_path: Path,
    framerate: int,
    loop: int = 0,
    optimize: bool = True,
) -> None:
    """Make a GIF of picture files.

    Args:
        loop: Number of loops (0 = infinite).
        optimize: Optimize GIF file size.
    """
    from PIL import Image

    def pictures() -> Iterator[Picture]:
        # One open file at a time: a system allows only so many
        for file in files[1:]:
            with Image.open(file) as picture:
                yield picture

    with Image.open(files[0]) as first:
        first.save(
            output_path,
            save_all=True,
            append_images=pictures(),
            duration=int(1000 / framerate),
            loop=loop,
            optimize=optimize,
        )
