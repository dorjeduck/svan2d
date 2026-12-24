"""The search for the best offset gives up early, but never on the best one."""

import math
import random

import pytest

from svan2d.core import Point2D
from svan2d.transition.vertex_alignment import (
    AlignmentContext,
    AlignmentNorm,
    AngularAligner,
    EuclideanAligner,
)

N = 24
SMALL = random.Random(3)


def ring(radius):
    turns = [2 * math.pi * i / N for i in range(N)]
    return [
        Point2D(math.cos(a) * radius(i), math.sin(a) * radius(i))
        for i, a in enumerate(turns)
    ]


OUTLINES = {
    "round": ring(lambda i: 50),
    "four corners": ring(lambda i: 50 + 9 * (i % 6 == 0)),
    "rough": ring(lambda i: 30 + 30 * SMALL.random()),
    "other rough": ring(lambda i: 30 + 30 * SMALL.random()),
    "one point": [Point2D(1, 1)] * N,
}
OUTLINES["turned"] = OUTLINES["rough"][7:] + OUTLINES["rough"][:7]
OUTLINES["other turned"] = OUTLINES["other rough"][15:] + OUTLINES["other rough"][:15]
TOTALS = {
    "l1": sum,
    "l2": lambda distances: math.sqrt(sum(d**2 for d in distances)),
    "linf": max,
}


def tried_in_full(aligner, items1, items2, norm):
    """The first offset with the smallest total, without giving up any."""
    totals = [
        TOTALS[norm](
            [aligner._distance(items1[i], items2[(i + offset) % N]) for i in range(N)]
        )
        for offset in range(N)
    ]
    return totals, min(range(N), key=totals.__getitem__)


@pytest.mark.parametrize("norm", TOTALS)
@pytest.mark.parametrize("start", OUTLINES)
@pytest.mark.parametrize("end", OUTLINES)
def test_finds_an_offset_as_good_as_the_best(norm, start, end):
    aligner = EuclideanAligner(norm=norm)
    totals, best = tried_in_full(aligner, OUTLINES[start], OUTLINES[end], norm)
    found = aligner._best_offset(OUTLINES[start], OUTLINES[end])
    assert totals[found] == pytest.approx(totals[best], rel=1e-12, abs=1e-12)


@pytest.mark.parametrize("norm", list(AlignmentNorm))
def test_takes_the_first_of_equals(norm):
    points = OUTLINES["one point"]
    assert EuclideanAligner(norm=norm)._best_offset(points, points) == 0


@pytest.mark.parametrize("norm", TOTALS)
def test_turns_an_outline_back(norm):
    rough = OUTLINES["rough"]
    turned = rough[7:] + rough[:7]
    _, aligned = AngularAligner(norm=norm).align(rough, turned, AlignmentContext())
    assert aligned == rough


@pytest.mark.parametrize("norm", TOTALS)
def test_a_narrow_lead_counts(norm):
    class NumberAligner(EuclideanAligner):
        @staticmethod
        def _distance(item1, item2, /):
            return abs(item1 - item2)

        @classmethod
        def _squared_distance(cls, item1, item2, /):
            return (item1 - item2) ** 2

    # Apart by 5.05 and 5 at offset 0, by 5 and 4.95 at offset 1
    assert NumberAligner(norm=norm)._best_offset([0, 10], [5.05, 5]) == 1


def test_an_own_norm_sees_every_offset():
    seen = []

    def own(items1, items2, offset):
        seen.append(offset)
        return abs(offset - 5)

    rough = OUTLINES["rough"]
    _, aligned = AngularAligner(norm=own).align(rough, rough, AlignmentContext())
    assert seen == list(range(N))
    assert aligned == rough[5:] + rough[:5]


@pytest.mark.parametrize("aligner", [AngularAligner, EuclideanAligner])
@pytest.mark.parametrize(
    "norm, error", [("l3", ValueError), (3, TypeError), (lambda a, b: 0, TypeError)]
)
def test_refuses_a_norm_it_does_not_know(aligner, norm, error):
    with pytest.raises(error):
        aligner(norm=norm)
