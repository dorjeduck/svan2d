"""Physics is optional, and says what it needs where it is missing."""

import importlib
import sys

import pytest


@pytest.mark.unit
def test_it_says_what_to_install(monkeypatch):
    for name in [n for n in sys.modules if n.startswith("svan2d.physics")]:
        monkeypatch.delitem(sys.modules, name)
    monkeypatch.setitem(sys.modules, "pymunk", None)  # As if it weren't installed
    with pytest.raises(ImportError, match=r'pip install "svan2d\[physics\]"'):
        importlib.import_module("svan2d.physics")


@pytest.mark.unit
def test_the_rest_of_svan2d_does_without():
    import subprocess

    code = "import sys, svan2d, svan2d.font, svan2d.vscene; print('pymunk' in sys.modules)"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert out.stdout.strip() == "False", out.stderr
