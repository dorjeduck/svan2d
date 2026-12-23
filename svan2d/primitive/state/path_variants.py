"""Abstract base class for renderers with multiple path variants"""

from __future__ import annotations

from dataclasses import dataclass

from svan2d.core.color import Color
from svan2d.primitive.registry import renderer
from svan2d.primitive.renderer.path_variants import PathVariantsRenderer
from svan2d.primitive.state.base_color import ColorState


@renderer(PathVariantsRenderer)
@dataclass(frozen=True)
class PathVariantsState(ColorState):
    """Base state class for multi-path renderers"""

    size: float = 50
    case_sensitive: bool = False
    # Which of the renderer's PATH_VARIANTS to draw; None takes the first one.
    variant: str | None = None

    def __post_init__(self):
        super().__post_init__()
        self._none_color("fill_color")
        self._none_color("stroke_color")
