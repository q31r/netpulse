import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p in (ROOT, os.path.join(ROOT, "tests")):
    if p not in sys.path:
        sys.path.insert(0, p)


@pytest.fixture
def home(tmp_path, monkeypatch):
    d = tmp_path / "data"
    monkeypatch.setenv("NETPULSE_HOME", str(d))
    return d


@pytest.fixture
def demo(home):
    from demo_data import build_monitor
    mon, _ = build_monitor(home=str(home))
    return mon


@pytest.fixture
def snap(demo):
    return demo.snapshot()
