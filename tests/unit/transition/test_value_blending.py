"""What blends a value: the value itself, its state, or the engine"""

from dataclasses import dataclass, replace

import pytest

from svan2d import transition
from svan2d.core import Color, Em, Interpolatable, Point2D
from svan2d.primitive.effect.filter import GaussianBlurFilter
from svan2d.primitive.effect.filter.base import Filter
from svan2d.primitive.effect.gradient import GradientStop, LinearGradient
from svan2d.primitive.effect.gradient.base import Gradient
from svan2d.primitive.effect.pattern.base import Pattern
from svan2d.primitive.state import CircleState
from svan2d.transition.easing_resolver import EasingResolver
from svan2d.transition.interpolation_engine import InterpolationEngine
from svan2d.velement import VElement

pytestmark = pytest.mark.unit


@dataclass(frozen=True)
class Level(Interpolatable):
    """A value type svan2d knows nothing about."""

    value: float

    def blend(self, other, t):
        return Level(self.value + (other.value - self.value) * t)


class Decibel(float, Interpolatable):
    """A number with a blend of its own."""

    def blend(self, other, t):
        return Decibel(max(self, other))


@dataclass(frozen=True)
class NotOptedIn:
    """Has the method, but does not say that it is an Interpolatable."""

    value: float

    def interpolate(self, other, t):
        raise AssertionError("not asked for")


@dataclass(frozen=True)
class GaugeState(CircleState):
    level: object = None
    heading: float = 0

    def is_angle(self, field):
        return field.name == "heading" or super().is_angle(field)


@pytest.fixture
def blend():
    engine = InterpolationEngine(EasingResolver({}))

    def value(field_name, start, end, t, **options):
        state = GaugeState(radius=10)
        return engine.interpolate_value(
            state, state, field_name, start, end, t, **options
        )

    return value


def gauge(**fields):
    return GaugeState(radius=10, **fields)


GRADIENT = LinearGradient(
    Point2D(0, 0),
    Point2D(1, 1),
    (GradientStop(0, Color("#FF0000"), 1), GradientStop(1, Color("#0000FF"), 1)),
)
BLUR = GaussianBlurFilter(4)


class TestOwnValueType:
    def test_blends_between_keystates(self):
        element = VElement().keystates([gauge(level=Level(0)), gauge(level=Level(10))])
        assert element.get_frame(0.25).level == Level(2.5)

    def test_follows_the_easing(self):
        element = (
            VElement()
            .keystate(gauge(level=Level(0)), at=0)
            .transition(easing_dict={"level": lambda t: t * t})
            .keystate(gauge(level=Level(10)), at=1)
        )
        assert element.get_frame(0.5).level == Level(2.5)

    def test_blends_in_an_attribute_timeline(self):
        element = (
            VElement()
            .attributes(keystates_dict={"level": [(0.0, Level(0)), (1.0, Level(10))]})
            .keystates([gauge(), gauge()])
        )
        assert element.get_frame(0.25).level == Level(2.5)

    def test_a_custom_function_comes_first(self, blend):
        custom = {"level": lambda start, end, t: "custom"}
        value = blend(
            "level", Level(0), Level(1), 0.5, segment_interpolation_config=custom
        )
        assert value == "custom"

    def test_comes_before_the_type_it_is_built_on(self, blend):
        assert blend("level", Decibel(1), Decibel(5), 0.1) == 5

    def test_two_easings_are_averaged(self, blend):
        assert blend("level", Level(0), Level(10), (0.2, 0.4)).value == pytest.approx(3)

    @pytest.mark.parametrize("start, end", [(Level(1), None), (None, Level(1))])
    def test_switches_halfway_to_and_from_none(self, blend, start, end):
        assert blend("level", start, end, 0.49) is start
        assert blend("level", start, end, 0.5) is end

    def test_the_method_alone_is_not_enough(self, blend):
        start, end = NotOptedIn(0), NotOptedIn(1)
        assert blend("level", start, end, 0.49) is start
        assert blend("level", start, end, 0.5) is end

    def test_has_to_say_how_it_blends(self):
        class Silent(Interpolatable):
            pass

        with pytest.raises(TypeError, match="blend"):
            Silent()

    @pytest.mark.parametrize("other", [Color("#FF0000"), Em(0.2), GRADIENT, BLUR])
    def test_is_never_asked_to_blend_with_another_kind(self, other):
        level = Level(1)
        assert level.interpolate(other, 0.49) is level
        assert level.interpolate(other, 0.5) is other
        assert other.interpolate(level, 0.49) is other
        assert other.interpolate(level, 0.5) is level

    def test_kinds_of_one_family_are_different_kinds(self):
        class Louder(Level):
            pass

        quiet, loud = Level(1), Louder(3)
        assert loud.interpolate(quiet, 0.49) is loud
        assert loud.interpolate(quiet, 0.5) is quiet
        assert quiet.interpolate(loud, 0.5) == Level(2), "a Louder is a Level too"


