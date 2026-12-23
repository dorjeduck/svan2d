from __future__ import annotations

import time
from typing import TYPE_CHECKING

import requests

from svan2d.config import ConfigKey, get_config
from svan2d.converter.svg_converter import SVGConverter
from svan2d.core.logger import get_logger

if TYPE_CHECKING:
    from svan2d.vscene.base_vscene import BaseVScene

logger = get_logger()

# Per-process render timing log. Populated on every successful HTTP render with
# the X-Render-* timing headers returned by the server. Profilers can read this
# after a run to surface server-side breakdown without going through the logger
# (which may be silenced in JSON-output modes).
RENDER_TIMINGS: list[dict] = []


class PlaywrightHttpSvgConverter(SVGConverter):
    """
    SVGConverter implementation using an external HTTP Playwright render server.
    Connects to localhost:4000 by default.
    Supports PNG and PDF with correct width/height to maintain orientation.

    Can optionally auto-start the server if not running (configurable via
    playwright_server.auto_start in config).
    """

    def __init__(
        self,
        host: str = "localhost",
        port: int = 4000,
        auto_start: bool | None = None,
    ):
        super().__init__()
        config = get_config()
        self.host = host or config.get(ConfigKey.PLAYWRIGHT_SERVER_HOST, "localhost")
        self.port = port or config.get(ConfigKey.PLAYWRIGHT_SERVER_PORT, 4000)
        self.base_url = f"http://{self.host}:{self.port}/render"

        # Auto-start preference: explicit param > config > False (default)
        if auto_start is None:
            self.auto_start = config.get(ConfigKey.PLAYWRIGHT_SERVER_AUTO_START, False)
        else:
            self.auto_start = auto_start

        self._server_checked = False  # Track if we've checked/started server

    def _convert(
        self,
        scene: BaseVScene,
        output: dict,
        frame_time: float | None = 0.0,
        formats: list | None = ["png", "pdf"],
        png_width_px: int | None = None,
        png_height_px: int | None = None,
        pdf_inch_width: float | None = None,
        pdf_inch_height: float | None = None,
        webp_quality: int | None = None,
        jpg_quality: int | None = None,
    ) -> dict:
        if formats is None:
            formats = ["png", "pdf"]
        if "webp" in formats:
            return {
                "success": False,
                "error": "PlaywrightHttpSvgConverter does not support WebP; use the Skia converter.",
            }
        if "jpg" in formats:
            return {
                "success": False,
                "error": "PlaywrightHttpSvgConverter does not support JPEG; use the Skia converter.",
            }
        if frame_time is None:
            frame_time = 0.0
        ret = {"success": False}

        try:
            t0_total = time.time()

            # --- PNG export ---
            if "png" in formats:
                width_px, height_px = self._infer_dimensions(
                    scene, png_width_px, png_height_px
                )
                svg_content = self._get_write_scaled_svg_content(
                    scene, frame_time, width_px, height_px
                )
                ok = self._render(
                    svg_content,
                    output["png"],
                    "png",
                    width=width_px,
                    height=height_px,
                )
                if ok:
                    ret["png"] = output["png"]

            # --- PDF export ---
            if "pdf" in formats and pdf_inch_width and pdf_inch_height:
                width_px = int(pdf_inch_width * 96)
                height_px = int(pdf_inch_height * 96)
                width_px, height_px = self._infer_dimensions(scene, width_px, height_px)
                svg_content = self._get_write_scaled_svg_content(
                    scene, frame_time, width_px, height_px
                )
                ok = self._render(
                    svg_content,
                    output["pdf"],
                    "pdf",
                    width=width_px,
                    height=height_px,
                )
                if ok:
                    ret["pdf"] = output["pdf"]
            ret["success"] = True

            elapsed_total = time.time() - t0_total
            logger.debug(f"Total PlaywrightHttpSvgConverter time: {elapsed_total:.4f}s")
            return ret

        except Exception as e:
            logger.error(f"PlaywrightHttpSvgConverter error: {e}")
            return {"success": False, "error": str(e)}

    def _ensure_server_running(self):
        """Ensure the render server is running, auto-starting if configured

        Raises:
            RuntimeError: If server is not running and auto-start is disabled or fails
        """
        if self._server_checked:
            return  # Already checked/started this session

        # Check if server is responding
        health_url = f"http://{self.host}:{self.port}/health"
        try:
            resp = requests.get(health_url, timeout=2)
            if resp.status_code == 200:
                logger.debug("Playwright server is already running")
                self._server_checked = True
                return
        except requests.exceptions.RequestException:
            # Server not responding
            pass

        # Server not running - try auto-start if enabled
        if not self.auto_start:
            raise RuntimeError(
                f"Playwright render server is not running at {self.host}:{self.port}. "
                f"Start it with 'svan2d playwright-server start' or enable auto_start in config."
            )

        # Attempt auto-start
        logger.info("Auto-starting Playwright render server...")
        try:
            from svan2d.server.playwright.process_manager import ProcessManager

            manager = ProcessManager(host=self.host, port=self.port)
            if not manager.is_running():
                manager.start()
                # Wait a bit for server to be ready
                time.sleep(3)

                # Verify it's responding
                resp = requests.get(health_url, timeout=5)
                if resp.status_code != 200:
                    raise RuntimeError(
                        "Server started but not responding to health check"
                    )

                logger.info("Playwright server auto-started successfully")
                self._server_checked = True
            else:
                self._server_checked = True

        except Exception as e:
            raise RuntimeError(f"Failed to auto-start Playwright server: {e}")

    def _render(
        self,
        svg_content: str,
        output_path: str,
        type_: str,
        width: int | None = None,
        height: int | None = None,
    ):
        """
        Send SVG to the HTTP render server and save the output.

        Automatically ensures server is running before attempting render.
        """
        # Ensure server is running (auto-start if configured)
        self._ensure_server_running()

        max_retries = 3
        timeout = 120  # seconds

        for attempt in range(max_retries):
            t0 = time.time()
            try:
                payload: dict[str, str | int] = {"svg": svg_content, "type": type_}
                if width is not None and height is not None:
                    payload.update({"width": width, "height": height})

                resp = requests.post(
                    self.base_url,
                    json=payload,
                    timeout=timeout,
                )
                resp.raise_for_status()

                with open(output_path, "wb") as f:
                    f.write(resp.content)

                elapsed = time.time() - t0
                server_timings = {
                    k[len("X-Render-") : -len("-Ms")]: v
                    for k, v in resp.headers.items()
                    if k.lower().startswith("x-render-")
                    and k.lower().endswith("-ms")
                }
                payload_kb = resp.headers.get("X-Render-Payload-Kb")
                if server_timings:
                    RENDER_TIMINGS.append(
                        {
                            "type": type_,
                            "client_ms": elapsed * 1000,
                            "payload_kb": float(payload_kb) if payload_kb else None,
                            "server": {k: float(v) for k, v in server_timings.items()},
                        }
                    )
                    parts = " ".join(f"{k}={v}ms" for k, v in server_timings.items())
                    logger.debug(
                        f"{type_.upper()} {output_path} client={elapsed*1000:.1f}ms "
                        f"payload={payload_kb}KB server[{parts}]"
                    )
                else:
                    logger.debug(
                        f"{type_.upper()} saved to {output_path} in {elapsed:.4f}s"
                    )
                return True

            except requests.exceptions.ConnectionError as e:
                logger.error(f"Cannot connect to Playwright server at {self.base_url}: {e}")
                logger.error(
                    "Ensure the server is running with 'svan2d playwright-server start'"
                )
                return False
            except (requests.exceptions.Timeout, requests.exceptions.ReadTimeout) as e:
                if attempt < max_retries - 1:
                    logger.warning(f"Render timeout (attempt {attempt + 1}/{max_retries}), retrying...")
                    time.sleep(1)  # Brief pause before retry
                    continue
                logger.error(f"Render failed after {max_retries} attempts: {e}")
                return False
            except Exception as e:
                if attempt < max_retries - 1:
                    logger.warning(f"Render error (attempt {attempt + 1}/{max_retries}): {e}, retrying...")
                    time.sleep(1)
                    continue
                logger.error(f"Render failed for {type_}: {e}")
                return False

        return False

    def _convert_to_png(self, *args, **kwargs) -> dict:
        return {}

    def _convert_to_pdf(self, *args, **kwargs) -> dict:
        return {}

    def _convert_to_webp(self, *args, **kwargs) -> dict:
        return {
            "success": False,
            "error": "PlaywrightHttpSvgConverter does not support WebP; use the Skia converter.",
        }

    def render_svg_to_png(
        self,
        svg_content: str,
        output_path: str,
        width: int,
        height: int,
    ) -> bool:
        """Render SVG content directly to PNG via HTTP server."""
        return self._render(svg_content, output_path, "png", width, height)
