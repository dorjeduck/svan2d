"""Process manager for the resvg render server daemon"""

from __future__ import annotations

from svan2d.server.process_manager import ServerProcessManager


class ProcessManager(ServerProcessManager):
    """Manages the resvg render server as a background daemon process"""

    name = "resvg"
    title = "resvg"
    default_port = 4100
