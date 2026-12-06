import netpulse as n


def test_demo_snapshot_is_healthy(snap):
    assert snap.status[0] == "ONLINE"
    assert snap.diag[0].startswith("All good")
    score, label, *_ = n.quality(snap)
    assert 0 <= score <= 100 and label in ("Excellent", "Good")
    assert snap.pri["name"] == "Wi-Fi" and snap.app_map["chrome.exe"]["rx"] > 0


def test_internet_down_but_router_ok(demo):
    for t in demo.targets:
        if t.role == "net":
            t.hist.extend([None] * 5)
    s = demo.snapshot()
    assert s.status[0] == "OFFLINE" and "Router OK" in s.diag[0]


def test_router_unreachable(demo):
    for t in demo.targets:
        if t.role in ("net", "gw"):
            t.hist.extend([None] * 5)
    assert "Router unreachable" in demo.snapshot().diag[0]


def test_captive_portal_and_dns_diagnosis(demo):
    demo.conn_check = dict(state="captive", ms=None, at=0)
    assert "Captive portal" in demo.snapshot().diag[0]
    demo.conn_check = dict(state="ok", ms=10, at=0)
    for d in demo.dns.values():
        d["hist"].extend([None] * 3)
    assert "DNS" in demo.snapshot().diag[0]


def test_no_link_when_no_adapter_is_up(demo):
    for d in demo.ifaces.values():
        d["up"] = False
    assert demo.snapshot().status[0] == "NO LINK"


def test_virtual_adapters_are_excluded_from_totals_by_default(demo):
    names = {r["name"] for r in demo.snapshot().ifaces if r["included"]}
    assert names == {"Wi-Fi"}
    demo.show_virtual = True
    names = {r["name"] for r in demo.snapshot().ifaces if r["included"]}
    assert "vEthernet (WSL)" in names and "Loopback Pseudo-Interface 1" not in names


def test_events_and_debounce_helpers(demo):
    demo.event("crit", "boom")
    assert demo.bell_pending and demo.snapshot().events[0][2] == "boom"
    assert demo._iv(2.0, 9.0) == 2.0
    demo.eco = True
    assert demo._iv(2.0, 9.0) == 9.0 and demo.cur_interval() >= 2.0