class TestBuiltInValues:
    @pytest.mark.parametrize("kind", [Color, Em, Gradient, Pattern, Filter])
    def test_blend_themselves(self, kind):
        assert issubclass(kind, Interpolatable)

    def test_em_stays_em(self):
        assert Em(0.2).interpolate(Em(0.4), 0.25).value == pytest.approx(0.25)

    @pytest.mark.parametrize("start", [Color("#FF0000"), Em(0.2), GRADIENT, BLUR])
    def test_switch_halfway_to_another_kind(self, blend, start):
        assert blend("level", start, Level(1), 0.49) is start
        assert blend("level", start, Level(1), 0.5) == Level(1)

    def test_color(self, blend):
        red, blue = Color("#FF0000"), Color("#0000FF")
        assert blend("fill_color", red, blue, 0.3) == red.interpolate(blue, 0.3)

    def test_gradient(self, blend):
        moved = replace(GRADIENT, start=Point2D(1, 0))
        assert blend("fill_gradient", GRADIENT, moved, 0.25).start == Point2D(0.25, 0)

    def test_filter(self, blend):
        assert blend("filter", BLUR, GaussianBlurFilter(8), 0.5).std_deviation == 6

    @pytest.mark.parametrize("effect", [GRADIENT, BLUR])
    def test_effect_switches_halfway_to_and_from_none(self, blend, effect):
        assert blend("level", effect, None, 0.49) is effect
        assert blend("level", effect, None, 0.5) is None
        assert blend("level", None, effect, 0.49) is None
        assert blend("level", None, effect, 0.5) is effect

    def test_an_element_loses_its_gradient_halfway(self):
        element = VElement().keystates([gauge(fill_gradient=GRADIENT), gauge()])
        assert element.get_frame(0.49).fill_gradient is GRADIENT
        assert element.get_frame(0.5).fill_gradient is None


class TestEngineValues:
    def test_point_has_an_easing_per_axis(self, blend):
        value = blend("pos", Point2D(0, 0), Point2D(10, 10), (0.2, 0.8))
        assert value == Point2D(2, 8)

    def test_number_averages_two_easings(self, blend):
        assert blend("radius", 0, 10, (0.2, 0.4)) == pytest.approx(3)

    @pytest.mark.parametrize("field_name", ["rotation", "heading"])
    def test_angle_takes_the_short_way(self, blend, field_name):
        assert blend(field_name, 350, 10, 0.5) == 360
        assert blend(field_name, 350, 10, 0.5, exact_rotation=True) == 180

    @pytest.mark.parametrize("start, end", [(False, True), (True, False), (True, 3)])
    def test_booleans_switch_halfway(self, blend, start, end):
        assert blend("closed", start, end, 0.49) is start
        assert blend("closed", start, end, 0.5) is end

    def test_other_numbers_do_not(self, blend):
        assert blend("radius", 350, 10, 0.5) == 180


def test_type_interpolators_are_gone():
    assert not hasattr(transition, "TypeInterpolators")
