"""A render session draws an element again only when it looks different, and
wherever a run of frames goes through, the session goes with it."""

import gc
import weakref
from dataclasses import replace

import pytest

from svan2d.converter.svg_converter import SVGConverter
from svan2d.core.color import Color
from svan2d.core.point2d import Point2D
from svan2d.primitive.effect.filter.gaussian_blur import GaussianBlurFilter
from svan2d.primitive.renderer.circle import CircleRenderer
from svan2d.primitive.state.circle import CircleState
from svan2d.transition.scene import Fade
from svan2d.velement import VElement, VElementGroup
from svan2d.velement.velement_group import VElementGroupState
from svan2d.vscene import (
    RenderSession,
    VScene,
    VSceneComposite,
    VSceneExporter,
    VSceneSequence,
)

A = CircleState(pos=Point2D(-40, 0), radius=10, fill_color=Color("red"))
B = replace(A, pos=Point2D(40, 0))

SETTLED = [0.5, 0.6, 0.7, 0.8]


class CountingRenderer(CircleRenderer):
    def __init__(self):
        self.count = 0

    def render(self, state, drawing=None):
        self.count += 1
        return super().render(state, drawing=drawing)


@pytest.fixture
def renderer():
    return CountingRenderer()


@pytest.fixture
def held(renderer):
    """Moves until 0.4, then stands still to the end."""
    return (
        VElement()
        .renderer(renderer)
        .keystate(A, at=0.0)
        .keystate(B, at=0.4)
        .keystate(B, at=1.0)
    )


def _scene(*elements):
    return VScene(width=200, height=200).add_elements(list(elements))


def _run(scene, times, session):
    return [scene.to_svg(frame_time=t, log=False, session=session) for t in times]


class TestWhatIsKept:
    def test_a_settled_element_is_drawn_once(self, held, renderer):
        _run(_scene(held), SETTLED, RenderSession())
        assert renderer.count == 1

    def test_without_a_session_every_frame_stands_alone(self, held, renderer):
        _run(_scene(held), SETTLED, None)
        assert renderer.count == len(SETTLED)

    def test_two_sessions_share_nothing(self, held, renderer):
        scene = _scene(held)
        _run(scene, SETTLED, RenderSession())
        _run(scene, SETTLED, RenderSession())
        assert renderer.count == 2

    def test_a_moving_element_is_drawn_every_time(self, held, renderer):
        _run(_scene(held), [0.1, 0.2, 0.3], RenderSession())
        assert renderer.count == 3

    def test_going_back_before_it_settled(self, held):
        scene, session = _scene(held), RenderSession()
        alone = _run(scene, [0.8, 0.1, 0.9], None)
        assert _run(scene, [0.8, 0.1, 0.9], session) == alone

    def test_a_pause_between_moves_is_drawn_once(self, renderer):
        """Equal states are drawn once, also where the element will move again."""
        waits = (
            VElement()
            .renderer(renderer)
            .keystate(A, at=0.0)
            .keystate(A, at=0.8)
            .keystate(B, at=1.0)
        )
        _run(_scene(waits), [0.1, 0.2, 0.3], RenderSession())
        assert renderer.count == 1

    def test_a_render_with_defs_belongs_to_its_own_frame(self, renderer):
        blurred = replace(A, filter=GaussianBlurFilter(std_deviation=2))
        _run(
            _scene(VElement(state=blurred).renderer(renderer)), SETTLED, RenderSession()
        )
        assert renderer.count == len(SETTLED)

    def test_a_group_settles_with_its_last_child(self, held, renderer):
        still = VElementGroupState()
        group = VElementGroup(elements=[held]).keystates([still, still])
        _run(_scene(group), [0.1, 0.2, *SETTLED], RenderSession())
        assert renderer.count == 3

    def test_a_session_does_not_keep_elements_alive(self):
        session = RenderSession()
        element = VElement(state=A)
        _run(_scene(element), SETTLED, session)
        gone = weakref.ref(element)
        del element
        gc.collect()
        assert gone() is None


class TestWhereItGoes:
    def test_sequence(self, held, renderer):
        """Through the scene and the transition out of it, in one session."""
        sequence = (
            VSceneSequence()
            .scene(_scene(held), duration=1)
            .transition(Fade(duration=0.4))
            .scene(_scene(VElement(state=A)), duration=1)
        )
        times = [i / 40 for i in range(41)]
        first_settled = next(
            t for t in times if sequence._frame_at(t).time >= 0.4
        )
        _run(sequence, [t for t in times if t >= first_settled], RenderSession())
        assert renderer.count == 1

    def test_composite(self, held, renderer):
        composite = VSceneComposite([_scene(held), _scene(VElement(state=A))])
        _run(composite, SETTLED, RenderSession())
        assert renderer.count == 1

    @pytest.mark.parametrize("as_scene", [False, True])
    def test_pause_overlay(self, held, renderer, as_scene):
        overlay = _scene(held) if as_scene else held
        scene = _scene(VElement(state=A)).add_pause(
            at=0.5, fraction=0.5, overlay=overlay
        )
        _, windows = scene._resolve_pause_easing()
        start, end = windows[0]
        times = [start + (end - start) * local for local in SETTLED]
        _run(scene, times, RenderSession())
        assert renderer.count == 1


class _SvgOnly(SVGConverter):
    """Goes through the SVG as every converter does, and writes no picture."""

    def _convert_to_png(
        self, scene, output_file, frame_time=0.0, width_px=None, height_px=None
    ):
        assert frame_time is not None
        assert width_px is not None and height_px is not None
        self._get_write_scaled_svg_content(scene, frame_time, width_px, height_px)
        open(output_file, "w").close()
        return {"success": True, "output": output_file}

    def _convert_to_pdf(self, *args, **kwargs):
        raise NotImplementedError

    def _convert_to_webp(self, *args, **kwargs):
        raise NotImplementedError


class TestWhoStartsOne:
    @pytest.fixture
    def exporter(self, held, tmp_path, monkeypatch):
        monkeypatch.setattr(VSceneExporter, "_init_converter", lambda *_: _SvgOnly())
        return VSceneExporter(_scene(held), output_dir=str(tmp_path))

    @pytest.mark.parametrize("fmt", ["svg", "png"])
    def test_exported_frames(self, exporter, renderer, tmp_path, fmt):
        frames = exporter.to_frames(
            str(tmp_path / "f"), total_frames=11, format=fmt, time_range=(0.5, 1.0)
        )
        assert len(list(frames)) == 6
        assert renderer.count == 1

    def test_html(self, exporter, renderer):
        exporter._generate_animation_html(times=SETTLED, play_interval_ms=100)
        assert renderer.count == 1

    def test_generated_svg_frames(self, exporter, renderer):
        frames = exporter._generate_svg_frames(11, None, time_range=(0.5, 1.0))
        assert len(list(frames)) == 6
        assert renderer.count == 1

    @pytest.mark.parametrize("name", ["_render_grid", "_render_navigator"])
    def test_preview(self, held, renderer, name):
        pytest.importorskip("IPython")
        from svan2d.vscene.preview import PreviewRenderer

        getattr(PreviewRenderer(_scene(held)), name)(SETTLED, 100)
        assert renderer.count == 1
