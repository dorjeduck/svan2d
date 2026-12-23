"""What every converter promises: the files that were asked for, or an error."""

import re
import shutil
import zlib
from importlib import import_module
from pathlib import Path

import pytest
from PIL import Image

from svan2d.config import ConfigKey
from svan2d.converter.converter import ConversionError, Converter, PixelConverter
from svan2d.converter.converter_type import ConverterType
from svan2d.converter.size import page_size, pixel_size
from svan2d.converter.svg_converter import SVGConverter
from svan2d.core.color import Color
from svan2d.primitive.state.circle import CircleState
from svan2d.velement import VElement
from svan2d.vscene import VScene, VSceneExporter


def _scene(width=200, height=100):
    return VScene(width=width, height=height, background=Color("#203040")).add_element(
        VElement().keystate(CircleState(radius=10), at=0).keystate(
            CircleState(radius=30), at=1
        )
    )


class _Pictures(Converter):
    """Writes plain pictures and remembers what it was asked for."""

    formats = frozenset({"png", "pdf"})

    def __init__(self):
        self.asked = []

    def _write_picture(self, scene, path, format, frame_time, width, height, quality):
        self.asked.append((Path(path).name, format, frame_time, width, height))
        Image.new("RGB", (width, height)).save(path)

    def _write_pdf(self, scene, path, frame_time, inch_width, inch_height):
        self.asked.append((Path(path).name, "pdf", frame_time, inch_width, inch_height))
        Path(path).write_text("pdf")


def _names(folder):
    return sorted(p.name for p in folder.iterdir())


# ---------------------------------------------------------------------------
# Sizes
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize(
    "scene, given, size",
    [
        ((800, 600), (None, None), (800, 600)),
        ((800, 600), (400, None), (400, 300)),
        ((800, 600), (None, 300), (400, 300)),
        ((800, 600), (1000, 500), (1000, 500)),
        # A video needs even sides
        ((201, 101), (None, None), (202, 102)),
        ((200, 100), (301, None), (302, 150)),
    ],
)
def test_pixel_size(scene, given, size):
    assert pixel_size(_scene(*scene), *given) == size


@pytest.mark.unit
@pytest.mark.parametrize(
    "given, size",
    [
        ((None, None), (8.0, 4.0)),  # 96 scene units to the inch
        ((6, None), (6, 3)),
        ((None, 6), (12, 6)),
        ((8.27, 11.69), (8.27, 11.69)),
    ],
)
def test_page_size(given, size):
    assert page_size(_scene(768, 384), *given) == pytest.approx(size)


# ---------------------------------------------------------------------------
# convert()
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_convert_returns_the_files_it_wrote(tmp_path):
    converter = _Pictures()
    files = converter.convert(
        _scene(), str(tmp_path / "a.png"), 0.5, ["png", "pdf"], png_width_px=400
    )
    assert files == {"png": str(tmp_path / "a.png"), "pdf": str(tmp_path / "a.pdf")}
    assert _names(tmp_path) == ["a.pdf", "a.png"]
    assert converter.asked[0] == ("a.png", "png", 0.5, 400, 200)
    assert converter.asked[1][:3] == ("a.pdf", "pdf", 0.5)


@pytest.mark.unit
@pytest.mark.parametrize(
    "name, formats",
    [("a.png", ["png"]), ("a.PDF", ["pdf"]), ("a", ["png", "pdf"])],
)
def test_formats_follow_the_extension(tmp_path, name, formats):
    assert list(_Pictures().convert(_scene(), str(tmp_path / name))) == formats


@pytest.mark.unit
def test_a_format_it_does_not_write_is_refused_before_anything_is_written(tmp_path):
    with pytest.raises(ConversionError, match="_Pictures.*WebP.*Skia"):
        _Pictures().convert(_scene(), str(tmp_path / "a.png"), 0.0, ["png", "webp"])
    assert _names(tmp_path) == []


@pytest.mark.unit
@pytest.mark.parametrize("formats", [["png_thumb"], ["png", "png_thumb"]])
def test_a_thumbnail_needs_no_png_beside_it(tmp_path, formats):
    wanted = list(formats)
    files = _Pictures().convert(
        _scene(), str(tmp_path / "a.png"), 0.0, formats, png_thumb_width_px=50
    )
    assert formats == wanted  # the caller's list is the caller's
    assert set(files) == set(wanted)
    assert _names(tmp_path) == sorted(Path(f).name for f in files.values())
    with Image.open(files["png_thumb"]) as thumbnail:
        assert thumbnail.size == (50, 25)


# ---------------------------------------------------------------------------
# The converters there are
# ---------------------------------------------------------------------------

