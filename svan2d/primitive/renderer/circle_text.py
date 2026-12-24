from __future__ import annotations

from typing import TYPE_CHECKING

import drawsvg as dw

from .base import Renderer

if TYPE_CHECKING:
    from ..state.circle_text import CircleTextState


def _circle_path_id(radius: float, text_facing_inward: bool) -> str:
    """A name for the circle the text runs along.

    The path is described entirely by its radius and which way the text faces,
    so the name is made from those two. Naming it after the renderer instead
    would give every ring in a scene the same name: renderers are cached one
    per state class, so they are all the same object. Two rings that really do
    share a circle share this name too, and referring to one definition of it
    is what they want.
    """
    facing = "in" if text_facing_inward else "out"
    return f"circle_path_{facing}_{radius:g}".replace(".", "_").replace("-", "m")


def _angle_fraction(angle: float, text_facing_inward: bool) -> float:
    """Where on the circle path a Cartesian angle (0=East, CCW) lies, as a
    fraction of one turn from the top.

    The path runs clockwise from the top for inward-facing text and
    counter-clockwise for outward-facing text.
    """
    if text_facing_inward:
        return (90 - angle) % 360 / 360
    return (angle - 90) % 360 / 360


class CircleTextRenderer(Renderer["CircleTextState"]):
    """Renderer for text laid out along a circular path."""

    def __init__(self) -> None:
        pass

    def _render_core(
        self, state: "CircleTextState", drawing: dw.Drawing | None = None
    ) -> dw.Group:
        """Render the circular text with the given state (core geometry only)"""

        # Create the circular path that text will follow
        circle_path = self._create_circle_path(
            text_facing_inward=state.text_facing_inward,
            radius=state.radius,
            path_id=_circle_path_id(state.radius, state.text_facing_inward),
        )

        # Create a group to hold the text elements
        group = dw.Group()

        if isinstance(state.text, list):
            # Handle multiple texts with custom angles or even distribution
            texts = state.text
            num_texts = len(texts)

            # Validate angles if provided
            if state.angles is not None and len(state.angles) < num_texts:
                raise ValueError(
                    f"Length of angles ({len(state.angles)}) must be equal or bigger than number of texts ({num_texts})"
                )

            # `rotation` is not added here: the element's transform already
            # turns the whole circle by it.
            for i, text_content in enumerate(texts):
                if state.angles is not None:
                    # Use custom angle - convert Cartesian degrees (0=East, CCW) to path fraction
                    text_position = _angle_fraction(
                        state.angles[i], state.text_facing_inward
                    )
                else:
                    # Distribute texts evenly around one full circle (0 to 1 range)
                    text_position = i / num_texts

                text_element = self._create_text_element(
                    text_content, text_position, circle_path, state, drawing
                )
                group.append(text_element)
        else:
            # Handle single text, at the top; the transform applies `rotation`
            text_element = self._create_text_element(
                state.text, 0.0, circle_path, state, drawing
            )
            group.append(text_element)

        return group

    def _create_circle_path(
        self,
        text_facing_inward: bool,
        radius: float,
        path_id: str = "circlepath",
    ) -> dw.Path:
        """Create a circular path for text to follow.

        Goes around twice so text is never cut off.

        Args:
            text_facing_inward: If True, text faces inward; outward otherwise.
            radius: Radius of the circle.
            path_id: ID for the path element.
        """
        # Create circular path that goes around twice: 6→12→6→12→6
        # Start at bottom (6 o'clock), go up to top (12 o'clock), back down, up again, back down
        # This provides plenty of path length so text is never cut off
        # Arc direction determines text facing: clockwise (0,1) = inward, counter-clockwise (0,0) = outward
        arc_direction = "1" if text_facing_inward else "0"
        d_attr = (
            f"M 0,{radius} "  # Start at bottom (6 o'clock)
            f"A {radius},{radius} 0 0,{arc_direction} 0,{-radius} "  # First half: 6→12
            f"A {radius},{radius} 0 0,{arc_direction} 0,{radius} "  # Second half: 12→6
            f"A {radius},{radius} 0 0,{arc_direction} 0,{-radius} "  # Third half: 6→12
            f"A {radius},{radius} 0 0,{arc_direction} 0,{radius}"  # Fourth half: 12→6
        )
        return dw.Path(d=d_attr, id=path_id)

    def _create_text_element(
        self,
        text_content: str,
        offset: float,
        circle_path: dw.Path,
        state: "CircleTextState",
        drawing: dw.Drawing | None,
    ) -> dw.Text:
        """Create a single text element at the specified offset.

        Args:
            text_content: The text to display.
            offset: Position offset (0–1 range).
            circle_path: The circular path for text to follow.
            state: State containing text attributes.
            drawing: Optional drawing context for gradient/pattern resolution.
        """

        # Map offset to path coordinates
        mapped_offset = 0.25 + (offset * 0.5)

        text_kwargs = {
            "text": text_content,
            "font_family": state.font_family,
            "font_size": state.font_size,
            "font_weight": state.font_weight,
            "letter_spacing": state.letter_spacing_px,
            "path": circle_path,
            "start_offset": f"{mapped_offset*100}%",
            "text_anchor": state.text_anchor,
            "dominant_baseline": state.dominant_baseline,
        }

        self._set_fill_and_stroke_kwargs(state, text_kwargs, drawing)

        # Add letter spacing if specified
        if abs(state.letter_spacing_px) > 1e-10:
            text_kwargs["letter_spacing"] = state.letter_spacing_px

        return dw.Text(**text_kwargs)  # type: ignore[return-value]
