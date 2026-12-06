import csv
import json
import os
import re

import netpulse as n
import pytest

PERSIAN = re.compile("[\u0600-\u06FF]")


def read(path, encoding="utf-8-sig"):
    with open(path, encoding=encoding) as f:
        return f.read()


def test_roundtrip(home):
    s = n.Store(True)
    s.add(1000, 500)
    s.add_apps({"chrome.exe": (800, 100), "python.exe": (200, 400)})
    s.save(force=True)
    s2 = n.Store(True)
    today = s2.summary().today
    assert today == (1000, 500)
    assert s2.app_totals(1) == {"chrome.exe": [800, 100], "python.exe": [200, 400]}


def test_json_files_are_valid_and_one_entry_per_line(home):
    s = n.Store(True)
    for _ in range(3):
        s.add(10, 5)
    s.add_apps({"a.exe": (1, 2)})
    s.save(force=True)
    for name in ("usage.json", "apps.json"):
        text = read(home / name)
        json.loads(text)
        assert text.startswith("{\n") and text.endswith("}\n")
    s.add_session(dict(start=1, end=2, secs=1, rx=1, tx=1))
    json.loads(read(home / "sessions.json"))


@pytest.mark.parametrize("fname,content", [("usage.json", '{"broken": '), ("apps.json", "[1, 2, 3]"),
                                           ("sessions.json", '{"not": "a list"}')])
def test_damaged_files_are_set_aside_not_overwritten(home, fname, content):
    home.mkdir(parents=True)
    (home / fname).write_text(content, encoding="utf-8")
    s = n.Store(True)
    assert s.err and fname in s.err
    assert not (home / fname).exists()
    assert any(p.name.startswith(fname + ".corrupt-") for p in home.iterdir())
    assert (home / [p.name for p in home.iterdir() if ".corrupt-" in p.name][0]).read_text(encoding="utf-8") == content


@pytest.mark.parametrize("apps_shape", ["list", "dict"])
def test_purge_of_bogus_system_idle(home, apps_shape):
    home.mkdir(parents=True)
    (home / "apps.json").write_text(json.dumps({"2026-01-01": {"System Idle": [5, 5], "chrome.exe": [1, 1]}}),
                                    encoding="utf-8")
    apps = [["System Idle", 1, 1], ["chrome.exe", 2, 2]] if apps_shape == "list" else \
        [{"name": "System Idle"}, {"name": "chrome.exe"}]
    (home / "sessions.json").write_text(json.dumps([dict(start=1, end=2, secs=1, rx=1, tx=1, apps=apps)]), encoding="utf-8")
    s = n.Store(True)
    assert "System Idle" not in s.apps["2026-01-01"] and "chrome.exe" in s.apps["2026-01-01"]
    assert len(s.sessions[0]["apps"]) == 1


def test_readme_is_english_and_refreshed(home):
    home.mkdir(parents=True)
    (home / "README.txt").write_text("old \u0641\u0627\u0631\u0633\u06cc readme", encoding="utf-8")
    n.Store(True)
    text = read(home / "README.txt")
    assert text == n.Store.README and not PERSIAN.search(text)


def test_export_csv(home):
    s = n.Store(True)
    s.add(3 * 1048576, 1048576)
    s.add_apps({"chrome.exe": (3 * 1048576, 1048576)})
    paths = s.export_csv()
    assert [os.path.basename(p) for p in paths] == ["daily-usage.csv", "app-usage.csv"]
    with open(paths[0], encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    assert rows[0] == ["date", "down_MB", "up_MB", "total_MB"] and rows[1][1:] == ["3.00", "1.00", "4.00"]
    with open(paths[1], encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    assert rows[1][1] == "chrome.exe" and rows[1][5] == "100.0"
    assert open(paths[0], "rb").read().startswith(b"\xef\xbb\xbf")


def test_prune_keeps_newest(home):
    s = n.Store(True)
    d = home / "snapshots"
    d.mkdir()
    for i in range(55):
        (d / ("snapshot-%04d.json" % i)).write_text("{}")
    s.prune()
    left = sorted(os.listdir(d))
    assert len(left) == 40 and left[0] == "snapshot-0015.json" and left[-1] == "snapshot-0054.json"


def test_session_record_and_report(demo, snap):
    rec = n.session_record(snap)
    assert rec["secs"] == int(snap.elapsed) and rec["duration"] and rec["down"] and rec["apps"]
    assert rec["apps"][0]["name"] == "chrome.exe" and 0 < rec["apps"][0]["share_pct"] <= 100
    json.dumps(rec)
    path = demo.store.write_session_report(snap)
    text = read(path)
    for section in ("NETPULSE session report", "TRAFFIC", "TOP APPS", "TOP DESTINATIONS", "NOTES"):
        assert section in text
    assert "chrome.exe" in text and not PERSIAN.search(text)


def test_disabled_store_writes_nothing(snap):
    s = n.Store(False)
    s.add(1, 1)
    s.add_apps({"a.exe": (1, 1)})
    s.save(force=True)
    s.add_session(dict(start=1, end=2, secs=1, rx=1, tx=1))
    assert s.export_csv() == [] and s.write_session_report(snap) is None
    assert not os.path.exists(os.path.join(s.dir, "usage.json"))


def test_pip_installed_copy_keeps_data_out_of_site_packages(monkeypatch, tmp_path):
    monkeypatch.delenv("NETPULSE_HOME", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setattr(n, "__file__", os.path.join(str(tmp_path), "venv", "site-packages", "netpulse.py"))
    assert n.Store._pick_dir() == os.path.join(str(tmp_path), ".netpulse")


def test_netpulse_home_overrides_everything(monkeypatch, tmp_path):
    monkeypatch.setenv("NETPULSE_HOME", str(tmp_path / "custom"))
    assert n.Store._pick_dir() == str(tmp_path / "custom") and (tmp_path / "custom").is_dir()