FORMATS = {
    ConverterType.CAIROSVG: {"png", "pdf"},
    ConverterType.INKSCAPE: {"png", "pdf"},
    ConverterType.IMAGEMAGICK: {"png", "pdf"},
    ConverterType.PLAYWRIGHT: {"png", "pdf"},
    ConverterType.PLAYWRIGHT_HTTP: {"png", "pdf"},
    ConverterType.RESVG: {"png"},
    ConverterType.RESVG_HTTP: {"png"},
    ConverterType.SKIA: {"png", "webp", "jpg"},
}


def _converter_class(kind):
    module, name = VSceneExporter.CONVERTER_MODULES[kind]
    try:
        return getattr(import_module(f"svan2d.converter.{module}"), name)
    except (ImportError, OSError) as e:
        pytest.skip(f"{kind} is not installed: {e}")


@pytest.mark.unit
@pytest.mark.parametrize("kind", list(ConverterType))
def test_each_converter_says_what_it_writes(kind):
    converter_class = _converter_class(kind)
    assert issubclass(converter_class, Converter)
    assert converter_class.formats == FORMATS[kind]


@pytest.mark.unit
def test_skia_draws_pixels_and_needs_no_svg():
    skia = _converter_class(ConverterType.SKIA)
    assert issubclass(skia, PixelConverter)
    assert not issubclass(skia, SVGConverter)


@pytest.mark.unit
def test_a_jpg_needs_a_quality(tmp_path):
    skia = _converter_class(ConverterType.SKIA)()
    with pytest.raises(ConversionError, match="JPEG needs a quality"):
        skia.convert(_scene(), str(tmp_path / "a.jpg"))
    assert _names(tmp_path) == []
    assert skia.convert(_scene(), str(tmp_path / "a.jpg"), jpg_quality=80)


class _Svg(SVGConverter):
    formats = frozenset({"png", "pdf"})
    broken = False

    def _render(self, svg, path, format, width, height):
        if self.broken:
            raise OSError("no such tool")
        self.rendered = (svg, format, width, height)


@pytest.mark.unit
def test_svg_converter_renders_the_scaled_svg(tmp_path):
    converter = _Svg()
    converter.convert(
        _scene(), str(tmp_path / "a.png"), 1.0, ["png"], png_width_px=400, png_height_px=400
    )
    svg, *asked = converter.rendered
    assert asked == ["png", 400, 400]
    assert 'width="400"' in svg and 'height="400"' in svg

    converter.convert(_scene(), str(tmp_path / "a.pdf"), 1.0, ["pdf"], pdf_inch_width=8.27)
    assert converter.rendered[1:] == ("pdf", 794, 397)


@pytest.mark.unit
def test_whatever_goes_wrong_in_an_svg_converter_is_a_conversion_error(tmp_path):
    converter = _Svg()
    converter.broken = True
    with pytest.raises(ConversionError, match="_Svg.*no such tool"):
        converter.convert(_scene(), str(tmp_path / "a.png"))
    with pytest.raises(ConversionError, match="no such tool"):
        converter.render_svg_to_png("<svg/>", str(tmp_path / "a.png"), 10, 10)


def _page_inches(path):
    data = Path(path).read_bytes()
    for stream in re.findall(rb"stream\r?\n(.*?)endstream", data, re.S):
        try:
            data += zlib.decompress(stream)
        except zlib.error:
            pass
    box = re.search(rb"MediaBox\s*\[([^\]]*)\]", data)
    assert box is not None
    return [float(x) / 72 for x in box.group(1).split()[2:]]


def _installed(kind):
    if kind is ConverterType.IMAGEMAGICK and shutil.which("convert") is None:
        pytest.skip("needs ImageMagick")
    if kind is ConverterType.PLAYWRIGHT:
        playwright = pytest.importorskip("playwright.sync_api")
        with playwright.sync_playwright() as p:
            if not Path(p.chromium.executable_path).exists():
                pytest.skip("needs Playwright's Chromium")
    return _converter_class(kind)


@pytest.mark.integration
@pytest.mark.parametrize(
    "kind",
    [ConverterType.CAIROSVG, ConverterType.IMAGEMAGICK, ConverterType.PLAYWRIGHT],
)
@pytest.mark.parametrize(
    "given, inches",
    [
        (dict(pdf_inch_width=8.27, pdf_inch_height=11.69), (8.27, 11.69)),
        (dict(pdf_inch_width=5), (5, 2.5)),
        ({}, (200 / 96, 100 / 96)),
    ],
)
def test_a_pdf_page_has_the_size_that_was_asked_for(tmp_path, kind, given, inches):
    converter = _installed(kind)()
    files = converter.convert(_scene(), str(tmp_path / "a.pdf"), 0.0, ["pdf"], **given)
    assert _page_inches(files["pdf"]) == pytest.approx(inches, abs=0.02)


