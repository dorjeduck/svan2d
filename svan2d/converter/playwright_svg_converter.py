from __future__ import annotations

from typing import TYPE_CHECKING, Any

from playwright.sync_api import BrowserContext, Page, sync_playwright

from svan2d.converter.svg_converter import SVGConverter

if TYPE_CHECKING:
    from svan2d.vscene.base_vscene import BaseVScene


class PlaywrightSvgConverter(SVGConverter):
    """SVGConverter implementation using Playwright for conversions."""

    formats = frozenset({"png", "pdf"})

    def __init__(self) -> None:
        self._context: BrowserContext | None = None

    def convert(self, *args: Any, **kwargs: Any) -> dict[str, str]:
        """Write all the formats of a frame in a single Chromium session."""
        with self._conversion_errors(), sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
            self._context = browser.new_context()
            try:
                return super().convert(*args, **kwargs)
            finally:
                self._context = None
                browser.close()

    def _page(self, svg: str, width: int, height: int) -> Page:
        assert self._context is not None
        page = self._context.new_page()
        page.set_viewport_size({"width": width, "height": height})
        page.set_content(self.svg_html(svg))
        page.wait_for_load_state("networkidle")
        return page

    def _render(self, svg: str, path: str, format: str, width: int, height: int) -> None:
        page = self._page(svg, width, height)
        page.screenshot(path=path, full_page=True)
        page.close()

    def _write_pdf(
        self,
        scene: BaseVScene,
        path: str,
        frame_time: float,
        inch_width: float,
        inch_height: float,
    ) -> None:
        # The page takes its size in inches, not in the pixels of the viewport
        width = round(inch_width * self.pdf_px_per_inch)
        height = round(inch_height * self.pdf_px_per_inch)
        page = self._page(
            self._scaled_svg(scene, frame_time, width, height), width, height
        )
        page.pdf(
            path=path,
            width=f"{inch_width}in",
            height=f"{inch_height}in",
            margin={"top": "0px", "bottom": "0px", "left": "0px", "right": "0px"},
            print_background=True,
        )
        page.close()

    def svg_html(self, svg_content):
        """
        Wrap SVG in HTML with optimized text rendering.
        """
        return f"""
        <!DOCTYPE html>
        <html>
        <head>
            <style>
                * {{ 
                    margin: 0; 
                    padding: 0; 
                    box-sizing: border-box;
                    -webkit-font-smoothing: antialiased;
                    -moz-osx-font-smoothing: grayscale;
                }}
                html, body {{ 
                    width: 100%; 
                    height: 100%; 
                    overflow: hidden;
                }}
                body {{ 
                    margin: 0; 
                    padding: 0; 
                    background: white; 
                }}
                svg {{ 
                    display: block;
                    width: 100%;
                    height: 100%;
                    shape-rendering: crispEdges;
                    text-rendering: geometricPrecision;
                }}
            </style>
        </head>
        <body>
            {svg_content}
        </body>
        </html>
        """
