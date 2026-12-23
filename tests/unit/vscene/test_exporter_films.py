"""Films, GIFs and pages: the frames of a slice, with their thumbnails, or an error."""

import asyncio
import json
import shutil
import subprocess

import pytest
from PIL import Image

from svan2d.converter.converter_type import ConverterType
from svan2d.core.color import Color
from svan2d.primitive.state.circle import CircleState
from svan2d.velement import VElement
from svan2d.vscene import VScene, VSceneExporter
from svan2d.vscene.export.frames import FrameRange
from svan2d.vscene.export.gif import encode_gif
from svan2d.vscene.export.html import without_page

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")

HALF = (0.5, 1.0)


def _scene():
    return VScene(width=60, height=40, background=Color("#203040")).add_element(
        VElement()
        .keystate(CircleState(radius=3, fill_color=Color("#fff")), at=0)
        .keystate(CircleState(radius=18, fill_color=Color("#fff")), at=1)
    )


@pytest.fixture(params=["skia", "resvg"])
def exporter(request, tmp_path):
    """One that streams its frames into ffmpeg, and one that writes files."""
    pytest.importorskip({"skia": "skia", "resvg": "resvg_py"}[request.param])
    return VSceneExporter(
        _scene(), output_dir=str(tmp_path), converter=ConverterType(request.param)
    )


# ---------------------------------------------------------------------------
# FrameRange
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize(
    "total, time_range, times",
    [
        (1, (0.0, 1.0), [0.0]),
        (3, (0.0, 1.0), [0.0, 0.5, 1.0]),
        (5, (0.5, 1.0), [0.5, 0.75, 1.0]),
        (5, (0.2, 0.6), [0.25, 0.5]),
    ],
)
def test_frames_keep_the_times_they_have_in_the_whole_film(total, time_range, times):
    frames = FrameRange(total, time_range)
    assert list(frames.times) == times
    assert len(frames) == len(times)


@pytest.mark.unit
@pytest.mark.parametrize(
    "total, time_range, message",
    [
        (0, (0.0, 1.0), "total_frames"),
        (5, (0.7, 0.2), "rising pair"),
        (5, (-0.1, 0.2), "rising pair"),
        (5, (0.3, 0.4), "none of the 5 frames"),
    ],
)
def test_a_range_without_frames_is_an_error(total, time_range, message):
    with pytest.raises(ValueError, match=message):
        FrameRange(total, time_range)


@pytest.mark.unit
@pytest.mark.parametrize(
    "count, indices",
    [(0, []), (1, [3]), (2, [0, 5]), (3, [0, 2, 5]), (9, [0, 1, 2, 3, 4, 5])],
)
def test_thumbnails_are_spread_over_the_frames_there_are(count, indices):
    assert FrameRange(11, HALF).spread(count) == indices


# ---------------------------------------------------------------------------
# MP4
# ---------------------------------------------------------------------------


@needs_ffmpeg
@pytest.mark.integration
@pytest.mark.parametrize("workers", [0, 2])
@pytest.mark.parametrize("count", [1, 2, 3])
def test_a_slice_has_all_its_thumbnails(exporter, tmp_path, count, workers):
    exporter.to_mp4(
        "a", 11, 11, num_thumbnails=count, time_range=HALF, parallel_workers=workers
    )
    names = {1: [3], 2: [0, 5], 3: [0, 2, 5]}[count]
    written = sorted((tmp_path / "a_thumbnails").iterdir())
    assert [p.name for p in written] == [f"thumbnail_{i:04d}.png" for i in names]

    # They are the slice's own frames
    list(exporter.to_frames(str(tmp_path / "f"), total_frames=11, format="png", time_range=HALF))
    for i, thumbnail in zip(names, written):
        assert thumbnail.read_bytes() == (tmp_path / "f" / f"frame_{i:04d}.png").read_bytes()


@needs_ffmpeg
@pytest.mark.integration
@pytest.mark.parametrize("time_range", [(0.7, 0.2), (0.52, 0.53)])
def test_a_slice_without_frames_makes_no_film(exporter, tmp_path, time_range):
    with pytest.raises(ValueError, match="time_range"):
        exporter.to_mp4("a", total_frames=11, time_range=time_range)
    assert list(tmp_path.iterdir()) == []


@needs_ffmpeg
@pytest.mark.integration
@pytest.mark.parametrize("cleanup", [True, False])
def test_what_ffmpeg_says_is_in_the_error(exporter, cleanup):
    with pytest.raises(RuntimeError, match="(?s)Video encoding failed.*nocodec"):
        exporter.to_mp4(
            "a", total_frames=3, codec="nocodec", cleanup_intermediate_files=cleanup
        )


@needs_ffmpeg
@pytest.mark.integration
def test_a_frame_that_fails_ends_the_stream(exporter, tmp_path, monkeypatch):
    def fail(*args):
        raise ValueError("no picture today")

    name = "frame_pixels" if hasattr(exporter.converter, "frame_pixels") else "_render"
    monkeypatch.setattr(exporter.converter, name, fail)
    with pytest.raises((ValueError, RuntimeError), match="no picture today"):
        exporter.to_mp4("a", total_frames=3)


