"""Bounds of grouped elements are taken where the group puts them."""

from dataclasses import replace

import pytest

from svan2d.core.point2d import Point2D
from svan2d.primitive.state.circle import CircleState
from svan2d.primitive.state.rectangle import RectangleState
from svan2d.velement import VElement, VElementGroup
from svan2d.velement.velement_group import VElementGroupState
from svan2d.vscene import VScene
from svan2d.vscene.bounds import scene_bounds_at

BASE = VElementGroupState()
# From (10, 0) to (30, 10): no transform leaves its bounds as they are
BOX = VElement(state=RectangleState(width=20, height=10, pos=Point2D(20, 5)))


def _bounds(*elements, t=0.0):
    return scene_bounds_at(VScene(width=400, height=400).add_elements(list(elements)), t)


@pytest.mark.parametrize(
    "state, expected",
    [
        (BASE, (10, 0, 30, 10)),
        (replace(BASE, pos=Point2D(100, 50)), (110, 50, 130, 60)),
        (replace(BASE, scale=2), (20, 0, 60, 20)),
        (replace(BASE, scale=2, scale_y=3), (20, 0, 60, 60)),
        # Counter-clockwise, as rotation is everywhere
        (replace(BASE, rotation=90), (-10, 10, 0, 30)),
        # 45 degrees: the top edge moves right by the height
        (replace(BASE, skew_x=45), (10, 0, 40, 10)),
        # Scaled about (10, 0); the origin's y points down
        (replace(BASE, scale=2, transform_origin_x=10), (10, 0, 50, 20)),
        (replace(BASE, scale=2, transform_origin_y=-10), (20, -10, 60, 10)),
    ],
)
def test_group_transform(state, expected):
    assert _bounds(VElementGroup(state=state, elements=[BOX])) == pytest.approx(expected)


def test_nested_groups():
    inner = VElementGroup(state=replace(BASE, scale=2), elements=[BOX])
    outer = VElementGroup(state=replace(BASE, pos=Point2D(100, 0)), elements=[inner])
    assert _bounds(outer) == pytest.approx((120, 0, 160, 20))


def test_children_run_on_the_groups_time():
    moving = VElement().keystates(
        [CircleState(radius=10), CircleState(radius=10, pos=Point2D(100, 0))]
    )
    group = VElementGroup(elements=[moving], group_easing=lambda t: 1.0)
    assert _bounds(group, t=0.0)[0] == pytest.approx(90, abs=0.1)


def test_a_hidden_group_has_no_bounds():
    assert _bounds(VElementGroup(state=replace(BASE, opacity=0), elements=[BOX])) is None
    late = VElementGroup(elements=[BOX]).keystate(BASE, at=0.5).keystate(BASE, at=1.0)
    assert _bounds(late, t=0.2) is None
