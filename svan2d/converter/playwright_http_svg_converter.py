from __future__ import annotations

from svan2d.config import ConfigKey
from svan2d.converter.http_svg_converter import HttpSvgConverter

# Per-process render timing log. Populated on every successful HTTP render with
# the X-Render-* timing headers returned by the server. Profilers can read this
# after a run to surface server-side breakdown without going through the logger
# (which may be silenced in JSON-output modes).
RENDER_TIMINGS: list[dict] = []


class PlaywrightHttpSvgConverter(HttpSvgConverter):
    """
    SVGConverter implementation using an external HTTP Playwright render server.
    Connects to localhost:4000 unless configured or told otherwise.
    Supports PNG and PDF with correct width/height to maintain orientation.

    Can optionally auto-start the server if not running (configurable via
    playwright_server.auto_start in config).
    """

    formats = frozenset({"png", "pdf"})

    server_name = "playwright"
    host_key = ConfigKey.PLAYWRIGHT_SERVER_HOST
    port_key = ConfigKey.PLAYWRIGHT_SERVER_PORT
    auto_start_key = ConfigKey.PLAYWRIGHT_SERVER_AUTO_START
    default_port = 4000
    startup_seconds = 3
    render_timings = RENDER_TIMINGS
