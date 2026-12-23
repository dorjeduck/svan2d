"""Base class of the converters that leave the rendering to a server."""

from __future__ import annotations

import time
from importlib import import_module
from typing import ClassVar

import requests

from svan2d.config import ConfigKey, get_config
from svan2d.converter.converter import ConversionError
from svan2d.converter.svg_converter import SVGConverter
from svan2d.core.logger import get_logger

logger = get_logger()


class HttpSvgConverter(SVGConverter):
    """SVGConverter that sends the SVG to a render server and saves its answer.

    Host, port and whether to start a server that is not running come from the
    configuration, unless they are given.
    """

    parallel = True

    MAX_ATTEMPTS = 3
    TIMEOUT_SECONDS = 120

    # The server: its name, as in `svan2d <name>-server` and
    # `svan2d.server.<name>`, its settings, and how long it takes to start
    server_name: ClassVar[str]
    host_key: ClassVar[ConfigKey]
    port_key: ClassVar[ConfigKey]
    auto_start_key: ClassVar[ConfigKey]
    default_port: ClassVar[int]
    startup_seconds: ClassVar[float]

    # What the server reported on each render, for profilers
    render_timings: ClassVar[list[dict]]

    def __init__(
        self,
        host: str | None = None,
        port: int | None = None,
        auto_start: bool | None = None,
    ) -> None:
        config = get_config()
        self.host = host or config.get(self.host_key, "localhost")
        self.port = port or config.get(self.port_key, self.default_port)
        self.base_url = f"http://{self.host}:{self.port}/render"
        self.auto_start = (
            auto_start
            if auto_start is not None
            else config.get(self.auto_start_key, False)
        )
        self._server_checked = False  # Track if we've checked/started server

    def _render(self, svg: str, path: str, format: str, width: int, height: int) -> None:
        self._ensure_server_running()
        response, seconds = self._ask_server(
            {"svg": svg, "type": format, "width": width, "height": height}
        )
        with open(path, "wb") as f:
            f.write(response.content)
        self._note_timings(response, format, path, seconds)

    def _ask_server(self, payload: dict) -> tuple[requests.Response, float]:
        """The server's answer and how long it took; tries again if it fails,
        unless there is no server."""
        attempt = 1
        while True:
            started = time.time()
            try:
                response = requests.post(
                    self.base_url, json=payload, timeout=self.TIMEOUT_SECONDS
                )
                response.raise_for_status()
                return response, time.time() - started
            except requests.exceptions.ConnectionError as e:
                raise ConversionError(
                    f"Cannot connect to the {self.server_name} server at "
                    f"{self.base_url}: {e}"
                ) from e
            except requests.exceptions.RequestException as e:
                if attempt == self.MAX_ATTEMPTS:
                    raise ConversionError(
                        f"The {self.server_name} server failed {attempt} times: {e}"
                    ) from e
                logger.warning(
                    f"Render error (attempt {attempt}/{self.MAX_ATTEMPTS}): {e}, "
                    "retrying..."
                )
                time.sleep(1)
                attempt += 1

    def _note_timings(
        self, response: requests.Response, format: str, path: str, seconds: float
    ) -> None:
        """Keep the X-Render-* timings the server sends along."""
        server = {
            k[len("X-Render-") : -len("-Ms")]: float(v)
            for k, v in response.headers.items()
            if k.lower().startswith("x-render-") and k.lower().endswith("-ms")
        }
        if not server:
            logger.debug(f"{format.upper()} saved to {path} in {seconds:.4f}s")
            return
        payload_kb = response.headers.get("X-Render-Payload-Kb")
        self.render_timings.append(
            {
                "type": format,
                "client_ms": seconds * 1000,
                "payload_kb": float(payload_kb) if payload_kb else None,
                "server": server,
            }
        )
        parts = " ".join(f"{k}={v}ms" for k, v in server.items())
        logger.debug(
            f"{format.upper()} {path} client={seconds * 1000:.1f}ms "
            f"payload={payload_kb}KB server[{parts}]"
        )

    def _ensure_server_running(self) -> None:
        """Check once that the server answers, starting it if that is wanted."""
        if self._server_checked:
            return
        if not self._server_answers(timeout=2):
            if not self.auto_start:
                raise ConversionError(
                    f"The {self.server_name} render server is not running at "
                    f"{self.host}:{self.port}. Start it with "
                    f"'svan2d {self.server_name}-server start' or enable auto_start "
                    "in config."
                )
            self._start_server()
        self._server_checked = True

    def _server_answers(self, timeout: float) -> bool:
        try:
            url = f"http://{self.host}:{self.port}/health"
            return requests.get(url, timeout=timeout).status_code == 200
        except requests.exceptions.RequestException:
            return False

    def _start_server(self) -> None:
        logger.info(f"Auto-starting the {self.server_name} render server...")
        module = import_module(f"svan2d.server.{self.server_name}.process_manager")
        manager = module.ProcessManager(host=self.host, port=self.port)
        if manager.is_running():
            return
        manager.start()
        time.sleep(self.startup_seconds)
        if not self._server_answers(timeout=5):
            raise ConversionError(
                f"The {self.server_name} server was started but doesn't answer"
            )
        logger.info(f"The {self.server_name} server was auto-started")
