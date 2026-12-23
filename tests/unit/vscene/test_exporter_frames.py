"""to_frames writes every frame it reports, or stops."""

import pytest

from svan2d.converter.converter import ConversionError
from svan2d.converter.svg_converter import SVGConverter
from svan2d.primitive.state.circle import CircleState
from svan2d.velement import VElement
from svan2d.vscene import VScene, VSceneExporter


class _Converter:
    """Writes empty files; fails at the times given."""

    def __init__(self, failing=()):
        self.failing = failing

    def convert(self, scene, output_file, frame_time, formats, **kwargs):
        if frame_time in self.failing:
            raise ConversionError("no picture today")
        open(output_file, "w").close()
        return {formats[0]: output_file}


class _ParallelConverter(SVGConverter):
    """The same for SVG text that is made elsewhere; fails at frame 2."""

    formats = frozenset({"png"})
    parallel = True

    def __init__(self, fails=False):
        self.fails = fails

    def _render(self, svg, path, format, width, height):
        if self.fails and path.endswith("frame_0002.png"):
            raise OSError("no picture today")
        open(path, "w").close()


@pytest.fixture
def exporter(tmp_path, monkeypatch):
    monkeypatch.setattr(VSceneExporter, "_init_converter", lambda self, c: _Converter())
    scene = VScene(width=100, height=100).add_element(
        VElement(state=CircleState(radius=10))
    )
    return VSceneExporter(scene, output_dir=str(tmp_path))


def _names(folder):
    return sorted(p.name for p in folder.iterdir())


@pytest.mark.parametrize("fmt", ["svg", "png", "pdf"])
def test_every_frame_is_written(exporter, tmp_path, fmt):
    list(exporter.to_frames(str(tmp_path / "f"), total_frames=3, format=fmt))
    assert _names(tmp_path / "f") == [f"frame_000{i}.{fmt}" for i in range(3)]


@pytest.mark.parametrize("fmt", ["webp", "jpg", "png_thumb"])
def test_formats_without_frames_are_refused(exporter, tmp_path, fmt):
    with pytest.raises(ValueError, match=fmt):
        list(exporter.to_frames(str(tmp_path / "f"), total_frames=3, format=fmt))


@pytest.mark.parametrize("fmt", ["png", "pdf"])
def test_a_failed_frame_stops_the_export(exporter, tmp_path, fmt):
    exporter.converter = _Converter(failing=(0.5,))
    with pytest.raises(RuntimeError, match="(?s)Frame 2 .*no picture today"):
        list(exporter.to_frames(str(tmp_path / "f"), total_frames=5, format=fmt))


def test_a_failed_parallel_frame_stops_the_export(exporter, tmp_path):
    exporter.converter = _ParallelConverter(fails=True)
    with pytest.raises(RuntimeError, match="Frame 2 .*no picture today"):
        list(
            exporter.to_frames(
                str(tmp_path / "f"), total_frames=5, format="png", parallel_workers=2
            )
        )
    assert not (tmp_path / "f" / "_temp_svg").exists()


def test_parallel_frames_of_a_slice_all_come_back(exporter, tmp_path):
    exporter.converter = _ParallelConverter()
    frames = list(
        exporter.to_frames(
            str(tmp_path / "f"), total_frames=5, format="png", parallel_workers=2,
            time_range=(0.5, 1.0),
        )
    )
    assert frames == [(0, 0.5), (1, 0.75), (2, 1.0)]


def test_png_frames_keep_their_svgs_only_when_asked(exporter, tmp_path):
    list(
        exporter.to_frames(
            str(tmp_path / "f"), total_frames=2, format="png",
            cleanup_svg_after_png_conversion=False,
        )
    )
    assert _names(tmp_path / "f") == [
        "frame_0000.png", "frame_0000.svg", "frame_0001.png", "frame_0001.svg",
    ]


def test_png_frames_make_no_svg_of_their_own(exporter, tmp_path, monkeypatch):
    # The converter makes what it needs; another SVG would be made and thrown away
    def refuse(self, *args, **kwargs):
        raise AssertionError("to_svg called")

    monkeypatch.setattr(VScene, "to_svg", refuse)
    list(exporter.to_frames(str(tmp_path / "f"), total_frames=2, format="png"))
