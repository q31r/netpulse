import http.server
import json
import os
import socket
import subprocess
import sys
import threading
import time

import netpulse as n
import pytest
from test_ui import render

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

WIN_ARP = """
Interface: 192.168.1.23 --- 0x5
  Internet Address      Physical Address      Type
  192.168.1.1           aa-bb-cc-00-00-01     dynamic
  192.168.1.12          b8-27-eb-12-34-56     dynamic
  192.168.1.255         ff-ff-ff-ff-ff-ff     static
  224.0.0.22            01-00-5e-00-00-16     static
  239.255.255.250       01-00-5e-7f-ff-fa     static
"""
MAC_ARP = """? (192.168.1.1) at aa:bb:cc:0:0:1 on en0 ifscope [ethernet]
? (192.168.1.40) at (incomplete) on en0 ifscope [ethernet]
? (192.168.1.31) at 3e:7a:51:9c:20:11 on en0 ifscope [ethernet]"""
LINUX_ARP = """IP address       HW type     Flags       HW address            Mask     Device
192.168.1.1      0x1         0x2         aa:bb:cc:00:00:01     *        wlan0
192.168.1.9      0x1         0x0         00:00:00:00:00:00     *        wlan0
192.168.1.20     0x1         0x2         3e:7a:51:9c:20:11     *        wlan0"""


def test_parse_arp_all_formats():
    assert n.parse_arp(WIN_ARP) == [("192.168.1.1", "AA:BB:CC:00:00:01"), ("192.168.1.12", "B8:27:EB:12:34:56")]
    assert n.parse_arp(MAC_ARP) == [("192.168.1.1", "AA:BB:CC:00:00:01"), ("192.168.1.31", "3E:7A:51:9C:20:11")]
    assert n.parse_arp(LINUX_ARP) == [("192.168.1.1", "AA:BB:CC:00:00:01"), ("192.168.1.20", "3E:7A:51:9C:20:11")]
    assert n.parse_arp("") == [] and n.parse_arp("garbage line\n") == []


def test_mac_info():
    assert n.mac_info("B8:27:EB:12:34:56") == ("Raspberry Pi", False)
    assert n.mac_info("3E:7A:51:9C:20:11") == (None, True)
    assert n.mac_info("AA:BB:CC:00:00:01")[1] is True and n.mac_info("00:15:5D:01:02:03")[0] == "Microsoft Hyper-V"


@pytest.mark.parametrize("ms,grade", [(0, "A+"), (4.9, "A+"), (5, "A"), (29, "A"), (30, "B"), (59, "B"), (60, "C"),
                                      (199, "C"), (200, "D"), (399, "D"), (400, "F"), (5000, "F"), (None, None)])
def test_bloat_grade(ms, grade):
    assert n.bloat_grade(ms) == grade


def test_mos_score_is_monotonic_and_bounded():
    good, bad = n.mos_score(15, 1, 0), n.mos_score(300, 40, 10)
    assert 4.2 <= good <= 4.5 and 1.0 <= bad < 3.0 and good > n.mos_score(120, 10, 1) > bad
    assert n.mos_score(5000, 500, 100) == 1.0


def test_median():
    assert n.median([3, 1, 2]) == 2 and n.median([4, 1, 3, 2]) == 2.5 and n.median([None, 5]) == 5 and n.median([]) is None


def test_health_summary_and_persistence(home):
    s = n.Store(True)
    s.add_health(990, 0, 20.0)
    s.add_health(10, 10, None)
    summary = s.summary()
    assert summary.avail30 == pytest.approx(99.0) and summary.mon30 == pytest.approx(1000)
    assert summary.lat30 == pytest.approx(20.0) and summary.down30 == pytest.approx(10)
    s.add_outage(time.time() - 90, time.time(), "OFFLINE")
    assert s.summary().outages30 == 1 and s.summary().outages[0]["secs"] in (89, 90)
    s.save(force=True)
    again = n.Store(True).summary()
    assert again.avail30 == pytest.approx(99.0) and len(again.outages) == 1 and again.outages30 == 1
    assert isinstance(json.load(open(home / "outages.json", encoding="utf-8")), list)


def test_daily_health_csv(home):
    s = n.Store(True)
    s.add_health(3600, 360, 25.0)
    names = [os.path.basename(p) for p in s.export_csv()]
    assert "daily-health.csv" in names
    lines = open(home / "daily-health.csv", encoding="utf-8-sig").read().splitlines()
    assert lines[0] == "date,monitored_hours,downtime_minutes,outages,availability_pct,avg_latency_ms"
    assert lines[1].split(",")[1:3] == ["1.00", "6.0"] and lines[1].split(",")[4] == "90.00"


def test_hours_bucket(home):
    s = n.Store(True)
    s.add(600, 400)
    assert sum(s.summary().hours7) == 1000 and len(s.summary().hours7) == 24
    s.save(force=True)
    assert sum(n.Store(True).summary().hours7) == 1000


