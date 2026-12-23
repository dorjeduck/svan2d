"""A transform is a list of steps, outermost first, as SVG writes one."""

import pytest

from svan2d.core.transform import (
    Rotate,
    Scale,
    SkewX,
    SkewY,
    Translate,
    svg_transform,
    transformed_point,
)


@pytest.mark.unit
def test_svg_text():
    steps = (Translate(1, -2.5), Rotate(-30), Scale(2.0, 2.0), Scale(2.0, 0.5), SkewX(5), SkewY(-6))
    assert svg_transform(steps) == (
        "translate(1,-2.5) rotate(-30) scale(2.0) scale(2.0,0.5) skewX(5) skewY(-6)"
    )
    assert svg_transform(()) == ""


@pytest.mark.unit
@pytest.mark.parametrize("step, expected", [
    (Translate(5, 7), (15, 27)),
    (Rotate(90), (-20, 10)),
    (Scale(2, 3), (20, 60)),
    (SkewX(45), (30, 20)),
    (SkewY(45), (10, 30)),
], ids=repr)
def test_a_point_through_one_step(step, expected):
    assert transformed_point((step,), 10, 20) == pytest.approx(expected)


@pytest.mark.unit
def test_the_last_step_is_applied_first():
    assert transformed_point((Translate(100, 0), Scale(2, 2)), 10, 20) == (120, 40)
    assert transformed_point((Scale(2, 2), Translate(100, 0)), 10, 20) == (220, 40)
