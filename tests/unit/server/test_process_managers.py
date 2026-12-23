"""The render servers are started and recognised by the same code."""

import pytest

pytest.importorskip("psutil")

from svan2d.server import process_manager
from svan2d.server.process_manager import ServerProcessManager

APPS = {
    "playwright": "svan2d.server.playwright.render_server:app",
    "resvg": "svan2d.server.resvg.render_server:app",
}
PORTS = {"playwright": 4000, "resvg": 4100}


class _Process:
    """Stands for both the process started and what psutil says of it."""

    pid = 4711
    command: list = []

    def __init__(self, *args, **kwargs):
        pass

    def cmdline(self):
        return self.command


def _manager_class(name):
    import importlib

    pytest.importorskip("fastapi")
    if name == "playwright":
        pytest.importorskip("playwright")
    else:
        pytest.importorskip("resvg_py")
    module = importlib.import_module(f"svan2d.server.{name}.process_manager")
    return module.ProcessManager


@pytest.fixture
def started(monkeypatch):
    calls = []

    def popen(command, **kwargs):
        calls.append((command, kwargs["env"]))
        _Process.command = command
        return _Process()

    monkeypatch.setattr(process_manager.subprocess, "Popen", popen)
    monkeypatch.setattr(process_manager.psutil, "Process", _Process)
    monkeypatch.setattr(process_manager.time, "sleep", lambda seconds: None)
    return calls


@pytest.mark.unit
@pytest.mark.parametrize("name", APPS)
def test_start(name, started, tmp_path):
    manager_class = _manager_class(name)
    assert issubclass(manager_class, ServerProcessManager)
    manager = manager_class(pid_file=tmp_path / "pid", log_file=tmp_path / "log")
    assert not manager.is_running()
    assert manager.start()

    (command, env), = started
    assert command[1:4] == ["-m", "uvicorn", APPS[name]]
    assert command[command.index("--port") + 1] == str(PORTS[name])
    assert (tmp_path / "pid").read_text() == "4711"
    assert manager.is_running()
    assert not manager.start()  # it runs already


@pytest.mark.unit
def test_the_playwright_server_is_told_its_page_limit(started, tmp_path):
    _manager_class("playwright")(
        pid_file=tmp_path / "pid", log_file=tmp_path / "log", max_pages=7
    ).start()
    assert started[0][1]["SVAN2D_PLAYWRIGHT_MAX_PAGES"] == "7"


@pytest.mark.unit
@pytest.mark.parametrize("name", APPS)
def test_another_process_with_the_same_number_is_not_the_server(name, started, tmp_path):
    manager = _manager_class(name)(pid_file=tmp_path / "pid", log_file=tmp_path / "log")
    (tmp_path / "pid").write_text("4711")
    _Process.command = ["python", "something_else.py"]
    assert not manager.is_running()


@pytest.mark.unit
@pytest.mark.parametrize("name", APPS)
def test_default_files(name):
    manager = _manager_class(name)()
    assert manager.pid_file.name == f"{name}-server.pid"
    assert manager.log_file.name == f"{name}-server.log"