@needs_ffmpeg
@pytest.mark.integration
def test_progress_with_parallel_workers_counts_the_slice(tmp_path):
    pytest.importorskip("resvg_py")
    exporter = VSceneExporter(_scene(), str(tmp_path), ConverterType.RESVG)
    seen = []
    exporter.to_mp4(
        "a", 11, time_range=HALF, parallel_workers=2,
        progress_callback=lambda done, total: seen.append((done, total)),
    )
    assert {total for _, total in seen} == {6}
    assert seen[-1] == (6, 6)


# ---------------------------------------------------------------------------
# GIF
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_a_gif_of_a_slice(exporter, tmp_path):
    with Image.open(exporter.to_gif("a", 11, 10, time_range=HALF)) as gif:
        assert gif.n_frames == 6
        assert gif.info["duration"] == 100


@pytest.mark.integration
def test_a_long_gif_needs_few_open_files(tmp_path):
    resource = pytest.importorskip("resource")
    frames = []
    for i in range(120):
        frames.append(tmp_path / f"{i}.png")
        Image.new("RGB", (4, 4), (i, 0, 0)).save(frames[-1])
    limits = resource.getrlimit(resource.RLIMIT_NOFILE)
    resource.setrlimit(resource.RLIMIT_NOFILE, (100, limits[1]))
    try:
        encode_gif(frames, tmp_path / "a.gif", framerate=10)
    finally:
        resource.setrlimit(resource.RLIMIT_NOFILE, limits)
    with Image.open(tmp_path / "a.gif") as gif:
        assert gif.n_frames == 120


# ---------------------------------------------------------------------------
# HTML
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.parametrize("embeddable", [True, False])
def test_a_page_of_a_slice(exporter, embeddable):
    path = exporter.to_html(
        "a", 11, 10, interactive=False, embeddable=embeddable, time_range=HALF
    )
    html = open(path, encoding="utf-8").read()
    assert html.count("<svg") == 6
    assert "interval = 100;" in html
    assert ("<html" in html) is not embeddable


@pytest.mark.unit
def test_only_the_content_of_a_page_is_kept():
    page = (
        '<!DOCTYPE html><html lang="en"><head><title>t</title></head>'
        '<body class="b"><p>content</p></body></html>'
    )
    assert without_page(page) == "<p>content</p>"
    assert without_page("  <p>content</p>") == "  <p>content</p>"


@pytest.mark.unit
def test_a_page_is_not_put_inside_a_page(tmp_path, monkeypatch):
    # A display library may hand its content over as a whole page
    monkeypatch.setattr(VSceneExporter, "_init_converter", lambda *_: None)
    monkeypatch.setattr(
        "svan2d.vscene.vscene_exporter.playing_html",
        lambda *_: "<html><body><p>content</p></body></html>",
    )
    exporter = VSceneExporter(_scene(), output_dir=str(tmp_path))
    path = exporter.to_html("a", interactive=False, embeddable=True)
    assert open(path, encoding="utf-8").read() == "<p>content</p>"


# ---------------------------------------------------------------------------
# The dev server
# ---------------------------------------------------------------------------


@needs_ffmpeg
@pytest.mark.integration
def test_the_dev_server_makes_the_same_film_and_gif(tmp_path, monkeypatch):
    pytest.importorskip("resvg_py")
    pytest.importorskip("fastapi")
    from svan2d.converter.resvg_svg_converter import ResvgSvgConverter
    from svan2d.server.dev.export_job_manager import (
        ExportFormat,
        ExportJobManager,
        ExportStatus,
    )
    from svan2d.server.dev.export_service import ExportService

    monkeypatch.setattr(VSceneExporter, "_init_converter", lambda *_: ResvgSvgConverter())
    jobs = ExportJobManager(output_dir=tmp_path / "server")
    formats = [(name, jobs.create_job(ExportFormat(name)).job_id) for name in ("mp4", "gif")]
    asyncio.run(ExportService(jobs).run_batch_export(_scene(), formats, 6, 6, 120))
    done = [jobs.get_job(job_id) for _, job_id in formats]
    assert [job.status for job in done] == [ExportStatus.COMPLETE] * 2

    exporter = VSceneExporter(_scene(), output_dir=str(tmp_path))
    film = exporter.to_mp4("a", 6, 6, png_width_px=120)
    gif = exporter.to_gif("a", 6, 6, png_width_px=120)
    assert open(done[1].output_file, "rb").read() == open(gif, "rb").read()
    assert _stream(done[0].output_file) == _stream(film)
    assert _stream(film)["color_space"] == "bt709"


def _stream(video):
    shown = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(video)],
        capture_output=True, text=True, check=True,
    ).stdout
    (stream,) = json.loads(shown)["streams"]
    return stream