# ---------------------------------------------------------------------------
# Converters with a server
# ---------------------------------------------------------------------------

HTTP = [ConverterType.PLAYWRIGHT_HTTP, ConverterType.RESVG_HTTP]


class _Response:
    headers: dict = {}
    content = b"picture"
    status_code = 200

    def __init__(self, error=None):
        self.error = error

    def raise_for_status(self):
        if self.error:
            raise self.error


def _http_converter(kind, monkeypatch, post):
    pytest.importorskip("requests")
    import svan2d.converter.http_svg_converter as http

    monkeypatch.setattr(http.requests, "get", lambda *a, **k: _Response())
    monkeypatch.setattr(http.requests, "post", post)
    monkeypatch.setattr(http.time, "sleep", lambda seconds: None)
    return _converter_class(kind)()


@pytest.mark.unit
@pytest.mark.parametrize("kind", HTTP)
def test_a_server_converter_writes_what_the_server_sends(kind, monkeypatch, tmp_path):
    asked = []

    def post(url, json, timeout):
        asked.append((url, json["type"], json["width"], json["height"]))
        return _Response()

    converter = _http_converter(kind, monkeypatch, post)
    files = converter.convert(_scene(), str(tmp_path / "a.png"))
    assert Path(files["png"]).read_bytes() == b"picture"
    assert asked == [(converter.base_url, "png", 200, 100)]


@pytest.mark.unit
@pytest.mark.parametrize("kind", HTTP)
@pytest.mark.parametrize("failure, attempts", [("gone", 1), ("slow", 3), ("error", 3)])
def test_a_server_that_fails_is_an_error(kind, failure, attempts, monkeypatch, tmp_path):
    requests = pytest.importorskip("requests")
    tried = []

    def post(*args, **kwargs):
        tried.append(1)
        if failure == "gone":
            raise requests.exceptions.ConnectionError("gone")
        if failure == "slow":
            raise requests.exceptions.ReadTimeout("slow")
        return _Response(requests.exceptions.HTTPError("error"))

    exporter = VSceneExporter(_scene(), output_dir=str(tmp_path), converter=kind)
    exporter.converter = _http_converter(kind, monkeypatch, post)

    result = exporter.export("a.png")
    assert not result.success and failure in (result.error or "")
    assert result.files == {}
    assert len(tried) == attempts
    with pytest.raises(RuntimeError, match=f"Frame 0.*{failure}"):
        list(exporter.to_frames(str(tmp_path / "f"), total_frames=2, format="png"))


@pytest.mark.unit
@pytest.mark.parametrize("kind", HTTP)
def test_the_configured_server_is_used(kind, monkeypatch):
    pytest.importorskip("requests")
    import svan2d.converter.http_svg_converter as http

    values = {
        ConfigKey.PLAYWRIGHT_SERVER_HOST: "pictures",
        ConfigKey.PLAYWRIGHT_SERVER_PORT: 4555,
        ConfigKey.RESVG_SERVER_HOST: "pictures",
        ConfigKey.RESVG_SERVER_PORT: 4555,
    }
    monkeypatch.setattr(http, "get_config", lambda: values)
    converter_class = _converter_class(kind)
    assert converter_class().base_url == "http://pictures:4555/render"
    assert converter_class(host="here", port=1).base_url == "http://here:1/render"


# ---------------------------------------------------------------------------
# The exporter with them
# ---------------------------------------------------------------------------


@pytest.fixture
def exporter(tmp_path):
    pytest.importorskip("resvg_py")
    return VSceneExporter(
        _scene(201, 101), output_dir=str(tmp_path), converter=ConverterType.RESVG
    )


@pytest.mark.integration
def test_the_result_lists_files_and_nothing_else(exporter, tmp_path):
    result = exporter.export("a.svg", formats=["svg", "png", "png_thumb"])
    assert result.success
    assert {k: Path(v).name for k, v in result.files.items()} == {
        "svg": "a.svg",
        "png": "a.png",
        "png_thumb": "a.thumb.png",
    }


@pytest.mark.integration
@pytest.mark.parametrize("size", [{}, {"png_height_px": 60}, {"png_width_px": 91}])
def test_parallel_workers_write_the_same_pictures(exporter, tmp_path, size):
    pictures = []
    for workers in (0, 3):
        folder = tmp_path / f"w{workers}"
        list(
            exporter.to_frames(
                str(folder), total_frames=3, format="png", parallel_workers=workers, **size
            )
        )
        pictures.append([p.read_bytes() for p in sorted(folder.iterdir())])
    assert len(pictures[0]) == 3
    assert pictures[0] == pictures[1]
