from __future__ import annotations

from svan2d.config import ConfigKey
from svan2d.converter.http_svg_converter import HttpSvgConverter

# Per-process render timing log, populated from X-Render-* response headers.
# Profilers can read this to surface server-side breakdown.
RENDER_TIMINGS: list[dict] = []


class ResvgHttpSvgConverter(HttpSvgConverter):
    """SVGConverter using a long-running resvg HTTP render server. PNG only."""

    formats = frozenset({"png"})

    server_name = "resvg"
    host_key = ConfigKey.RESVG_SERVER_HOST
    port_key = ConfigKey.RESVG_SERVER_PORT
    auto_start_key = ConfigKey.RESVG_SERVER_AUTO_START
    default_port = 4100
    startup_seconds = 2
    render_timings = RENDER_TIMINGS
