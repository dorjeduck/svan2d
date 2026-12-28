"""What there is of an element to bump into, whatever engine it goes to."""

import math

import pytest

pytest.importorskip("pymunk")

from svan2d.core import Color, Point2D
from svan2d.physics.outline import Area, Disc, Look, Strip, look_at, outlines_of
from svan2d.primitive.state import (
    CircleState,
    CircleTextState,
    LineState,
    NumberFormat,
    NumberState,
    PathState,
    PolygonState,
    RectangleState,
    RingState,
    TextState,
)
from svan2d.velement import VElement, VElementGroup, VElementGroupState

INK = Color("#000000")


def _outline(state):
    (outline,) = outlines_of(Look(state))
    return outline


def _bounds(points):
    xs, ys = [p.x for p in points], [p.y for p in points]
    return pytest.approx((min(xs), min(ys), max(xs), max(ys)), abs=0.01)


@pytest.mark.unit
class TestShapes:
    def test_a_circle_is_a_disc(self):
        assert _outline(CircleState(radius=10)) == Disc(Point2D(0, 0), 10)

    def test_scale_counts(self):
        assert _outline(CircleState(radius=10, scale=3)).radius == pytest.approx(30)

    def test_half_the_stroke_is_outside(self):
        drawn = CircleState(radius=10, stroke_color=INK, stroke_width=4, scale=2)
        assert _outline(drawn).radius == pytest.approx(24)

    def test_a_stroke_that_is_not_drawn_does_not_count(self):
        assert _outline(CircleState(radius=10, stroke_width=4)).radius == 10
        faint = CircleState(radius=10, stroke_color=INK, stroke_opacity=0)
        assert _outline(faint).radius == 10

    def test_a_stroke_that_does_not_scale(self):
        drawn = CircleState(
            radius=10,
            stroke_color=INK,
            stroke_width=4,
            scale=2,
            non_scaling_stroke=True,
        )
        assert _outline(drawn).radius == pytest.approx(22)

    def test_a_skewed_circle_is_no_disc(self):
        assert isinstance(_outline(CircleState(radius=10, skew_x=30)), Area)

    def test_a_ring_has_a_hole(self):
        ring = _outline(RingState(inner_radius=20, outer_radius=30))
        assert _bounds(ring.edge) == (-30, -30, 30, 30)
        (hole,) = ring.holes
        assert all(math.hypot(*p) == pytest.approx(20) for p in hole)

    def test_a_line_is_a_strip(self):
        line = _outline(LineState(length=100, stroke_color=INK, stroke_width=6))
        assert isinstance(line, Strip)
        assert line.margin == 3
        assert _bounds(line.points) == (-50, 0, 50, 0)

    def test_y_points_up(self):
        """A polygon's first corner is drawn at the top."""
        up = _outline(PolygonState(num_sides=3, size=10))
        top = max(up.edge, key=lambda p: p.y)
        flipped = _outline(PolygonState(num_sides=3, size=10, y_up=True))
        bottom = min(flipped.edge, key=lambda p: p.y)
        assert top.y == pytest.approx(-bottom.y)

    def test_what_has_no_outline_asks_for_a_stand_in(self):
        with pytest.raises(ValueError, match="PathState.*stand_in"):
            outlines_of(Look(PathState()))


@pytest.mark.unit
class TestTexts:
    @pytest.fixture(autouse=True)
    def _boxes(self, monkeypatch):
        """Ten pixels for each character, whatever fonts are installed."""

        def box(text, font_family, font_size, **how):
            if font_family == "Missing":
                raise RuntimeError("font 'Missing' is not installed")
            width = 10 * len(text)
            return (-width / 2, -8, width / 2, 2) if text else None

        monkeypatch.setattr("svan2d.physics.outline.text_box", box)

    def test_a_text_is_the_box_around_it(self):
        area = _outline(TextState(text="svan2d"))
        assert _bounds(area.edge) == (-30, -2, 30, 8)

    def test_a_number_is_the_box_around_its_digits(self):
        area = _outline(NumberState(value=5, decimals=2))
        assert _bounds(area.edge) == (-20, -2, 20, 8)

    def test_scale_and_stroke_count(self):
        text = TextState(text="ab", scale=2, stroke_color=INK, stroke_width=2)
        area = _outline(text)
        assert _bounds(area.edge) == (-20, -4, 20, 16)
        assert area.margin == pytest.approx(2)

    def test_there_is_nothing_to_bump_into_without_letters(self):
        assert outlines_of(Look(TextState(text=""))) == []

    @pytest.mark.parametrize(
        "state",
        [
            TextState(text=["two", "lines"]),
            TextState(text="svan2d", font_family="Missing"),
            NumberState(value=5, format=NumberFormat.FIXED_ALIGNED),
            CircleTextState(text="svan2d"),
        ],
    )
    def test_what_has_no_box_asks_for_a_stand_in(self, state):
        with pytest.raises(ValueError, match="stand_in"):
            outlines_of(Look(state))


@pytest.mark.unit
class TestElements:
    def test_an_element_that_is_not_there_has_no_look(self):
        element = VElement().keystate(CircleState(), at=0.4)
        assert look_at(element, 0.3) is None
        assert look_at(element, 0.4) == Look(CircleState())

    def test_in_place_it_stays_the_same_on_the_way(self):
        start = CircleState(radius=5)
        end = CircleState(radius=5, pos=Point2D(9, 9), rotation=80)
        element = VElement().keystates([start, end])
        looks = [look_at(element, t) for t in (0.2, 0.7)]
        assert looks[0] != looks[1]
        assert looks[0].in_place() == looks[1].in_place()

    def test_a_group_has_the_outlines_of_its_children_where_they_are(self):
        group = VElementGroup(
            state=VElementGroupState(scale=2),
            elements=[
                VElement(state=CircleState(radius=5, pos=Point2D(10, 4))),
                VElement(state=RectangleState(width=8, height=2, rotation=90)),
            ],
        )
        disc, bar = outlines_of(look_at(group, 0.0))
        assert disc.center == Point2D(20, 8)
        assert disc.radius == pytest.approx(10)
        assert _bounds(bar.edge) == (-2, -8, 2, 8)

    def test_a_stand_in_replaces_the_shape_and_scales_with_the_element(self):
        element = VElement(state=TextState(text="svan2d", scale=2))
        look = look_at(element, 0.0, stand_in=CircleState(radius=7, pos=Point2D(1, 0)))
        assert outlines_of(look) == [Disc(Point2D(2, 0), pytest.approx(14))]
