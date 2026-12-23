"""An exporter uses the converter it was asked for, or says it doesn't know it."""

import shutil
import struct

import pytest

from svan2d.converter.converter_type import ConverterType
from svan2d.core.color import Color
from svan2d.vscene import VScene, VSceneExporter


def test_unknown_converter_is_an_error():
    with pytest.raises(ValueError, match="'skai'.*cairosvg.*skia"):
        VSceneExporter(VScene(), converter="skai")


def test_every_converter_on_the_list_exists():
    assert set(VSceneExporter.CONVERTER_MODULES) == set(ConverterType)


def test_a_converter_can_be_given_by_name():
    pytest.importorskip("resvg_py")
    exporter = VSceneExporter(VScene(), converter="resvg")
    assert type(exporter.converter).__name__ == "ResvgSvgConverter"


@pytest.mark.skipif(shutil.which("convert") is None, reason="needs ImageMagick")
def test_imagemagick_exports(tmp_path):
    scene = VScene(width=40, height=20, background=Color("#102030"))
    exporter = VSceneExporter(
        scene, output_dir=str(tmp_path), converter=ConverterType.IMAGEMAGICK
    )
    assert type(exporter.converter).__name__ == "ImageMagickSvgConverter"
    exporter.to_png("im.png", png_width_px=80)
    (written,) = tmp_path.glob("*.png")
    header = written.read_bytes()[:24]
    assert struct.unpack(">II", header[16:24]) == (80, 40)
