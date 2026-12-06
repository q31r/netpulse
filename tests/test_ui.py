import io
import re

import netpulse as n
import pytest
from rich.console import Console
from rich.screen import Screen
from rich.style import Style

SIZES = [(44, 9), (60, 18), (80, 25), (100, 22), (120, 30), (160, 45), (220, 60)]
COLOR_KEYS = ("C_DL", "C_UL", "C_ACC", "C_OK", "C_WARN", "C_BAD", "C_TXT", "C_DIM", "C_BORDER", "C_HI", "C_INV")


def render(mon, snap, page=0, w=120, h=30, **ui_attrs):
    ui = n.UI(False)
    ui.page = page
    for k, v in ui_attrs.items():
        setattr(ui, k, v)
    dash = n.Dashboard(ui, mon)
    dash.snap = snap
    console = Console(width=w, height=h, force_terminal=True, color_system=None, record=True, file=io.StringIO(),
                     legacy_windows=False)
    console.print(Screen(dash))
    return console.export_text()


@pytest.fixture(autouse=True)
def reset_theme():
    yield
    n.set_theme("ocean")


@pytest.mark.parametrize("w,h", SIZES)
@pytest.mark.parametrize("page", range(6))
def test_every_page_renders_at_every_size(demo, snap, page, w, h):
    out = render(demo, snap, page, w, h)
    assert "render error" not in out and "UI error" not in out
    assert all(len(line) <= w for line in out.split("\n"))


def test_too_small_window_message(demo, snap):
    assert "too small" in render(demo, snap, 0, 30, 6)


def test_page_content(demo, snap):
    assert "ONLINE" in render(demo, snap, n.P_OVERVIEW) and "Live traffic" in render(demo, snap, n.P_OVERVIEW)
    apps = render(demo, snap, n.P_APPS)
    assert "chrome.exe" in apps and "Top destinations" in apps
    assert "Active connections" in render(demo, snap, n.P_CONN)
    assert "Adapters" in render(demo, snap, n.P_IFACE)
    diag = render(demo, snap, n.P_DIAG)
    assert "Speed test" in diag and "DNS servers" in diag and "Traceroute" in diag
    assert "Daily usage" in render(demo, snap, n.P_HIST)
    assert "keys" in render(demo, snap, 0, help=True)


def test_apps_scopes_and_sorting(demo, snap):
    for scope in range(4):
        for sort in range(4):
            assert "chrome.exe" in render(demo, snap, n.P_APPS, 140, 40, scope=scope, app_sort=sort)


def test_connection_filter_and_listening_view(demo, snap):
    out = render(demo, snap, n.P_CONN, 140, 40, filter="discord")
    assert re.search(r"Discord\.exe\s+TCP", out) and not re.search(r"Spotify\.exe\s+TCP", out)
    assert "No connections match" in render(demo, snap, n.P_CONN, 140, 40, filter="zzz-nothing")
    assert "postgres.exe" in render(demo, snap, n.P_CONN, 140, 40, listen_view=True)


def test_all_themes_are_valid_and_render(demo, snap):
    assert len(n.THEMES) >= 20
    assert all(t in n.THEMES for t in ("ocean", "neon", "sunset", "forest", "mono"))
    for name in n.THEME_NAMES:
        n.set_theme(name)
        for key in COLOR_KEYS:
            Style.parse(getattr(n, key))
        for colour in (*n.DL_GRAD, *n.UL_GRAD):
            Style.parse(colour)
        out = render(demo, snap, 0)
        assert "render error" not in out


def test_keys(demo, snap):
    ui, store = n.UI(False), demo.store
    key = lambda k: n.handle_key(k, ui, demo, store, snap)
    assert key("q") is False
    for i in range(1, 7):
        key(str(i))
        assert ui.page == i - 1
    key("left")
    assert ui.page == 4
    key("right"); key("right")
    assert ui.page == 0
    key("u"); assert ui.bits is True
    key("p"); assert ui.paused is True
    key("h"); assert ui.help is True
    key("h"); assert ui.help is False
    key("m"); assert ui.page == n.P_APPS and ui.scope == 1
    key("o"); assert ui.app_sort == 1
    key("z"); assert demo.eco is True
    key("z"); assert demo.eco is False
    start = n.THEME
    key("c"); assert n.THEME != start
    key("C"); assert n.THEME == start


def test_filter_editing(demo, snap):
    ui = n.UI(False)
    key = lambda k: n.handle_key(k, ui, demo, demo.store, snap)
    key("/")
    assert ui.filter_edit and ui.page == n.P_CONN
    for ch in "Chrome":
        key(ch)
    assert ui.filter == "Chrome"
    key("\x08"); assert ui.filter == "Chrom"
    key("\r"); assert not ui.filter_edit and ui.filter == "Chrom"
    key("\x1b"); assert ui.filter == ""


def test_scroll_never_goes_negative_or_past_the_end(demo, snap):
    ui = n.UI(False)
    ui.page = n.P_CONN
    n.handle_key("up", ui, demo, demo.store, snap)
    assert ui.scroll == 0
    n.handle_key("end", ui, demo, demo.store, snap)
    render(demo, snap, n.P_CONN, 140, 20, scroll=ui.scroll)


def test_export_snapshot_is_valid_json(demo, snap):
    import json
    path = n.export_snapshot(snap, demo)
    data = json.load(open(path, encoding="utf-8"))
    assert data["status"] == "ONLINE" and data["app_usage_session"][0]["name"] == "chrome.exe"
    assert (demo.store.dir and __import__("os").path.exists(demo.store.path("daily-usage.csv")))


def test_english_only_policy():
    import os
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    pattern = re.compile("[\u0600-\u06FF]")
    offenders = []
    for base, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", ".pytest_cache", "log", ".ruff_cache", "dist", "scripts")]
        for f in files:
            if f.endswith((".py", ".md", ".yml", ".yaml", ".toml", ".txt", ".cfg", ".svg")):
                text = open(os.path.join(base, f), encoding="utf-8", errors="ignore").read()
                if pattern.search(text) or re.search(r"\\u06[0-9a-fA-F]{2}", text):
                    offenders.append(os.path.relpath(os.path.join(base, f), root))
    offenders = [o for o in offenders if not o.endswith(("test_store.py", "test_ui.py"))]
    assert offenders == []
