import netpulse as n
import pytest


@pytest.mark.parametrize("value,expected", [
    (0, "0 B"), (1023, "1023 B"), (1024, "1.00 KB"), (1536, "1.50 KB"), (10 * 1024, "10.0 KB"),
    (5 * 1024 ** 3, "5.00 GB"), (150 * 1024 ** 2, "150.0 MB"),
])
def test_fmt_bytes(value, expected):
    assert n.fmt_bytes(value) == expected


def test_fmt_rate_bytes_and_bits():
    assert n.fmt_rate(1024 * 1024) == "1.00 MB/s"
    assert n.fmt_rate(125_000, bits=True) == "1.00 Mbps"
    assert n.fmt_rate(0) == "0 B/s"
    assert n.fmt_rate(None) == "—"


@pytest.mark.parametrize("sec,expected", [(0, "00:00:00"), (61, "00:01:01"), (3661, "01:01:01"), (90061, "1d 01:01:01"),
                                          (-5, "00:00:00")])
def test_fmt_dur(sec, expected):
    assert n.fmt_dur(sec) == expected


@pytest.mark.parametrize("sec,expected", [(0, "now"), (4, "now"), (30, "30s ago"), (300, "5m ago"), (7200, "2h ago"),
                                          (172800, "2d ago")])
def test_fmt_ago(sec, expected):
    assert n.fmt_ago(sec) == expected


def test_clip_and_fmt_ms():
    assert n.clip("abcdef", 4) == "abc…"
    assert n.clip("abc", 10) == "abc"
    assert n.fmt_ms(None) == "—"
    assert n.fmt_ms(3.14159) == "3.1"
    assert n.fmt_ms(42.6) == "43"


@pytest.mark.parametrize("host,expected", [
    ("cdn-12.fbcdn.net", "fbcdn.net"), ("a.b.example.co.uk", "example.co.uk"), ("www.example.com.", "example.com"),
    ("203.0.113.5", "203.0.113.5"), ("localhost", "localhost"),
])
def test_domain_of(host, expected):
    assert n.domain_of(host) == expected


def test_network_helpers():
    assert n.prefix_len("255.255.255.0") == "24"
    assert n.prefix_len("garbage") == ""
    assert n.is_private_ip("192.168.1.1") and n.is_private_ip("10.0.0.5") and n.is_private_ip("fe80::1")
    assert not n.is_private_ip("1.1.1.1")
    assert n.is_local_ip("127.0.0.1") and not n.is_local_ip("192.168.1.1")
    assert n.service_name(443) == "HTTPS" and n.service_name(22) == "SSH"


@pytest.mark.parametrize("name,kind", [
    ("Wi-Fi", "Wi-Fi"), ("wlan0", "Wi-Fi"), ("Ethernet", "Ethernet"), ("enp3s0", "Ethernet"),
    ("vEthernet (WSL)", "Virtual"), ("docker0", "Virtual"), ("Loopback Pseudo-Interface 1", "Loopback"), ("lo", "Loopback"),
    ("WireGuard Tunnel", "VPN"), ("Bluetooth Network Connection", "Bluetooth"),
])
def test_iface_kind(name, kind):
    assert n.iface_kind(name) == kind


def test_lerp_hex():
    assert n.lerp_hex("#000000", "#ffffff", 0.0) == "#000000"
    assert n.lerp_hex("#000000", "#ffffff", 1.0) == "#ffffff"
    assert n.lerp_hex("#000000", "#ffffff", 2.0) == "#ffffff"


def test_area_rows_shape_and_content():
    rows = n.area_rows([0, 5, 10], width=5, height=3, vmax=10)
    assert len(rows) == 3 and all(len(r) == 5 for r in rows)
    assert rows[-1][-1] == "█" and rows[0][-1] == "█"
    assert rows[0][0] == " "
    assert set(n.area_rows([0, 0], 4, 2, 10)[0]) == {" "}


def test_sparklines():
    t = n.lat_spark([10, None, 20, 30], width=6)
    assert len(t.plain) == 6 and "×" in t.plain
    assert len(n.rate_spark([1, 2, 3], width=8, color="red").plain) == 8
