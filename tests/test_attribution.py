import time
from collections import Counter

import netpulse as n
import pytest


@pytest.fixture
def mon(home):
    m = n.Monitor(1.0, 300, False, None, n.Store(True))
    m.ifaces = {"eth0": dict(name="eth0", kind="Ethernet", up=True, v4=[("10.0.0.2", "255.255.255.0")], v6=[], mac="",
                             speed=0, mtu=1500, duplex="")}
    m.primary = "eth0"
    return m


def move(mon, rx, tx):
    mon.sess["eth0"][0] += rx
    mon.sess["eth0"][1] += tx


def row(pid, name, delta, conns=2, socks=None, rem=None):
    return dict(pid=pid, name=name, conns=conns, socks=socks or conns, delta=delta, rem=Counter(rem or {"198.51.100.1": conns}))


def test_first_call_only_records_a_baseline(mon):
    assert mon._attribute([row(1, "a.exe", 100)], time.monotonic()) == {}
    assert mon.app_usage == {}


def test_totals_are_conserved_and_proportional(mon):
    mon._attribute([], time.monotonic() - 2)
    move(mon, 10_000_000, 2_000_000)
    rows = [row(1, "chrome.exe", 800_000, rem={"1.1.1.1": 6, "2.2.2.2": 4}), row(2, "chrome.exe", 100_000),
            row(3, "spotify.exe", 100_000)]
    rates = mon._attribute(rows, time.monotonic())
    u = mon.app_usage
    assert sum(a["rx"] + a["tx"] for a in u.values()) == pytest.approx(12_000_000)
    assert u["chrome.exe"]["rx"] + u["chrome.exe"]["tx"] == pytest.approx(0.9 * 12_000_000)
    assert u["spotify.exe"]["rx"] == pytest.approx(1_000_000)
    assert sum(v[0] + v[1] for v in mon.dest_usage.values()) == pytest.approx(12_000_000)
    assert set(rates) == {1, 2, 3} and rates[1] > rates[2]


def test_falls_back_to_socket_counts_without_io_info(mon):
    mon._attribute([], time.monotonic() - 1)
    move(mon, 900, 0)
    mon._attribute([row(1, "a.exe", None, socks=3), row(2, "b.exe", None, socks=6)], time.monotonic())
    assert mon.app_usage["a.exe"]["rx"] == pytest.approx(300) and mon.app_usage["b.exe"]["rx"] == pytest.approx(600)


def test_unconnected_udp_apps_can_receive_a_share_without_destinations(mon):
    mon._attribute([], time.monotonic() - 1)
    move(mon, 1000, 0)
    mon._attribute([row(1, "quic.exe", 500, conns=0, socks=1, rem={})], time.monotonic())
    assert mon.app_usage["quic.exe"]["rx"] == pytest.approx(1000) and mon.dest_usage == {}


def test_traffic_without_any_candidate_is_reported_as_unattributed(mon):
    mon._attribute([], time.monotonic() - 1)
    move(mon, 4096, 1024)
    mon._attribute([], time.monotonic())
    assert mon.app_usage["(unattributed)"]["rx"] == 4096


def test_no_traffic_changes_nothing_and_reset_rebaselines(mon):
    mon._attribute([], time.monotonic() - 1)
    assert mon._attribute([row(1, "a.exe", 10)], time.monotonic()) == {}
    move(mon, 100, 0)
    mon.reset_session()
    assert mon.app_usage == {} and mon._attribute([row(1, "a.exe", 10)], time.monotonic()) == {}


def test_usage_is_persisted_per_day(mon):
    mon._attribute([], time.monotonic() - 1)
    move(mon, 1000, 0)
    mon._attribute([row(1, "a.exe", 10)], time.monotonic())
    assert mon.store.app_totals(1)["a.exe"] == [1000, 0]
