"""Base scene class - what the exporter, the converters and other scenes rely on."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

from svan2d.core.logger import get_logger
from svan2d.velement.base_velement import describe

if TYPE_CHECKING:
    import drawsvg as dw

    from svan2d.core.color import Color
    from svan2d.core.enums import Origin
    from svan2d.vscene.render_session import RenderSession

logger = get_logger()


class BaseVScene(ABC):
    """Abstract base class for everything that is a picture at each time from 0 to 1.

    VScene, VSceneComposite and VSceneSequence are, so each can be exported, stand
    in a composite or a sequence, and be shown during a pause.
    """

    @property
    @abstractmethod
    def width(self) -> float:
        """Width in pixels."""

    @property
    @abstractmethod
    def height(self) -> float:
        """Height in pixels."""

    @property
    @abstractmethod
    def origin(self) -> Origin:
        """Where the drawing's (0, 0) lies."""

    @property
    @abstractmethod
    def background(self) -> Color | None:
        """The color the whole picture stands on, None if there isn't one."""

    @abstractmethod
    def to_drawing(
        self,
        frame_time: float = 0.0,
        render_scale: float = 1.0,
        width: float | None = None,
        height: float | None = None,
        session: RenderSession | None = None,
    ) -> dw.Drawing:
        """Render as a drawsvg Drawing at a time point.

        Args:
            frame_time: Time point to render (0.0 to 1.0)
            render_scale: Scale factor for rendering
            width: Output width in pixels (default: width * render_scale)
            height: Output height in pixels (default: height * render_scale)
            session: Give the same one for every frame of a run to save time: what
                has come to rest is then drawn once
        """

    def to_svg(
        self,
        frame_time: float = 0.0,
        render_scale: float = 1.0,
        width: float | None = None,
        height: float | None = None,
        filename: str | None = None,
        log: bool = True,
        session: RenderSession | None = None,
    ) -> str:
        """Render to an SVG string at a time point.

        Args:
            filename: Optional filename to save the SVG to
            log: Whether to log the save operation

        The others are those of to_drawing, as are the errors raised.
        """
        drawing = self.to_drawing(
            frame_time=frame_time,
            render_scale=render_scale,
            width=width,
            height=height,
            session=session,
        )
        svg_string: str = drawing.as_svg()  # type: ignore[assignment]

        if filename:
            drawing.save_svg(filename)
            if log:
                logger.info(f'SVG exported to "{filename}"')

        return svg_string


def require_scene(value: object) -> BaseVScene:
    """The value, if it is a scene.

    Raises:
        TypeError: If it isn't, naming what it is
    """
    if isinstance(value, BaseVScene):
        return value
    raise TypeError(
        "a scene must be a VScene, VSceneComposite or VSceneSequence "
        f"(or another BaseVScene), got {describe(value)}"
    )
