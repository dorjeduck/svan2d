"""Tests for svan2d.converter module."""

from unittest.mock import MagicMock

import pytest

from svan2d.converter.converter_type import ConverterType
from svan2d.converter.svg_converter import SVGConverter


@pytest.fixture
def mock_scene():
    """Create a mock VScene."""
    scene = MagicMock()
    scene.width = 800
    scene.height = 600
    scene.to_svg.return_value = "<svg></svg>"
    return scene


@pytest.mark.unit
class TestConverterType:
    """Tests for ConverterType enum."""

    def test_playwright_http_value(self):
        assert ConverterType.PLAYWRIGHT_HTTP == "playwright_http"

    def test_playwright_value(self):
        assert ConverterType.PLAYWRIGHT == "playwright"

    def test_cairosvg_value(self):
        assert ConverterType.CAIROSVG == "cairosvg"

    def test_inkscape_value(self):
        assert ConverterType.INKSCAPE == "inkscape"

    def test_imagemagick_value(self):
        assert ConverterType.IMAGEMAGICK == "imagemagick"

    def test_is_string_enum(self):
        # ConverterType should be usable as a string
        assert str(ConverterType.PLAYWRIGHT) == "playwright"

    def test_all_types_exist(self):
        types = list(ConverterType)
        assert len(types) >= 4


@pytest.mark.unit
def test_the_svg_is_scaled_to_fit(mock_scene):
    """The smaller of the two scales, so nothing is cut off."""

    class TestConverter(SVGConverter):
        formats = frozenset({"png"})

        def _render(self, svg, path, format, width, height):
            pass

    TestConverter().convert(mock_scene, "a.png", 0.0, ["png"], 400, 400)

    mock_scene.to_svg.assert_called_once()
    call_kwargs = mock_scene.to_svg.call_args[1]
    # For 800x600 scene -> 400x400 target, scale should be 0.5 (min of 0.5, 0.667)
    assert call_kwargs["render_scale"] == pytest.approx(0.5)


@pytest.mark.unit
def test_playwright_wraps_the_svg_in_html():
    pytest.importorskip("playwright")
    from svan2d.converter.playwright_svg_converter import PlaywrightSvgConverter

    html = PlaywrightSvgConverter().svg_html("<svg>test</svg>")
    assert "<!DOCTYPE html>" in html
    assert "<svg>test</svg>" in html
    assert "text-rendering: geometricPrecision" in html


@pytest.mark.unit
class TestConcreteConverters:
    """Tests for concrete converter implementations."""

    def test_cairosvg_converter_exists(self):
        """CairoSvgConverter should be importable."""
        pytest.importorskip("cairosvg")
        from svan2d.converter.cairo_svg_converter import CairoSvgConverter
        assert CairoSvgConverter is not None

    def test_inkscape_converter_exists(self):
        """InkscapeSvgConverter should be importable."""
        from svan2d.converter.inkscape_svg_converter import InkscapeSvgConverter
        assert InkscapeSvgConverter is not None

    def test_playwright_converter_exists(self):
        """PlaywrightSvgConverter should be importable."""
        pytest.importorskip("playwright")
        from svan2d.converter.playwright_svg_converter import PlaywrightSvgConverter
        assert PlaywrightSvgConverter is not None

    def test_playwright_http_converter_exists(self):
        """PlaywrightHttpSvgConverter should be importable."""
        pytest.importorskip("requests")
        from svan2d.converter.playwright_http_svg_converter import (
            PlaywrightHttpSvgConverter,
        )
        assert PlaywrightHttpSvgConverter is not None
