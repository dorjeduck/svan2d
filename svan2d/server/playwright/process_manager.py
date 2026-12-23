"""Process manager for the Playwright render server daemon"""

from __future__ import annotations

from pathlib import Path

from svan2d.server.process_manager import ServerProcessManager


class ProcessManager(ServerProcessManager):
    """Manages the Playwright render server as a background daemon process"""

    name = "playwright"
    title = "Playwright"
    default_port = 4000

    def __init__(
        self,
        pid_file: Path | None = None,
        log_file: Path | None = None,
        host: str = "localhost",
        port: int | None = None,
        max_pages: int = 4,
    ):
        """Initialize process manager

        Args:
            max_pages: Maximum browser pages in pool (default: 4)
            The others are those of ServerProcessManager.
        """
        super().__init__(pid_file, log_file, host, port)
        self.max_pages = max_pages

    def _environment(self) -> dict[str, str]:
        return {
            **super()._environment(),
            "SVAN2D_PLAYWRIGHT_MAX_PAGES": str(self.max_pages),
        }
