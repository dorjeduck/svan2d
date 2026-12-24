"""Every gradient, pattern and filter blends with its own kind and only with it"""

import inspect
from dataclasses import replace

import pytest

from svan2d.core import Color, Interpolatable, Point2D
from svan2d.primitive.effect import filter as filters
from svan2d.primitive.effect import gradient as gradients
from svan2d.primitive.effect import pattern as patterns
from svan2d.primitive.renderer import CircleRenderer
from svan2d.primitive.state import CircleState

pytestmark = pytest.mark.unit

RED, BLUE = Color("#FF0000"), Color("#0000FF")
STOPS = (gradients.GradientStop(0, RED, 1), gradients.GradientStop(1, BLUE, 1))

EFFECTS = [
    gradients.LinearGradient(Point2D(0, 0), Point2D(1, 1), STOPS),
    gradients.RadialGradient(Point2D(0, 0), 10, STOPS),
    patterns.CheckerboardPattern(10, RED, BLUE),
    patterns.CustomPattern(10, 10, ((CircleState(), CircleRenderer()),)),
    patterns.DotsPattern(10, 2, RED),
    patterns.GridPattern(10, 1, RED),
    patterns.StripesPattern(10, RED, BLUE),
    filters.BlendFilter(),
    filters.ColorMatrixFilter(),
    filters.CompositeFilter((filters.GaussianBlurFilter(2),)),
    filters.CompositeFilterPrimitive(),
    filters.ConvolveMatrixFilter((0.0,) * 9),
    filters.DisplacementMapFilter(),
    filters.DropShadowFilter(color=RED),
    filters.FloodFilter(RED),
    filters.GaussianBlurFilter(2),
    filters.GlowFilter(color=RED),
    filters.ImageFilter("a.png"),
    filters.MergeNodeFilter(("a", "b")),
    filters.MorphologyFilter(),
    filters.OffsetFilter(1, 2),
    filters.TileFilter(),
    filters.TurbulenceFilter(),
]


def test_all_effects_are_listed():
    exported = {
        value
        for module in (filters, gradients, patterns)
        for value in vars(module).values()
        if inspect.isclass(value)
        and issubclass(value, Interpolatable)
        and not inspect.isabstract(value)
    }
    assert exported == {type(effect) for effect in EFFECTS}


@pytest.mark.parametrize("effect", EFFECTS, ids=lambda e: type(e).__name__)
def test_blends_with_its_own_kind(effect):
    assert effect.interpolate(replace(effect), 0.3) == effect


@pytest.mark.parametrize("effect", EFFECTS, ids=lambda e: type(e).__name__)
def test_switches_halfway_to_every_other_kind(effect):
    for other in [*EFFECTS, RED]:
        if type(other) is not type(effect):
            assert effect.interpolate(other, 0.49) is effect
            assert effect.interpolate(other, 0.5) is other


@pytest.mark.parametrize("effect", EFFECTS, ids=lambda e: type(e).__name__)
def test_leaves_the_rule_to_the_base_class(effect):
    assert type(effect).interpolate is Interpolatable.interpolate


def test_a_composite_switches_the_filters_that_do_not_match():
    blur, offset = filters.GaussianBlurFilter, filters.OffsetFilter
    start = filters.CompositeFilter((blur(2), blur(2)))
    end = filters.CompositeFilter((blur(4), offset(1, 1)))
    assert start.interpolate(end, 0.25).filters == (blur(2.5), blur(2))
    assert start.interpolate(end, 0.75).filters == (blur(3.5), offset(1, 1))
