"""Main API for font-to-vertex conversion"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace

from svan2d.core.color import Color
from svan2d.core.point2d import Point2D
from svan2d.primitive.registry import renderer
from svan2d.primitive.state.base_vertex import VertexState
from svan2d.primitive.state.state_collection import StateCollectionState
from svan2d.primitive.vertex.vertex_contours import VertexContours

from .contour_classifier import classify_contours
from .glyph_extractor import FONTTOOLS_AVAILABLE, extract_glyph_outline, load_font


def _map_contour_vertices(
    contours: VertexContours,
    func: Callable[[Point2D], Point2D],
) -> VertexContours:
    """Apply a vertex transform function to all contours (outer + holes)."""
    from svan2d.primitive.vertex.vertex_loop import VertexLoop

    new_outer = VertexLoop(
        [func(v) for v in contours.outer.vertices],
        closed=contours.outer.closed,
    )
    new_holes = None
    if contours.has_holes:
        new_holes = [
            VertexLoop([func(v) for v in hole.vertices], closed=hole.closed)
            for hole in contours.holes
        ]
    return VertexContours(new_outer, new_holes)


def _transform_contours(
    contours: VertexContours, scale: float, center: bool = True, cursor_x: float = 0.0
) -> VertexContours:
    """Scale contours and optionally center at origin.

    Y is flipped (font coords have Y up, SVG has Y down).

    Args:
        contours: Source contours
        scale: Scale factor
        center: If True, center glyph at origin. If False, position at cursor_x.
        cursor_x: X position for text layout (only used when center=False)
    """
    if center:
        centroid = contours.centroid()
        ox, oy = -centroid.x, -centroid.y

        def xform(v: Point2D) -> Point2D:
            return Point2D((v.x + ox) * scale, -(v.y + oy) * scale)
    else:
        def xform(v: Point2D) -> Point2D:
            return Point2D(v.x * scale + cursor_x, -v.y * scale)

    return _map_contour_vertices(contours, xform)


def _offset_contours(
    contours: VertexContours, offset_x: float, offset_y: float
) -> VertexContours:
    """Offset all vertices in contours by (offset_x, offset_y)."""
    return _map_contour_vertices(
        contours, lambda v: Point2D(v.x + offset_x, v.y + offset_y)
    )


def _get_glyph_renderer():
    from svan2d.primitive.renderer.base_vertex import VertexRenderer

    return VertexRenderer


@renderer(_get_glyph_renderer)
@dataclass(frozen=True)
class GlyphState(VertexState):
    """State for a single glyph contour (one connected component).

    Unlike other VertexState subclasses that generate their geometry,
    GlyphState holds pre-computed VertexContours from font extraction.
    """

    _contours: VertexContours | None = None

    def need_morph(self, state) -> bool:
        """Always morph between glyphs since they have different contours."""
        # Different glyph characters always need morphing even though same type
        return True

    def _generate_contours(self) -> VertexContours:
        """Return the pre-computed contours."""
        if self._contours is None:
            raise ValueError(
                "GlyphState has no contours. Use FontGlyphs.get_state() to create."
            )
        return self._contours


class FontGlyphs:
    """Load a font and extract glyph vertices for morphing.

    Example:
        font = FontGlyphs("Helvetica.ttf")
        letter_a = font.get_state("A", num_vertices=128)
        word_cat = font.get_word("CAT", num_vertices=128, spacing=50)
    """

    def __init__(self, font_path: str):
        """Load a font file.

        Args:
            font_path: Path to TTF or OTF font file
        """
        if not FONTTOOLS_AVAILABLE:
            raise ImportError(
                "fonttools is required for font processing. "
                "Install it with: pip install fonttools"
            )
        self._font = load_font(font_path)
        self._font_path = font_path

        # Cache glyph metrics for layout
        self._units_per_em = self._font["head"].unitsPerEm

        # Populated by measure_char_widths, get_word, get_letters
        self.last_char_widths: list[float] = []

    def _resolve_scale(self, height: float | None, scale: float | None) -> float:
        """Resolve scale from height or scale parameter.

        Args:
            height: Desired height in scene units (takes precedence).
            scale: Direct scale factor.
        """
        if height is not None:
            # Calculate scale from desired height
            # Capital letters are typically ~70% of em height
            return height / (self._units_per_em * 0.7)
        elif scale is not None:
            return scale
        else:
            # Default: 50 units tall
            return 50 / (self._units_per_em * 0.7)

    def get_state(
        self,
        char: str,
        num_vertices: int | None = None,
        height: float | None = None,
        scale: float | None = None,
        pos: Point2D | None = None,
        fill_color: Color | None = None,
        stroke_color: Color | None = None,
        stroke_width: float = 0.0,
        _center: bool = True,
        _cursor_x: float = 0.0,
    ) -> StateCollectionState:
        """Get a StateCollectionState for a single character.

        Multi-part characters (like 'i', 'j') return a StateCollectionState
        with multiple GlyphState objects.

        Args:
            char: Single character to extract
            num_vertices: Vertex count per contour
            height: Desired height in scene units (preferred over scale)
            scale: Direct scale factor (use height instead for intuitive sizing)
            pos: Position offset (default: origin) - applied during rendering
            fill_color: Fill color (default: white)
            stroke_color: Stroke color (default: none)
            stroke_width: Stroke width (default: 0)
            _center: Internal - if True center at origin, if False for text layout
            _cursor_x: Internal - cursor X position for text layout

        Returns:
            StateCollectionState containing one GlyphState per disconnected component
        """
        glyphs = self._glyph_states(
            char,
            num_vertices=num_vertices,
            height=height,
            scale=scale,
            pos=pos,
            fill_color=fill_color,
            stroke_color=stroke_color,
            stroke_width=stroke_width,
            center=_center,
            cursor_x=_cursor_x,
        )
        return StateCollectionState(states=[*glyphs])

    def _glyph_states(
        self,
        char: str,
        *,
        num_vertices: int | None = None,
        height: float | None = None,
        scale: float | None = None,
        pos: Point2D | None = None,
        fill_color: Color | None = None,
        stroke_color: Color | None = None,
        stroke_width: float = 0.0,
        center: bool = True,
        cursor_x: float = 0.0,
    ) -> list[GlyphState]:
        """One GlyphState per disconnected component of a character; the
        arguments are those of get_state()."""
        if len(char) != 1:
            raise ValueError(f"Expected single character, got '{char}'")

        # Resolve num_vertices from config if not specified
        if num_vertices is None:
            from svan2d.config import ConfigKey, get_config

            config = get_config()
            num_vertices = config.get(ConfigKey.STATE_VISUAL_NUM_VERTICES, 128)

        assert num_vertices is not None
        # Resolve scale
        resolved_scale = self._resolve_scale(height, scale)

        # Extract glyph outline
        outline = extract_glyph_outline(self._font, char)

        # Classify contours and build VertexContours
        contours_list = classify_contours(outline, num_vertices)

        if not contours_list:
            raise ValueError(f"Character '{char}' has no contours")

        # Default colors
        if fill_color is None:
            fill_color = Color("#ffffff")

        # Default position
        if pos is None:
            pos = Point2D(0, 0)

        # Create GlyphState for each disconnected component
        states = []
        for contours in contours_list:
            # Transform contours (scale and center/position, but NOT pos offset)
            transformed = _transform_contours(
                contours, resolved_scale, center=center, cursor_x=cursor_x
            )

            state = GlyphState(
                pos=pos,  # Position applied during rendering via translate transform
                fill_color=fill_color,
                stroke_color=stroke_color,
                stroke_width=stroke_width,
                _num_vertices=num_vertices,
                _contours=transformed,
            )
            states.append(state)

        return states

    def get_advance_width(self, char: str) -> float:
        """Get the advance width for a character in font units."""
        outline = extract_glyph_outline(self._font, char)
        return outline.advance_width

    def measure_char_widths(
        self, text: str, font_size: float, letter_spacing: float = 1.0
    ) -> list[float]:
        """Get scaled advance width for each character in text.

        Args:
            text: String to measure.
            font_size: Font size in scene units.
            letter_spacing: Multiplier for character widths (1.0 = normal).

        Returns:
            List of widths, one per character. Spaces use "n" width as fallback.
        """
        scale = font_size / self._units_per_em
        widths: list[float] = []
        for ch in text:
            if ch == " ":
                widths.append(self.get_advance_width("n") * scale * letter_spacing)
            else:
                widths.append(self.get_advance_width(ch) * scale * letter_spacing)
        self.last_char_widths = widths
        return widths

    def measure_text_width(
        self, text: str, font_size: float, letter_spacing: float = 1.0
    ) -> float:
        """Get total scaled width of text.

        Args:
            text: String to measure.
            font_size: Font size in scene units.
            letter_spacing: Multiplier for character widths (1.0 = normal).
        """
        return sum(self.measure_char_widths(text, font_size, letter_spacing))

    def centered_char_x_positions(
        self, text: str, font_size: float, letter_spacing: float = 1.0
    ) -> list[float]:
        """Return the centred x position for each character in text.

        Positions are relative to the text block's horizontal centre (0.0),
        so the full block spans [-total_width/2, total_width/2]. Each value
        is the centre x of that character's advance cell.

        Args:
            text: String to lay out.
            font_size: Font size in scene units.
            letter_spacing: Multiplier for character widths (1.0 = normal).

        Returns:
            List of x positions, one per character (including spaces).
        """
        widths = self.measure_char_widths(text, font_size, letter_spacing)
        total_width = sum(widths)
        positions: list[float] = []
        cursor = -total_width / 2
        for w in widths:
            positions.append(cursor + w / 2)
            cursor += w
        return positions

    def get_word(
        self,
        text: str,
        num_vertices: int | None = None,
        height: float | None = None,
        scale: float | None = None,
        letter_spacing: float = 1.0,
        pos: Point2D | None = None,
        fill_color: Color | None = None,
        stroke_color: Color | None = None,
        stroke_width: float = 0.0,
    ) -> StateCollectionState:
        """Get a StateCollectionState for a word.

        All character glyphs are flattened into a single StateCollectionState,
        ready for word-to-word morphing.

        Args:
            text: String to convert
            num_vertices: Vertex count per contour
            height: Desired letter height in scene units (preferred over scale)
            scale: Direct scale factor (use height instead for intuitive sizing)
            letter_spacing: Multiplier for space between letters (1.0 = normal, 0.5 = tight)
            pos: Center position (default: origin)
            fill_color: Fill color
            stroke_color: Stroke color
            stroke_width: Stroke width

        Returns:
            StateCollectionState containing all glyph states
        """
        if not text:
            return StateCollectionState(states=[])

        # Resolve num_vertices from config if not specified
        if num_vertices is None:
            from svan2d.config import ConfigKey, get_config

            config = get_config()
            num_vertices = config.get(ConfigKey.STATE_VISUAL_NUM_VERTICES, 128)

        # Resolve scale
        resolved_scale = self._resolve_scale(height, scale)

        target_pos: Point2D = pos if pos is not None else Point2D(0, 0)

        # Pre-compute char widths (also populates last_char_widths)
        equiv_font_size = resolved_scale * self._units_per_em
        char_widths = self.measure_char_widths(text, equiv_font_size, letter_spacing)

        # First pass: collect glyphs with text layout positioning in vertices
        all_glyph_states = []
        cursor_x = 0.0

        for i, char in enumerate(text):
            if char == " ":
                cursor_x += char_widths[i]
                continue

            glyphs = self._glyph_states(
                char,
                num_vertices=num_vertices,
                scale=resolved_scale,
                pos=Point2D(0, 0),
                fill_color=fill_color,
                stroke_color=stroke_color,
                stroke_width=stroke_width,
                center=False,  # Text layout mode
                cursor_x=cursor_x,
            )
            all_glyph_states.extend(glyphs)

            cursor_x += char_widths[i]

        if not all_glyph_states:
            return StateCollectionState(states=[])

        # Calculate word bounding box for centering
        all_vertices = []
        for state in all_glyph_states:
            contours = state._generate_contours()
            all_vertices.extend(contours.outer.vertices)
            if contours.has_holes:
                for hole in contours.holes:
                    all_vertices.extend(hole.vertices)

        min_x = min(v.x for v in all_vertices)
        max_x = max(v.x for v in all_vertices)
        min_y = min(v.y for v in all_vertices)
        max_y = max(v.y for v in all_vertices)

        word_center_x = (min_x + max_x) / 2
        word_center_y = (min_y + max_y) / 2

        # Offset to center word at target_pos
        offset_x = target_pos.x - word_center_x
        offset_y = target_pos.y - word_center_y

        # Second pass: for each glyph, center vertices at origin and set pos to actual position
        # This ensures each glyph has a unique pos (required for M→N morphing deduplication)
        final_states = []
        for state in all_glyph_states:
            contours = state._generate_contours()

            # Calculate this glyph's centroid
            glyph_centroid = contours.centroid()

            # Center vertices at origin
            centered_contours = _offset_contours(
                contours, -glyph_centroid.x, -glyph_centroid.y
            )

            # Set pos to actual glyph position (centroid + word centering offset)
            glyph_pos = Point2D(
                glyph_centroid.x + offset_x, glyph_centroid.y + offset_y
            )

            new_state = replace(
                state,
                pos=glyph_pos,
                _contours=centered_contours,
            )
            final_states.append(new_state)

        return StateCollectionState(states=final_states)

    def get_letters(
        self,
        text: str,
        num_vertices: int | None = None,
        height: float | None = None,
        scale: float | None = None,
        letter_spacing: float = 1.0,
        pos: Point2D | None = None,
        fill_color: Color | None = None,
        stroke_color: Color | None = None,
        stroke_width: float = 0.0,
    ) -> list[StateCollectionState]:
        """Get individually-animatable letter states with shared baseline alignment.

        Like get_word(), computes a word-level bounding box so all letters share
        a consistent vertical reference. Unlike get_word(), returns one
        StateCollectionState per non-space character instead of flattening into one.

        Args:
            text: String to convert
            num_vertices: Vertex count per contour
            height: Desired letter height in scene units (preferred over scale)
            scale: Direct scale factor (use height instead for intuitive sizing)
            letter_spacing: Multiplier for space between letters (1.0 = normal)
            pos: Center position of the whole word (default: origin)
            fill_color: Fill color
            stroke_color: Stroke color
            stroke_width: Stroke width

        Returns:
            List of StateCollectionState, one per non-space character.
            Spaces affect layout but are not included in the output.
        """
        if not text:
            return []

        # Resolve num_vertices from config if not specified
        if num_vertices is None:
            from svan2d.config import ConfigKey, get_config

            config = get_config()
            num_vertices = config.get(ConfigKey.STATE_VISUAL_NUM_VERTICES, 128)

        # Resolve scale
        resolved_scale = self._resolve_scale(height, scale)

        target_pos: Point2D = pos if pos is not None else Point2D(0, 0)

        # Pre-compute char widths (also populates last_char_widths)
        equiv_font_size = resolved_scale * self._units_per_em
        char_widths = self.measure_char_widths(text, equiv_font_size, letter_spacing)

        # First pass: collect glyphs with text layout positioning,
        # tracking which glyph states belong to which character
        char_glyph_groups: list[list[GlyphState]] = []
        all_glyph_states: list[GlyphState] = []
        cursor_x = 0.0

        for i, char in enumerate(text):
            if char == " ":
                cursor_x += char_widths[i]
                continue

            glyphs = self._glyph_states(
                char,
                num_vertices=num_vertices,
                scale=resolved_scale,
                pos=Point2D(0, 0),
                fill_color=fill_color,
                stroke_color=stroke_color,
                stroke_width=stroke_width,
                center=False,
                cursor_x=cursor_x,
            )
            char_glyph_groups.append(glyphs)
            all_glyph_states.extend(glyphs)

            cursor_x += char_widths[i]

        if not all_glyph_states:
            return []

        # Calculate word bounding box for centering
        all_vertices = []
        for state in all_glyph_states:
            contours = state._generate_contours()
            all_vertices.extend(contours.outer.vertices)
            if contours.has_holes:
                for hole in contours.holes:
                    all_vertices.extend(hole.vertices)

        min_x = min(v.x for v in all_vertices)
        max_x = max(v.x for v in all_vertices)
        min_y = min(v.y for v in all_vertices)
        max_y = max(v.y for v in all_vertices)

        word_center_x = (min_x + max_x) / 2
        word_center_y = (min_y + max_y) / 2

        offset_x = target_pos.x - word_center_x
        offset_y = target_pos.y - word_center_y

        # Second pass: center each glyph's vertices at origin, set pos to actual position
        # Build a lookup from id -> final state
        final_state_by_id: dict[int, GlyphState] = {}
        for state in all_glyph_states:
            contours = state._generate_contours()
            glyph_centroid = contours.centroid()

            centered_contours = _offset_contours(
                contours, -glyph_centroid.x, -glyph_centroid.y
            )

            glyph_pos = Point2D(
                glyph_centroid.x + offset_x, glyph_centroid.y + offset_y
            )

            final_state_by_id[id(state)] = replace(
                state,
                pos=glyph_pos,
                _contours=centered_contours,
            )

        # Group final states back into per-character StateCollectionStates
        result = []
        for group in char_glyph_groups:
            result.append(
                StateCollectionState(states=[final_state_by_id[id(s)] for s in group])
            )

        return result

    def close(self):
        """Close the font file."""
        if self._font is not None:
            self._font.close()
            self._font = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
        return False


_font_glyphs_cache: dict[str, FontGlyphs] = {}


def get_font_glyphs(font_path: str) -> FontGlyphs:
    """Get a cached FontGlyphs instance for the given font path."""
    if font_path not in _font_glyphs_cache:
        _font_glyphs_cache[font_path] = FontGlyphs(font_path)
    return _font_glyphs_cache[font_path]