def test_outage_is_recorded_by_the_alert_loop(demo):
    st = demo._alert_state()
    seeded = len(demo.store.outages)
    nets = [t for t in demo.targets if t.role == "net"]
    keep = {id(t): list(t.hist) for t in nets}

    def tick():
        demo._snap_cache = None
        demo._alert_tick(st)

    for _ in range(3):
        tick()
    assert st["status"] == "ONLINE"
    for _ in range(3):
        for t in nets:
            t.hist.extend([None] * 3)
        tick()
    assert st["status"] == "OFFLINE" and st["down_since"] is not None
    assert demo.snapshot().events[0][2] == "Internet is DOWN"
    for t in nets:
        t.hist.clear()
        t.hist.extend(keep[id(t)])
    for _ in range(3):
        tick()
    assert st["status"] == "ONLINE" and st["down_since"] is None
    assert len(demo.store.outages) == seeded + 1 and demo.store.outages[-1]["kind"] == "OFFLINE"
    assert demo.snapshot().events[0][2].startswith("Back online after ")
    assert demo.store.health[next(iter(demo.store.health))]["mon"] > 0


def test_speed_test_reports_bufferbloat_grade(demo, monkeypatch):
    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Length", "1" if "bytes=0" in self.path else "5000000")
            self.end_headers()
            try:
                self.wfile.write(b"0" if "bytes=0" in self.path else b"x" * 5000000)
            except OSError:
                pass

        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length", 0)))
            self.send_response(200)
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"ok")

    http_srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=http_srv.serve_forever, daemon=True).start()
    tcp = socket.socket()
    tcp.bind(("127.0.0.1", 0))
    tcp.listen(50)
    port = http_srv.server_address[1]
    for name, value in (("SPEED_LAT", "http://127.0.0.1:%d/__down?bytes=0" % port),
                        ("SPEED_DL", "http://127.0.0.1:%d/__down" % port), ("SPEED_UP", "http://127.0.0.1:%d/__up" % port),
                        ("SPEED_PING_HOST", "127.0.0.1"), ("SPEED_PING_PORT", tcp.getsockname()[1]),
                        ("SPEED_DL_SECONDS", 2.0), ("SPEED_UL_SECONDS", 2.0), ("SPEED_DL_CAP", 10 ** 12),
                        ("SPEED_UL_CAP", 10 ** 12)):
        monkeypatch.setattr(n, name, value)
    try:
        demo._speed_run()
    finally:
        http_srv.shutdown()
        tcp.close()
    sp = demo.snapshot().speed
    assert sp["state"] == "done" and sp["dl"] > 0 and sp["ul"] > 0
    r = sp["results"][0]
    assert r["grade"] in ("A+", "A", "B", "C", "D", "F") and r["idle"] is not None and r["load_dl"] is not None


def test_new_ui_elements(demo, snap):
    hist = render(demo, snap, n.P_HIST, 140, 44)
    for text in ("Availability", "recent outages", "usage by hour", "busiest", "Avail"):
        assert text in hist
    assert "bufferbloat" in render(demo, snap, n.P_DIAG, 140, 44)
    lan = render(demo, snap, n.P_IFACE, 140, 44)
    for text in ("Devices on this network", "router.lan", "this PC", "private MAC", "Raspberry Pi" if False else "homeserver.lan"):
        assert text in lan
    assert "MOS" in render(demo, snap, n.P_OVERVIEW, 140, 44)


def test_apps_filter(demo, snap):
    out = render(demo, snap, n.P_APPS, 140, 40, filter="chrome")
    assert "chrome.exe" in out and "Discord.exe" not in out and "filter: 'chrome'" in out
    ui = n.UI(False)
    ui.page = n.P_APPS
    n.handle_key("/", ui, demo, demo.store, snap)
    assert ui.filter_edit and ui.page == n.P_APPS


def test_opening_interfaces_page_refreshes_devices(demo, snap):
    ui = n.UI(False)
    n.handle_key("4", ui, demo, demo.store, snap)
    assert demo.lan_event.is_set()


def test_once_json_cli():
    env = dict(os.environ, NETPULSE_HOME=os.path.join(ROOT, ".pytest_cli_home"), PYTHONIOENCODING="utf-8")
    r = subprocess.run([sys.executable, os.path.join(ROOT, "netpulse.py"), "--once", "3", "--json", "--no-public-ip"],
                       capture_output=True, text=True, encoding="utf-8", timeout=90, env=env, stdin=subprocess.DEVNULL)
    data = json.loads(r.stdout)
    assert data["version"] == n.VERSION and data["status"] in ("ONLINE", "DEGRADED", "OFFLINE", "NO LINK", "STARTING")
    assert {"adapter", "latency", "rate_avg_bps", "diagnosis"} <= set(data)
    assert r.returncode == {"ONLINE": 0, "DEGRADED": 2}.get(data["status"], 1)
    assert not os.path.exists(os.path.join(ROOT, ".pytest_cli_home"))


def test_once_text_cli():
    r = subprocess.run([sys.executable, os.path.join(ROOT, "netpulse.py"), "--once", "3", "--no-public-ip"],
                       capture_output=True, text=True, encoding="utf-8", timeout=90, stdin=subprocess.DEVNULL,
                       env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    assert r.stdout.startswith("NETPULSE " + n.VERSION) and "Status" in r.stdout and "Adapter" in r.stdout


def test_once_data_matches_snapshot(snap):
    d = n.once_data(snap)
    assert d["status"] == "ONLINE" and d["adapter"] == "Wi-Fi" and d["ipv4"] == "192.168.1.23"
    assert d["quality"]["label"] in ("Excellent", "Good") and 4.0 <= d["quality"]["mos"] <= 4.5
    json.dumps(d)
