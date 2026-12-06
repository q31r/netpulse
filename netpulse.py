#!/usr/bin/env python3
"""NETPULSE - a live, full-screen network dashboard for the terminal.

Run `python netpulse.py` (or `python netpulse.py --help`). Press `h` inside the app for the list of keys.
Data is kept in ./log next to this file; set NETPULSE_HOME to use another folder.
"""
from __future__ import annotations

import argparse
import calendar
import csv
import io
import ipaddress
import json
import os
import queue
import random
import re
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from collections import Counter, defaultdict, deque
from datetime import date, datetime, timedelta
from types import SimpleNamespace

try:
    import psutil
    from rich import box
    from rich.console import Console
    from rich.layout import Layout
    from rich.live import Live
    from rich.panel import Panel
    from rich.table import Table
    from rich.text import Text
except ImportError as _e:
    print("\n  Missing dependency: %s\n  Fix it with:  pip install rich psutil\n" % _e.name)
    sys.exit(1)

APP, VERSION = "NETPULSE", "2.1.0"
IS_WIN = os.name == "nt"
UA = {"User-Agent": "netpulse/" + VERSION}

BASE_THEME = dict(C_OK="#80ed99", C_WARN="#ffd166", C_BAD="#ff6b6b", C_TXT="grey85", C_DIM="grey50",
                  C_BORDER="grey30", C_HI="white", C_INV="#111111")
C_OK, C_WARN, C_BAD = BASE_THEME["C_OK"], BASE_THEME["C_WARN"], BASE_THEME["C_BAD"]
C_TXT, C_DIM, C_BORDER, C_HI, C_INV = (BASE_THEME[k] for k in ("C_TXT", "C_DIM", "C_BORDER", "C_HI", "C_INV"))


def _mk(dl, ul, acc, **kw):
    t = dict(C_DL=dl, C_UL=ul, C_ACC=acc)
    t["DL_GRAD"] = kw.pop("DL_GRAD", (_darker(dl), dl))
    t["UL_GRAD"] = kw.pop("UL_GRAD", (_darker(ul), ul))
    t.update(kw)
    return t


def _darker(c, k=0.55):
    a = [int(c[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(int(x * k) for x in a)


THEMES = {
    "ocean":  dict(C_DL="#4cc9f0", C_UL="#c77dff", C_ACC="#7aa2f7", DL_GRAD=("#1b5e8a", "#4cc9f0"), UL_GRAD=("#6b3fa0", "#c77dff")),
    "neon":   dict(C_DL="#39ff14", C_UL="#ff2e97", C_ACC="#00e5ff", DL_GRAD=("#146b06", "#39ff14"), UL_GRAD=("#8a1a52", "#ff2e97")),
    "sunset": dict(C_DL="#ffb86c", C_UL="#ff5c8a", C_ACC="#f78c6c", DL_GRAD=("#8a5a22", "#ffb86c"), UL_GRAD=("#8a2a47", "#ff5c8a")),
    "forest": dict(C_DL="#95d5b2", C_UL="#e9c46a", C_ACC="#52b788", DL_GRAD=("#2d6a4f", "#95d5b2"), UL_GRAD=("#8a6d1f", "#e9c46a")),
    "mono":   dict(C_DL="#f0f0f0", C_UL="#9a9a9a", C_ACC="#d0d0d0", DL_GRAD=("#555555", "#f0f0f0"), UL_GRAD=("#3a3a3a", "#9a9a9a")),
    "aurora":    _mk("#7cffcb", "#c084fc", "#38bdf8"),
    "dracula":   _mk("#8be9fd", "#ff79c6", "#bd93f9", C_OK="#50fa7b", C_WARN="#f1fa8c", C_BAD="#ff5555",
                     C_TXT="#f8f8f2", C_DIM="#6272a4", C_BORDER="#44475a"),
    "nord":      _mk("#88c0d0", "#b48ead", "#81a1c1", C_OK="#a3be8c", C_WARN="#ebcb8b", C_BAD="#bf616a",
                     C_TXT="#d8dee9", C_DIM="#7b88a1", C_BORDER="#4c566a"),
    "gruvbox":   _mk("#8ec07c", "#fe8019", "#fabd2f", C_OK="#b8bb26", C_WARN="#fabd2f", C_BAD="#fb4934",
                     C_TXT="#ebdbb2", C_DIM="#928374", C_BORDER="#504945"),
    "solarized": _mk("#2aa198", "#d33682", "#268bd2", C_OK="#859900", C_WARN="#b58900", C_BAD="#dc322f",
                     C_TXT="#93a1a1", C_DIM="#657b83", C_BORDER="#586e75"),
    "cyberpunk": _mk("#00f0ff", "#ff2a6d", "#f9f002", C_OK="#05ffa1", C_WARN="#f9f002", C_BAD="#ff2a6d",
                     C_TXT="#d1f7ff", C_DIM="#7a6c9a", C_BORDER="#3b2f63"),
    "matrix":    _mk("#00ff41", "#00b32c", "#39ff14", C_OK="#00ff41", C_WARN="#c5e478", C_BAD="#ff4d4d",
                     C_TXT="#b6ffb6", C_DIM="#2f7d3a", C_BORDER="#14532d"),
    "rose":      _mk("#89dceb", "#f5c2e7", "#cba6f7", C_OK="#a6e3a1", C_WARN="#f9e2af", C_BAD="#f38ba8",
                     C_TXT="#cdd6f4", C_DIM="#7f849c", C_BORDER="#45475a"),
    "lava":      _mk("#ffd166", "#ff4d4d", "#ff8c42"),
    "ice":       _mk("#e0fbfc", "#98c1d9", "#7fc8f8"),
    "candy":     _mk("#a0e7e5", "#ffaebc", "#b4f8c8", C_WARN="#fbe7c6"),
    "midnight":  _mk("#9ecbff", "#ffb3d1", "#b8a1ff", C_BORDER="#2e3350", C_DIM="#6c7499"),
    "mint":      _mk("#b9fbc0", "#98f5e1", "#8eecf5"),
    "gold":      _mk("#ffe066", "#f4a261", "#e9c46a", C_TXT="#f1e9d2"),
    "contrast":  _mk("#00ffff", "#ffff00", "#ffffff", C_OK="#00ff00", C_WARN="#ffff00", C_BAD="#ff0000",
                     C_TXT="white", C_DIM="grey70", C_BORDER="grey50", C_HI="white"),
    "paper":     _mk("#0b6e99", "#8e44ad", "#2a5db0", DL_GRAD=("#9fd3ea", "#0b6e99"), UL_GRAD=("#d2b4de", "#8e44ad"),
                     C_OK="#1b873f", C_WARN="#b7791f", C_BAD="#c0392b", C_TXT="#222222", C_DIM="#6b6b6b",
                     C_BORDER="#b0b0b0", C_HI="#000000", C_INV="#ffffff"),
}
THEME_NAMES = list(THEMES)
THEME = "ocean"


def set_theme(name: str):
    global THEME
    if name in THEMES:
        THEME = name
        globals().update(BASE_THEME)
        globals().update(THEMES[name])


C_DL = C_UL = C_ACC = ""
DL_GRAD = UL_GRAD = ("#000000", "#ffffff")
set_theme("ocean")

SPARK = "▁▂▃▄▅▆▇█"
BLOCKS = " ▁▂▃▄▅▆▇█"
PAGES = ["Overview", "Apps", "Connections", "Interfaces", "Diagnostics", "History"]
PAGES_SHORT = ["Home", "Apps", "Conn", "Ifaces", "Diag", "Hist"]
P_OVERVIEW, P_APPS, P_CONN, P_IFACE, P_DIAG, P_HIST = range(6)
SORTS = ["activity", "process", "remote", "port", "state"]
APP_SORTS = ["total", "down", "up", "name"]
SCOPES = ["Session", "Today", "7 days", "30 days"]
SCOPE_DAYS = [0, 1, 7, 30]


def lerp_hex(c1: str, c2: str, t: float) -> str:
    t = max(0.0, min(1.0, t))
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def fmt_bytes(n: float) -> str:
    n = float(n)
    for u in ("B", "KB", "MB", "GB", "TB", "PB"):
        if n < 1024 or u == "PB":
            if u == "B":
                return "%d B" % n
            return ("%.2f %s" if n < 10 else "%.1f %s") % (n, u)
        n /= 1024.0
    return "0 B"


def fmt_rate(bps, bits: bool = False) -> str:
    if bps is None:
        return "—"
    if bits:
        v, units, base = bps * 8.0, ("bps", "Kbps", "Mbps", "Gbps", "Tbps"), 1000.0
    else:
        v, units, base = float(bps), ("B/s", "KB/s", "MB/s", "GB/s", "TB/s"), 1024.0
    i = 0
    while v >= base and i < len(units) - 1:
        v /= base
        i += 1
    if i == 0:
        return "%d %s" % (v, units[0])
    if v < 10:
        return "%.2f %s" % (v, units[i])
    if v < 100:
        return "%.1f %s" % (v, units[i])
    return "%.0f %s" % (v, units[i])


def fmt_dur(sec: float) -> str:
    sec = int(max(0, sec))
    d, r = divmod(sec, 86400)
    h, r = divmod(r, 3600)
    m, s = divmod(r, 60)
    return ("%dd " % d if d else "") + "%02d:%02d:%02d" % (h, m, s)


def fmt_int(n) -> str:
    try:
        return "{:,}".format(int(n))
    except Exception:
        return "-"


def fmt_ms(v) -> str:
    return "—" if v is None else ("%.0f" % v if v >= 10 else "%.1f" % v)


def fmt_ago(sec: float) -> str:
    sec = int(max(0, sec))
    if sec < 5:
        return "now"
    if sec < 60:
        return "%ds ago" % sec
    if sec < 3600:
        return "%dm ago" % (sec // 60)
    if sec < 86400:
        return "%dh ago" % (sec // 3600)
    return "%dd ago" % (sec // 86400)


def fmt_clock(ts) -> str:
    return datetime.fromtimestamp(ts).strftime("%H:%M:%S")


def clip(s, n: int) -> str:
    s = str(s)
    return s if len(s) <= n else s[: max(1, n - 1)] + "…"


def lat_color(ms) -> str:
    if ms is None or ms == "wait":
        return C_BAD if ms is None else C_DIM
    return C_OK if ms < 60 else C_WARN if ms < 150 else C_BAD


def run_cmd(args, timeout=8) -> str:
    try:
        flags = 0x08000000 if IS_WIN else 0
        p = subprocess.run(args, capture_output=True, timeout=timeout, creationflags=flags)
        return p.stdout.decode("utf-8", errors="replace")
    except Exception:
        return ""


def iface_kind(name: str) -> str:
    n = name.lower()
    if n == "lo" or "loopback" in n:
        return "Loopback"
    if "bluetooth" in n:
        return "Bluetooth"
    if any(k in n for k in ("vpn", "tun", "tap", "wireguard", "wg", "tailscale", "zerotier", "ppp", "nordlynx")):
        return "VPN"
    if any(k in n for k in ("vethernet", "vmware", "virtualbox", "vbox", "hyper-v", "docker", "veth", "br-",
                            "virbr", "wsl", "npcap", "isatap", "teredo", "pseudo", "vmnet", "utun", "awdl", "llw")):
        return "Virtual"
    if any(k in n for k in ("wi-fi", "wifi", "wlan", "wireless", "wlp", "wlo")) or n.startswith("wl"):
        return "Wi-Fi"
    if any(k in n for k in ("ethernet", "eth", "enp", "eno", "ens", "lan")) or n.startswith("en"):
        return "Ethernet"
    return "Other"


def is_virtual_kind(kind: str) -> bool:
    return kind in ("Loopback", "Bluetooth", "VPN", "Virtual")


def rate_spark(values, width, color) -> Text:
    vals = list(values)[-width:] if width > 0 else []
    top = max(vals) if vals else 0
    t = Text(no_wrap=True, overflow="crop")
    t.append(" " * max(0, width - len(vals)))
    for v in vals:
        t.append(SPARK[min(7, int(v / top * 7.999))] if top > 0 else SPARK[0], style=color)
    return t


def lat_spark(values, width) -> Text:
    vals = list(values)[-width:] if width > 0 else []
    nums = [v for v in vals if v is not None]
    top = (max(nums) if nums else 1) or 1
    low = max(0.0, min(nums) - 0.25 * (top - min(nums))) if nums else 0.0
    span = max(top - low, 1e-6)
    t = Text(no_wrap=True, overflow="crop")
    t.append(" " * max(0, width - len(vals)))
    for v in vals:
        if v is None:
            t.append("×", style=C_BAD)
        else:
            t.append(SPARK[max(0, min(7, int((v - low) / span * 7.999)))], style=lat_color(v))
    return t


def hbar(frac: float, width: int, color: str, bg: str = None) -> Text:
    bg = bg or C_BORDER
    frac = max(0.0, min(1.0, frac))
    n = int(round(frac * width))
    return Text.assemble(("█" * n, color), ("░" * (width - n), bg))


def area_rows(values, width, height, vmax):
    vals = list(values)[-width:]
    if len(vals) < width:
        vals = [0.0] * (width - len(vals)) + vals
    total = height * 8
    levels = []
    for v in vals:
        lv = int(round(v / vmax * total)) if vmax > 0 else 0
        if v > 0 and lv == 0:
            lv = 1
        levels.append(min(total, lv))
    rows = []
    for r in range(height):
        base = (height - 1 - r) * 8
        rows.append("".join(BLOCKS[max(0, min(8, lv - base))] for lv in levels))
    return rows


SERVICES = {20: "FTP", 21: "FTP", 22: "SSH", 23: "Telnet", 25: "SMTP", 53: "DNS", 67: "DHCP", 80: "HTTP",
            110: "POP3", 123: "NTP", 143: "IMAP", 443: "HTTPS", 445: "SMB", 465: "SMTPS", 587: "SMTP",
            993: "IMAPS", 995: "POP3S", 1900: "SSDP", 3306: "MySQL", 3389: "RDP", 5228: "GCM/FCM",
            5353: "mDNS", 5432: "PgSQL", 8080: "HTTP-alt", 8443: "HTTPS-alt", 27017: "MongoDB"}
_svc_cache = {}


def service_name(port: int) -> str:
    if port in SERVICES:
        return SERVICES[port]
    if port not in _svc_cache:
        try:
            _svc_cache[port] = socket.getservbyport(port).upper()
        except Exception:
            _svc_cache[port] = ""
    return _svc_cache[port]


def is_local_ip(ip: str) -> bool:
    try:
        a = ipaddress.ip_address(ip.split("%")[0])
        return a.is_loopback or a.is_unspecified
    except Exception:
        return True


def is_private_ip(ip: str) -> bool:
    try:
        a = ipaddress.ip_address(ip.split("%")[0])
        return a.is_private or a.is_loopback or a.is_link_local or a.is_multicast or a.is_unspecified
    except Exception:
        return True


def domain_of(host: str) -> str:
    h = host.lower().rstrip(".")
    parts = h.split(".")
    if len(parts) <= 2 or parts[-1].isdigit():
        return h
    if len(parts[-1]) == 2 and parts[-2] in ("co", "com", "org", "net", "gov", "ac", "edu") and len(parts) >= 3:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def prefix_len(mask: str) -> str:
    try:
        return str(ipaddress.IPv4Network("0.0.0.0/%s" % mask).prefixlen)
    except Exception:
        return ""


OUI_HINTS = {
    "00:15:5D": "Microsoft Hyper-V", "00:50:56": "VMware", "00:0C:29": "VMware", "00:05:69": "VMware",
    "08:00:27": "VirtualBox", "52:54:00": "QEMU / KVM", "B8:27:EB": "Raspberry Pi", "DC:A6:32": "Raspberry Pi",
    "E4:5F:01": "Raspberry Pi", "D8:3A:DD": "Raspberry Pi", "2C:CF:67": "Raspberry Pi", "28:CD:C1": "Raspberry Pi",
}


def parse_arp(text: str):
    out, seen = [], set()
    for line in text.splitlines():
        ip = mac = None
        parts = line.split()
        if len(parts) >= 4 and re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){3}", parts[0]) and \
                re.fullmatch(r"[0-9a-fA-F]{2}(?::[0-9a-fA-F]{2}){5}", parts[3]):
            ip, mac = parts[0], parts[3]
            if parts[2] == "0x0":
                continue
        else:
            m = re.search(r"(\d{1,3}(?:\.\d{1,3}){3})\)?\s+(?:at\s+)?([0-9a-fA-F]{1,2}(?:[-:][0-9a-fA-F]{1,2}){5})\b", line)
            if m:
                ip, mac = m.group(1), m.group(2)
        if not ip:
            continue
        octets = [int(x, 16) for x in re.split(r"[-:]", mac)]
        mac = ":".join("%02X" % o for o in octets)
        if mac in ("00:00:00:00:00:00", "FF:FF:FF:FF:FF:FF") or octets[0] & 1:
            continue
        try:
            if ipaddress.ip_address(ip).is_multicast:
                continue
        except ValueError:
            continue
        if ip not in seen:
            seen.add(ip)
            out.append((ip, mac))
    out.sort(key=lambda t: tuple(int(x) for x in t[0].split(".")))
    return out


def mac_info(mac: str):
    return OUI_HINTS.get(mac[:8].upper()), bool(int(mac[:2], 16) & 0x02)


def median(values):
    v = sorted(x for x in values if x is not None)
    if not v:
        return None
    m = len(v) // 2
    return v[m] if len(v) % 2 else (v[m - 1] + v[m]) / 2.0


def bloat_grade(increase_ms):
    if increase_ms is None:
        return None
    for limit, grade in ((5, "A+"), (30, "A"), (60, "B"), (200, "C"), (400, "D")):
        if increase_ms < limit:
            return grade
    return "F"


def bloat_color(grade):
    return C_OK if grade in ("A+", "A", "B") else C_WARN if grade == "C" else C_BAD


def mos_score(avg_ms, jitter_ms, loss_pct):
    eff = avg_ms + 2.0 * jitter_ms + 10.0
    r = 93.2 - eff / 40.0 if eff < 160 else 93.2 - (eff - 120.0) / 10.0
    r = max(0.0, min(100.0, r - 2.5 * loss_pct))
    if r <= 0:
        return 1.0
    return max(1.0, min(4.5, 1.0 + 0.035 * r + 7.1e-6 * r * (r - 60.0) * (100.0 - r)))


def parse_ping_output(out: str):
    for line in out.splitlines():
        if "ttl" in line.lower():
            m = re.search(r"[=<]\s*([\d.]+)\s*ms", line, re.I)
            if m:
                return float(m.group(1))
    return None


class _WinIcmp:
    def __init__(self):
        import ctypes
        self.ct = ctypes
        dll = ctypes.WinDLL("iphlpapi.dll", use_last_error=True)
        dll.IcmpCreateFile.restype = ctypes.c_void_p
        dll.IcmpCreateFile.argtypes = []
        dll.IcmpSendEcho.restype = ctypes.c_ulong
        dll.IcmpSendEcho.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p, ctypes.c_ushort,
                                     ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong]
        self.dll = dll
        self.local = threading.local()
        if self.ping("127.0.0.1", 500) is None:
            raise OSError("ICMP self-test failed")

    def ping(self, host, timeout_ms=1000):
        h = getattr(self.local, "h", None)
        if not h:
            h = self.dll.IcmpCreateFile()
            if not h or h == self.ct.c_void_p(-1).value:
                raise OSError("IcmpCreateFile failed")
            self.local.h = h
        addr = struct.unpack("<L", socket.inet_aton(host))[0]
        payload = b"netpulse-icmp-probe-0123456789"
        reply = self.ct.create_string_buffer(256)
        n = self.dll.IcmpSendEcho(h, addr, payload, len(payload), None, reply, 256, int(timeout_ms))
        if n == 0:
            return None
        _a, status, rtt = struct.unpack_from("<LLL", reply.raw, 0)
        if status != 0:
            return None
        return max(0.5, float(rtt))


_WIN_ICMP = None
_WIN_ICMP_LOCK = threading.Lock()


def _win_icmp():
    global _WIN_ICMP
    if _WIN_ICMP is None:
        with _WIN_ICMP_LOCK:
            if _WIN_ICMP is None:
                try:
                    _WIN_ICMP = _WinIcmp()
                except Exception:
                    _WIN_ICMP = False
    return _WIN_ICMP


def icmp_ping(host, timeout_ms=1000):
    if not host:
        return None
    if IS_WIN and re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", host):
        w = _win_icmp()
        if w:
            try:
                return w.ping(host, timeout_ms)
            except Exception:
                pass
    if IS_WIN:
        args = ["ping", "-n", "1", "-w", str(timeout_ms), host]
    elif sys.platform == "darwin":
        args = ["ping", "-c", "1", "-W", str(timeout_ms), host]
    else:
        args = ["ping", "-c", "1", "-W", str(max(1, timeout_ms // 1000)), host]
    return parse_ping_output(run_cmd(args, timeout=timeout_ms / 1000.0 + 2))


def tcp_ping(host, port, timeout=1.5):
    t0 = time.perf_counter()
    try:
        s = socket.create_connection((host, port), timeout=timeout)
        s.close()
        return (time.perf_counter() - t0) * 1000.0
    except OSError:
        return None


def build_dns_query(name="example.com", qid=None):
    qid = random.randint(0, 65535) if qid is None else qid
    q = b"".join(bytes([len(p)]) + p.encode("ascii") for p in name.split(".")) + b"\x00"
    return qid, struct.pack(">HHHHHH", qid, 0x0100, 1, 0, 0, 0) + q + struct.pack(">HH", 1, 1)


def dns_query(server, name="example.com", timeout=1.5, port=53):
    try:
        qid, pkt = build_dns_query(name)
        fam = socket.AF_INET6 if ":" in server else socket.AF_INET
        s = socket.socket(fam, socket.SOCK_DGRAM)
        s.settimeout(timeout)
        try:
            t0 = time.perf_counter()
            s.sendto(pkt, (server, port))
            data, _ = s.recvfrom(1024)
            ms = (time.perf_counter() - t0) * 1000.0
        finally:
            s.close()
        if len(data) >= 12 and struct.unpack(">H", data[:2])[0] == qid and (data[3] & 0x0F) == 0:
            return ms
    except Exception:
        pass
    return None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def check_captive():
    probes = [("http://www.msftconnecttest.com/connecttest.txt", 200, b"Microsoft Connect Test"),
              ("http://connectivitycheck.gstatic.com/generate_204", 204, None)]
    opener = urllib.request.build_opener(_NoRedirect)
    seen_captive = False
    for url, code_ok, body_ok in probes:
        t0 = time.perf_counter()
        try:
            r = opener.open(urllib.request.Request(url, headers=UA), timeout=4)
            code, body = r.status, r.read(64)
        except urllib.error.HTTPError as e:
            code, body = e.code, b""
        except Exception:
            continue
        ms = (time.perf_counter() - t0) * 1000.0
        if code == code_ok and (body_ok is None or body.startswith(body_ok)):
            return dict(state="ok", ms=ms, at=time.time())
        seen_captive = True
    return dict(state="captive" if seen_captive else "fail", ms=None, at=time.time())


class Store:
    MAXDAYS = 800

    def __init__(self, enabled=True):
        self.enabled = enabled
        self.lock = threading.Lock()
        self.days, self.config, self.apps, self.sessions = {}, {}, {}, []
        self.health, self.hours, self.outages = {}, {}, []
        self.dirty, self.dirty_apps, self.dirty_health = False, False, False
        self.last_save, self.err = 0.0, None
        self.dir = self._pick_dir() if enabled else os.path.join(os.path.dirname(os.path.abspath(__file__)), "log")
        if enabled:
            try:
                os.makedirs(self.dir, exist_ok=True)
                self._migrate_old()
                self._load()
                self._purge_bogus()
                self._write_readme()
                self.prune()
            except Exception as e:
                self.err = str(e)[:60]

    @staticmethod
    def _pick_dir():
        custom = os.environ.get("NETPULSE_HOME")
        if custom:
            try:
                os.makedirs(custom, exist_ok=True)
                return custom
            except OSError:
                pass
        here = os.path.dirname(os.path.abspath(__file__))
        if "site-packages" in here or "dist-packages" in here:
            return os.path.join(os.path.expanduser("~"), ".netpulse")
        primary = os.path.join(here, "log")
        try:
            os.makedirs(primary, exist_ok=True)
            probe = os.path.join(primary, ".write_test")
            with open(probe, "w") as f:
                f.write("ok")
            os.remove(probe)
            return primary
        except Exception:
            return os.path.join(os.path.expanduser("~"), ".netpulse")

    def _migrate_old(self):
        old = os.path.join(os.path.expanduser("~"), ".netpulse")
        if os.environ.get("NETPULSE_HOME") or os.path.abspath(old) == os.path.abspath(self.dir) or not os.path.isdir(old):
            return
        for fname in ("usage.json", "apps.json", "sessions.json", "config.json"):
            src, dst = os.path.join(old, fname), os.path.join(self.dir, fname)
            if os.path.exists(src) and not os.path.exists(dst):
                try:
                    shutil.copy2(src, dst)
                except Exception:
                    pass

    def path(self, name):
        return os.path.join(self.dir, name)

    def _quarantine(self, fname, why):
        try:
            src = self.path(fname)
            dst = "%s.corrupt-%s" % (src, datetime.now().strftime("%Y%m%d-%H%M%S"))
            os.replace(src, dst)
            self.err = "%s was damaged (%s) - kept as %s" % (fname, why, os.path.basename(dst))
        except Exception as e:
            self.err = "%s unreadable: %s" % (fname, str(e)[:40])

    def _load(self):
        for fname, attr in (("usage.json", "days"), ("config.json", "config"), ("apps.json", "apps"),
                            ("sessions.json", "sessions"), ("health.json", "health"), ("hours.json", "hours"),
                            ("outages.json", "outages")):
            want = list if attr in ("sessions", "outages") else dict
            try:
                with open(self.path(fname), "r", encoding="utf-8-sig") as f:
                    d = json.load(f)
                if isinstance(d, want):
                    setattr(self, attr, d)
                else:
                    self._quarantine(fname, "unexpected content")
            except FileNotFoundError:
                pass
            except ValueError as e:
                self._quarantine(fname, str(e)[:30])
            except Exception as e:
                self.err = "%s: %s" % (fname, str(e)[:40])

    README = (
        "NETPULSE - saved data\n"
        "==================================================\n\n"
        "daily-usage.csv      total download/upload per day (open with Excel)\n"
        "daily-health.csv     connection availability, downtime and latency per day\n"
        "app-usage.csv        per-app usage per day, last 30 days (ESTIMATED split, see note)\n"
        "csv\\netpulse-DATE.csv  live metrics log, one file per day (only when started with --log)\n"
        "reports\\             a readable text report of every finished session\n"
        "snapshots\\           full JSON dumps made with the E key\n"
        "usage.json, apps.json, sessions.json, health.json, hours.json, outages.json, config.json\n"
        "                     internal data used by the History/Apps pages\n"
        "                     (plain JSON, safe to read; do not edit while NETPULSE is running)\n\n"
        "Units: 1 MB = 1024 x 1024 bytes. Mbps = megabits per second.\n"
        "Note : totals are measured on the network adapters and are exact. The split between apps is an\n"
        "       ESTIMATE: real bytes are shared between apps in proportion to their I/O activity.\n"
        "Old files are cleaned up automatically (40 snapshots, 90 reports, 60 daily CSV files are kept).\n")

    def _write_readme(self):
        p = self.path("README.txt")
        try:
            with open(p, "r", encoding="utf-8-sig") as f:
                current = f.read()
        except OSError:
            current = None
        if current != self.README:
            with open(p, "w", encoding="utf-8-sig") as f:
                f.write(self.README)

    def prune(self):
        for sub, prefix, keep in (("snapshots", "snapshot-", 40), ("reports", "session-", 90), ("csv", "netpulse-", 60)):
            d = self.path(sub)
            try:
                files = sorted(f for f in os.listdir(d) if f.startswith(prefix))
                for f in files[:-keep]:
                    os.remove(os.path.join(d, f))
            except Exception:
                pass

    @staticmethod
    def _dump(obj):
        if isinstance(obj, dict):
            items = ["  %s: %s" % (json.dumps(str(k), ensure_ascii=False), json.dumps(v, ensure_ascii=False))
                     for k, v in sorted(obj.items(), key=lambda kv: str(kv[0]))]
            return ("{\n" + ",\n".join(items) + "\n}\n") if items else "{}\n"
        if isinstance(obj, list):
            items = ["  " + json.dumps(v, ensure_ascii=False) for v in obj]
            return ("[\n" + ",\n".join(items) + "\n]\n") if items else "[]\n"
        return json.dumps(obj, ensure_ascii=False, indent=2) + "\n"

    def add(self, rx, tx):
        if rx <= 0 and tx <= 0:
            return
        k = date.today().isoformat()
        hour = datetime.now().hour
        with self.lock:
            d = self.days.setdefault(k, [0, 0])
            d[0] += int(rx)
            d[1] += int(tx)
            hrs = self.hours.setdefault(k, [0] * 24)
            if len(hrs) != 24:
                hrs[:] = (list(hrs) + [0] * 24)[:24]
            hrs[hour] += int(rx) + int(tx)
            self.dirty = True

    def add_health(self, secs, down, lat=None):
        if secs <= 0:
            return
        k = date.today().isoformat()
        with self.lock:
            h = self.health.setdefault(k, dict(mon=0.0, down=0.0, out=0, lat_sum=0.0, lat_n=0))
            h["mon"] += secs
            h["down"] += down
            if lat is not None:
                h["lat_sum"] += lat
                h["lat_n"] += 1
            self.dirty_health = True

    def add_outage(self, start, end, kind="OFFLINE"):
        if not self.enabled:
            return
        fmt = "%Y-%m-%d %H:%M:%S"
        rec = dict(start=int(start), end=int(end), secs=int(max(0, end - start)), kind=kind,
                   start_time=datetime.fromtimestamp(start).strftime(fmt), end_time=datetime.fromtimestamp(end).strftime(fmt),
                   duration=fmt_dur(end - start))
        with self.lock:
            self.outages.append(rec)
            del self.outages[:-100]
            h = self.health.setdefault(date.today().isoformat(), dict(mon=0.0, down=0.0, out=0, lat_sum=0.0, lat_n=0))
            h["out"] += 1
            self.dirty_health = True
            snap = list(self.outages)
        try:
            self._write("outages.json", snap)
        except Exception as e:
            self.err = str(e)[:60]

    def _write(self, fname, obj):
        tmp = self.path(fname + ".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(self._dump(obj))
        os.replace(tmp, self.path(fname))

    def _write_text(self, path, text):
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8-sig", newline="") as f:
            f.write(text)
        os.replace(tmp, path)

    def export_csv(self):
        if not self.enabled:
            return []
        with self.lock:
            days = {k: tuple(v) for k, v in self.days.items()}
            apps = {k: {n: tuple(v) for n, v in d.items()} for k, d in self.apps.items()}

        def mb(b):
            return "%.2f" % (b / 1048576.0)

        def table(rows):
            out = io.StringIO()
            w = csv.writer(out, lineterminator="\r\n")
            for r in rows:
                w.writerow(r)
            return out.getvalue()
        written = []
        try:
            rows = [["date", "down_MB", "up_MB", "total_MB"]]
            for k in sorted(days, reverse=True):
                rx, tx = days[k]
                rows.append([k, mb(rx), mb(tx), mb(rx + tx)])
            p = self.path("daily-usage.csv")
            self._write_text(p, table(rows))
            written.append(p)
            rows = [["date", "app", "down_MB", "up_MB", "total_MB", "share_of_day_%"]]
            for k in sorted(apps, reverse=True)[:30]:
                day_total = sum(v[0] + v[1] for v in apps[k].values()) or 1
                for n, v in sorted(apps[k].items(), key=lambda kv: -(kv[1][0] + kv[1][1])):
                    rows.append([k, n, mb(v[0]), mb(v[1]), mb(v[0] + v[1]), "%.1f" % (100.0 * (v[0] + v[1]) / day_total)])
            p = self.path("app-usage.csv")
            self._write_text(p, table(rows))
            written.append(p)
            with self.lock:
                health = {k: dict(v) for k, v in self.health.items()}
            if health:
                rows = [["date", "monitored_hours", "downtime_minutes", "outages", "availability_pct", "avg_latency_ms"]]
                for k in sorted(health, reverse=True):
                    v = health[k]
                    rows.append([k, "%.2f" % (v["mon"] / 3600.0), "%.1f" % (v["down"] / 60.0), v["out"],
                                 "%.2f" % (100.0 * (1.0 - v["down"] / v["mon"])) if v["mon"] > 0 else "",
                                 "%.1f" % (v["lat_sum"] / v["lat_n"]) if v["lat_n"] else ""])
                p = self.path("daily-health.csv")
                self._write_text(p, table(rows))
                written.append(p)
        except PermissionError:
            self.err = "close daily-usage.csv / app-usage.csv in Excel so they can be updated"
        except Exception as e:
            self.err = str(e)[:60]
        return written

    def write_session_report(self, s):
        if not self.enabled:
            return None
        try:
            d = self.path("reports")
            os.makedirs(d, exist_ok=True)
            path = os.path.join(d, "session-%s.txt" % datetime.fromtimestamp(s.start).strftime("%Y%m%d-%H%M%S"))
            fmt = "%Y-%m-%d %H:%M:%S"
            L = ["NETPULSE session report", "=" * 23, "",
                 "Started   : %s" % datetime.fromtimestamp(s.start).strftime(fmt),
                 "Ended     : %s" % datetime.fromtimestamp(s.now).strftime(fmt),
                 "Duration  : %s" % fmt_dur(s.elapsed), "Computer  : %s" % s.hostn,
                 "Adapter   : %s" % (s.primary or "-"), "",
                 "TRAFFIC  (measured on the network adapters - exact)", "-" * 52,
                 "  Downloaded : %-10s avg %-11s peak %s" % (fmt_bytes(s.tot_rx), fmt_rate(s.tot_rx / s.elapsed, True),
                                                             fmt_rate(s.peak_rx, True)),
                 "  Uploaded   : %-10s avg %-11s peak %s" % (fmt_bytes(s.tot_tx), fmt_rate(s.tot_tx / s.elapsed, True),
                                                             fmt_rate(s.peak_tx, True)),
                 "  Total      : %s" % fmt_bytes(s.tot_rx + s.tot_tx), ""]
            apps = [a for a in s.apps if a["rx"] + a["tx"] > 0]
            if apps:
                atot = sum(a["rx"] + a["tx"] for a in apps) or 1
                L += ["TOP APPS  (estimated split)", "-" * 52,
                      "  %-3s %-28s %-10s %-10s %-10s %s" % ("#", "App", "Down", "Up", "Total", "Share")]
                for i, a in enumerate(apps[:15], 1):
                    L.append("  %-3d %-28s %-10s %-10s %-10s %4.1f%%" % (
                        i, clip(a["name"], 28), fmt_bytes(a["rx"]), fmt_bytes(a["tx"]), fmt_bytes(a["rx"] + a["tx"]),
                        100.0 * (a["rx"] + a["tx"]) / atot))
                L.append("")
            agg = {}
            for ip, rx, tx in s.dests:
                host = s.hostname(ip)
                key = domain_of(host) if host else ip
                v = agg.setdefault(key, [0.0, 0.0])
                v[0] += rx
                v[1] += tx
            if agg:
                L += ["TOP DESTINATIONS  (estimated, grouped by domain)", "-" * 52]
                for name, v in sorted(agg.items(), key=lambda kv: -(kv[1][0] + kv[1][1]))[:10]:
                    L.append("  %-36s %s" % (clip(name, 36), fmt_bytes(v[0] + v[1])))
                L.append("")
            net = [p for p in s.pings if p.role == "net" and p.avg is not None]
            if net:
                L += ["CONNECTION QUALITY  (recent samples)", "-" * 52,
                      "  Latency : %s ms avg, jitter %s ms" % (fmt_ms(sum(p.avg for p in net) / len(net)),
                                                               fmt_ms(sum(p.jitter for p in net) / len(net))),
                      "  Loss    : %.0f%% (worst target)" % max(p.loss for p in net), ""]
            if s.events:
                L += ["EVENTS", "-" * 52]
                for ts, lvl, msg in reversed(s.events[:20]):
                    L.append("  %s  [%s] %s" % (fmt_clock(ts), lvl.upper(), msg))
                L.append("")
            L += ["NOTES", "-" * 52,
                  "  * Totals come from the real adapter counters, so they are exact.",
                  "  * The per-app / per-destination split is an ESTIMATE (real bytes shared between apps by",
                  "    their I/O activity). Use it to find the big consumers, not for billing.",
                  "  * 1 MB = 1024 x 1024 bytes."]
            self._write_text(path, "\r\n".join(L) + "\r\n")
            return path
        except Exception as e:
            self.err = str(e)[:60]
            return None


    def _purge_bogus(self):
        bad = ("System Idle",)
        changed = False
        for day in self.apps.values():
            for name in bad:
                changed |= day.pop(name, None) is not None
        def _name(a):
            return a.get("name") if isinstance(a, dict) else (a[0] if a else None)
        for rec in self.sessions:
            kept = [a for a in rec.get("apps", []) if _name(a) not in bad]
            if len(kept) != len(rec.get("apps", [])):
                rec["apps"], changed = kept, True
        if changed:
            self.dirty_apps = True
            try:
                self._write("sessions.json", self.sessions)
            except Exception:
                pass

    def add_apps(self, delta):
        if not delta:
            return
        k = date.today().isoformat()
        with self.lock:
            day = self.apps.setdefault(k, {})
            for name, (rx, tx) in delta.items():
                v = day.setdefault(name, [0, 0])
                v[0] += int(rx)
                v[1] += int(tx)
            self.dirty_apps = True

    def app_totals(self, ndays):
        today = date.today()
        keys = [(today - timedelta(days=i)).isoformat() for i in range(max(1, ndays))]
        out = {}
        with self.lock:
            for k in keys:
                for name, v in self.apps.get(k, {}).items():
                    o = out.setdefault(name, [0, 0])
                    o[0] += v[0]
                    o[1] += v[1]
        return out

    def add_session(self, rec):
        if not self.enabled:
            return
        with self.lock:
            self.sessions.append(rec)
            del self.sessions[:-50]
            snap = list(self.sessions)
        try:
            self._write("sessions.json", snap)
        except Exception as e:
            self.err = str(e)[:60]

    def recent_sessions(self, k=5):
        with self.lock:
            return list(self.sessions[-k:])[::-1]

    def save(self, force=False):
        if not self.enabled or not (self.dirty or self.dirty_apps or self.dirty_health):
            return
        if not force and time.time() - self.last_save < 30:
            return
        try:
            with self.lock:
                for table in (self.days, self.hours, self.health):
                    if len(table) > self.MAXDAYS:
                        for k in sorted(table)[: len(table) - self.MAXDAYS]:
                            del table[k]
                usage_snap = hours_snap = apps_snap = health_snap = None
                if self.dirty:
                    usage_snap, hours_snap = dict(self.days), {k: list(v) for k, v in self.hours.items()}
                if self.dirty_apps:
                    for k in sorted(self.apps)[:-400]:
                        del self.apps[k]
                    apps_snap = {}
                    for k, day in self.apps.items():
                        top = sorted(day.items(), key=lambda kv: -(kv[1][0] + kv[1][1]))[:150]
                        apps_snap[k] = dict(top)
                if self.dirty_health:
                    health_snap = {k: dict(v) for k, v in self.health.items()}
                self.dirty = self.dirty_apps = self.dirty_health = False
            if usage_snap is not None:
                self._write("usage.json", usage_snap)
                self._write("hours.json", hours_snap)
            if apps_snap is not None:
                self._write("apps.json", apps_snap)
            if health_snap is not None:
                self._write("health.json", health_snap)
            self.last_save = time.time()
        except Exception as e:
            self.err = str(e)[:60]

    def save_config(self, cfg):
        if not self.enabled:
            return
        try:
            self._write("config.json", cfg)
        except Exception as e:
            self.err = str(e)[:60]

    def summary(self):
        today = date.today()
        with self.lock:
            days = {k: tuple(v) for k, v in self.days.items()}

        def get(d):
            return days.get(d.isoformat(), (0, 0))

        def rng(n):
            rx = tx = 0
            for i in range(n):
                a = get(today - timedelta(days=i))
                rx += a[0]
                tx += a[1]
            return (rx, tx)
        mp = today.strftime("%Y-%m")
        month = (sum(v[0] for k, v in days.items() if k.startswith(mp)),
                 sum(v[1] for k, v in days.items() if k.startswith(mp)))
        rows = []
        for i in range(30):
            k = (today - timedelta(days=i)).isoformat()
            v = days.get(k, (0, 0))
            rows.append((k, v[0], v[1]))
        best = max(days.items(), key=lambda kv: kv[1][0] + kv[1][1]) if days else None
        with self.lock:
            health = {k: dict(v) for k, v in self.health.items()}
            hours = {k: list(v) for k, v in self.hours.items()}
            recent_outages = list(self.outages[-6:])[::-1]
        mon = down = lat_s = lat_n = outs = 0
        health_rows = {}
        for k, v in health.items():
            health_rows[k] = (100.0 * (1.0 - v["down"] / v["mon"]) if v["mon"] > 0 else None,
                              v["lat_sum"] / v["lat_n"] if v["lat_n"] else None, v["out"])
        for i in range(30):
            v = health.get((today - timedelta(days=i)).isoformat())
            if v:
                mon += v["mon"]
                down += v["down"]
                lat_s += v["lat_sum"]
                lat_n += v["lat_n"]
                outs += v["out"]
        hours7 = [0] * 24
        for i in range(7):
            for h, b in enumerate((hours.get((today - timedelta(days=i)).isoformat()) or [0] * 24)[:24]):
                hours7[h] += b
        return SimpleNamespace(
            avail30=100.0 * (1.0 - down / mon) if mon > 0 else None, outages30=outs, down30=down, mon30=mon,
            lat30=lat_s / lat_n if lat_n else None, health_rows=health_rows, hours7=hours7, outages=recent_outages,
            today=get(today), yday=get(today - timedelta(days=1)), d7=rng(7), d30=rng(30), month=month,
            all=(sum(v[0] for v in days.values()), sum(v[1] for v in days.values())), rows=rows, best=best,
            nd=len(days), since=min(days) if days else None,
            dim=calendar.monthrange(today.year, today.month)[1], dom=today.day, sessions=self.recent_sessions(4))


class Target:
    def __init__(self, name, host, port=None, kind="tcp", role="net"):
        self.name, self.host, self.port, self.kind, self.role = name, host, port, kind, role
        self.hist = deque(maxlen=120)

    def resolve(self):
        return self.host() if callable(self.host) else self.host

    def stats(self):
        h = list(self.hist)
        win = h[-60:]
        ok = [x for x in win if x is not None]
        loss = (100.0 * (len(win) - len(ok)) / len(win)) if win else 0.0
        jit = 0.0
        if len(ok) > 1:
            jit = sum(abs(ok[i] - ok[i - 1]) for i in range(1, len(ok))) / (len(ok) - 1)
        return SimpleNamespace(
            name=self.name, host=self.resolve(), port=self.port, kind=self.kind, role=self.role,
            last=h[-1] if h else "wait", avg=(sum(ok) / len(ok)) if ok else None,
            min=min(ok) if ok else None, max=max(ok) if ok else None,
            jitter=jit, loss=loss, hist=h, n=len(h))


SPEED_LAT = "https://speed.cloudflare.com/__down?bytes=0"
SPEED_DL = "https://speed.cloudflare.com/__down?bytes=25000000"
SPEED_UP = "https://speed.cloudflare.com/__up"
SPEED_FALLBACK_DL = "http://speedtest.tele2.net/100MB.zip"
SPEED_PING_HOST, SPEED_PING_PORT = "1.1.1.1", 443
SPEED_DL_SECONDS, SPEED_UL_SECONDS = 8.0, 6.0
SPEED_DL_CAP = 250 * 1000 * 1000
SPEED_UL_CAP = 80 * 1000 * 1000


class Monitor:
    def __init__(self, interval=1.0, history=300, public_ip=True, targets=None, store=None, opts=None):
        self.lock = threading.RLock()
        self.stop = threading.Event()
        self.interval = max(0.25, interval)
        self.hist_len = max(60, history)
        self.show_virtual = False
        self.public_ip_on = public_ip
        self.force_ip = threading.Event()
        self.store = store or Store(False)
        self.opts = opts or SimpleNamespace(log=None, log_interval=5.0, bell=False, daily_cap=0, monthly_cap=0,
                                           alert_rate=0, alert_latency=250, alert_app=0)
        self.targets = [Target("Gateway", self._gateway, kind="icmp", role="gw")]
        for t in (targets or [("Cloudflare", "1.1.1.1", 443), ("Google DNS", "8.8.8.8", 53),
                              ("Quad9", "9.9.9.9", 443)]):
            self.targets.append(Target(t[0], t[1], t[2], "tcp", "net"))
        self.targets.append(Target("CF ping", "1.1.1.1", None, "icmp", "net"))
        self.targets.append(Target("CF IPv6", "2606:4700:4700::1111", 443, "tcp", "ipv6"))
        self.ifaces, self.netcfg, self.wifi, self.pubip = {}, {}, None, None
        self.primary = None
        self.prev, self.prev_t = None, None
        self.rates = {}
        self.if_hist = defaultdict(lambda: deque(maxlen=40))
        self.conn = SimpleNamespace(updated=0, error=None, states=Counter(), est=[], listen=[], procs=[],
                                    remotes=[], total=0)
        self.errors = {}
        self.eco = bool(getattr(self.opts, "eco", False))
        self.version = 0
        self.cfg_refresh = threading.Event()
        self.if_sig = None
        self.wifi_sig = deque(maxlen=120)
        self._snap_cache = None
        self._names, self._procs = {}, {}
        self._dns_cache, self._dns_pending, self._dns_q = {}, set(), queue.Queue()
        self.dns, self.dns_order = {}, []
        self.conn_check = None
        self.events = deque(maxlen=200)
        self.bell_pending = False
        self.speed = dict(state="idle", phase="", dl=None, ul=None, lat=None, jit=None, live=0.0, progress=0.0,
                          error=None, server="", results=[])
        self.speed_cancel = threading.Event()
        self._speed_loaded = {}
        self.lan, self.lan_event = [], threading.Event()
        self.trace = dict(running=False, host="", lines=[], started=0)
        self.proc = psutil.Process()
        self.self_cpu, self.self_mem = 0.0, 0
        self.reset_session()

    def reset_session(self):
        with self.lock:
            self.start_time = time.time()
            self.sess = defaultdict(lambda: [0, 0, 0, 0])
            self.peak_rx = self.peak_tx = 0.0
            self.cur = (0.0, 0.0, 0.0, 0.0)
            self.h_rx, self.h_tx = deque(maxlen=self.hist_len), deque(maxlen=self.hist_len)
            self.app_usage = {}
            self.dest_usage = {}
            self._att = None

    def _iv(self, normal, eco=None):
        return (eco if eco is not None else normal * 2.5) if self.eco else normal

    def cur_interval(self):
        return max(self.interval * 2, 2.0) if self.eco else self.interval

    def _wait_event(self, evt, timeout):
        end = time.monotonic() + timeout
        while not self.stop.is_set() and time.monotonic() < end:
            if evt.wait(0.5):
                break
        evt.clear()

    def start(self):
        loops = [self._sampler, self._cfg_loop, self._ip_loop, self._conn_loop, self._dns_loop,
                 self._captive_loop, self._alert_loop, self._save_loop, self._lan_loop]
        if IS_WIN:
            loops.append(self._wifi_loop)
        if self.opts.log:
            loops.append(self._log_loop)
        loops += [self._dns_worker] * 3
        loops += [(lambda t=t: self._ping_loop(t)) for t in self.targets]
        for fn in loops:
            threading.Thread(target=self._guard(fn), daemon=True).start()

    def _guard(self, fn):
        def runner():
            while not self.stop.is_set():
                try:
                    fn()
                    return
                except Exception as e:
                    self.errors[getattr(fn, "__name__", "worker")] = str(e)[:80]
                    self.stop.wait(3)
        return runner

    def shutdown(self):
        self.stop.set()
        self.speed_cancel.set()
        self.store.save(force=True)

    def event(self, level, msg):
        with self.lock:
            self.events.appendleft((time.time(), level, msg))
        if level in ("warn", "crit"):
            self.bell_pending = True

    def _save_loop(self):
        while not self.stop.wait(10):
            self.store.save()

    def _refresh_ifaces(self):
        addrs, stats = psutil.net_if_addrs(), psutil.net_if_stats()
        info = {}
        for name, al in addrs.items():
            d = dict(name=name, kind=iface_kind(name), v4=[], v6=[], mac="", up=False, speed=0, mtu=0, duplex="")
            for a in al:
                if a.family == socket.AF_INET:
                    d["v4"].append((a.address, a.netmask or ""))
                elif a.family == socket.AF_INET6:
                    d["v6"].append(a.address.split("%")[0])
                elif a.family == getattr(psutil, "AF_LINK", -1):
                    d["mac"] = (a.address or "").replace("-", ":").upper()
            st = stats.get(name)
            if st:
                d.update(up=bool(st.isup), speed=st.speed, mtu=st.mtu,
                         duplex={2: "Full", 1: "Half"}.get(int(st.duplex), ""))
            info[name] = d
        sig = tuple(sorted((n, d["up"], tuple(a for a, _ in d["v4"])) for n, d in info.items()))
        if self.if_sig is not None and sig != self.if_sig:
            self.cfg_refresh.set()
        self.if_sig = sig
        with self.lock:
            self.ifaces = info
            self.primary = self._pick_primary(info)

    def _pick_primary(self, info):
        def usable(d):
            return d["up"] and any(not a.startswith("169.254") and not a.startswith("127.") for a, _ in d["v4"])
        cands = [n for n, d in info.items() if usable(d)]
        if not cands:
            return None
        with_gw = [n for n in cands if self.netcfg.get(n, {}).get("gw4")]
        pool = with_gw or cands
        real = [n for n in pool if not is_virtual_kind(info[n]["kind"])] or pool
        return max(real, key=lambda n: sum(self.sess[n][:2]) if n in self.sess else 0)

    def _included(self):
        out = set()
        for n, d in self.ifaces.items():
            if not d["up"] or d["kind"] == "Loopback":
                continue
            if is_virtual_kind(d["kind"]) and not self.show_virtual:
                continue
            out.add(n)
        return out

    def _gateway(self):
        with self.lock:
            return (self.netcfg.get(self.primary, {}) or {}).get("gw4") or None

    def _sampler(self):
        self._refresh_ifaces()
        self.proc.cpu_percent(None)
        tick = 0
        nxt = time.monotonic()
        while not self.stop.is_set():
            try:
                self._sample()
                tick += 1
                if tick % 5 == 0:
                    self._refresh_ifaces()
                self.self_cpu = self.proc.cpu_percent(None) / (psutil.cpu_count() or 1)
                self.self_mem = self.proc.memory_info().rss
            except Exception as e:
                self.errors["sampler"] = str(e)[:80]
            self.version += 1
            nxt += self.cur_interval()
            if nxt < time.monotonic() - 2:
                nxt = time.monotonic()
            self.stop.wait(max(0.05, nxt - time.monotonic()))

    def _sample(self):
        now = time.monotonic()
        cnt = psutil.net_io_counters(pernic=True)
        if self.prev is None:
            self.prev, self.prev_t = cnt, now
            return
        dt = now - self.prev_t
        if dt <= 0:
            return
        add_rx = add_tx = 0
        with self.lock:
            inc = self._included()
            a = [0.0, 0.0, 0.0, 0.0]
            new_rates = {}
            for name, c in cnt.items():
                p = self.prev.get(name)
                if p is None:
                    continue
                d = [c.bytes_recv - p.bytes_recv, c.bytes_sent - p.bytes_sent,
                     c.packets_recv - p.packets_recv, c.packets_sent - p.packets_sent]
                d = [x if x >= 0 else 0 for x in d]
                new_rates[name] = tuple(x / dt for x in d)
                self.if_hist[name].append((d[0] + d[1]) / dt)
                s = self.sess[name]
                for i in range(4):
                    s[i] += d[i]
                if name in inc:
                    for i in range(4):
                        a[i] += d[i] / dt
                    add_rx += d[0]
                    add_tx += d[1]
            self.rates = new_rates
            self.cur = tuple(a)
            self.h_rx.append(a[0])
            self.h_tx.append(a[1])
            self.peak_rx, self.peak_tx = max(self.peak_rx, a[0]), max(self.peak_tx, a[1])
        self.store.add(add_rx, add_tx)
        self.prev, self.prev_t = cnt, now

    def _cfg_loop(self):
        while not self.stop.is_set():
            try:
                cfg = self._read_netcfg()
                with self.lock:
                    self.netcfg = cfg
            except Exception as e:
                self.errors["netcfg"] = str(e)[:80]
            self._wait_event(self.cfg_refresh, self._iv(120, 300))
            self.stop.wait(2)

    def _read_netcfg(self):
        cfg = {}
        if IS_WIN:
            ps = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8;$ErrorActionPreference='SilentlyContinue';"
                  "Get-NetIPConfiguration | ForEach-Object { [pscustomobject]@{"
                  "Alias=$_.InterfaceAlias;GW4=(@($_.IPv4DefaultGateway.NextHop) -join ',');"
                  "GW6=(@($_.IPv6DefaultGateway.NextHop) -join ',');"
                  "DNS=(@($_.DNSServer.ServerAddresses) -join ',');"
                  "Dhcp=[string]$_.NetIPv4Interface.Dhcp;Profile=[string]$_.NetProfile.Name;"
                  "Category=[string]$_.NetProfile.NetworkCategory}} | ConvertTo-Json -Compress")
            out = run_cmd(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], timeout=15).strip()
            if out:
                data = json.loads(out)
                for e in (data if isinstance(data, list) else [data]):
                    cfg[e.get("Alias", "")] = dict(
                        gw4=e.get("GW4", ""), gw6=e.get("GW6", ""),
                        dns=[x for x in (e.get("DNS") or "").split(",") if x],
                        dhcp=e.get("Dhcp", ""), profile=e.get("Profile", ""), category=e.get("Category", ""))
        elif sys.platform.startswith("linux"):
            gw_if, gw = None, ""
            try:
                with open("/proc/net/route") as f:
                    for line in f.read().splitlines()[1:]:
                        p = line.split()
                        if len(p) > 2 and p[1] == "00000000":
                            gw_if, gw = p[0], socket.inet_ntoa(struct.pack("<L", int(p[2], 16)))
                            break
            except Exception:
                pass
            dns = []
            try:
                with open("/etc/resolv.conf") as f:
                    dns = [ln.split()[1] for ln in f if ln.startswith("nameserver") and len(ln.split()) > 1]
            except Exception:
                pass
            if gw_if:
                cfg[gw_if] = dict(gw4=gw, gw6="", dns=dns, dhcp="", profile="", category="")
        return cfg

    def _wifi_loop(self):
        while not self.stop.is_set():
            try:
                with self.lock:
                    maybe = any(d["up"] and d["kind"] in ("Wi-Fi", "Other") for d in self.ifaces.values())
                if maybe:
                    out = run_cmd(["cmd", "/c", "chcp 65001>nul & netsh wlan show interfaces"], timeout=6)
                    w = {}
                    for line in out.splitlines():
                        if ":" in line:
                            k, v = line.split(":", 1)
                            k = k.strip()
                            if k and k not in w:
                                w[k] = v.strip()
                    with self.lock:
                        self.wifi = w if w.get("State", "").lower() == "connected" else None
                        if self.wifi:
                            try:
                                self.wifi_sig.append(int(self.wifi.get("Signal", "0%").strip("% ")))
                            except ValueError:
                                pass
                else:
                    with self.lock:
                        self.wifi = None
            except Exception as e:
                self.errors["wifi"] = str(e)[:80]
            self.stop.wait(self._iv(8, 20))

    def _ip_loop(self):
        nxt = 0
        while not self.stop.is_set():
            if self.force_ip.is_set() or (self.public_ip_on and time.time() >= nxt):
                self.force_ip.clear()
                if self.public_ip_on:
                    info = self._fetch_ip()
                    with self.lock:
                        self.pubip = info
                    nxt = time.time() + (300 if info.get("ip") else 20)
            self.stop.wait(1)

    @staticmethod
    def _fetch_ip():
        try:
            req = urllib.request.Request("https://ipwho.is/", headers=UA)
            with urllib.request.urlopen(req, timeout=5) as r:
                d = json.loads(r.read().decode("utf-8", "replace"))
            if d.get("success", True) and d.get("ip"):
                con = d.get("connection") or {}
                return dict(ip=d["ip"], country=d.get("country", ""), city=d.get("city", ""),
                            region=d.get("region", ""), isp=con.get("isp") or con.get("org", ""),
                            asn=con.get("asn", ""), tz=(d.get("timezone") or {}).get("id", ""),
                            type=d.get("type", ""), at=time.time())
        except Exception:
            pass
        try:
            req = urllib.request.Request("https://api.ipify.org", headers=UA)
            with urllib.request.urlopen(req, timeout=5) as r:
                return dict(ip=r.read().decode().strip(), at=time.time())
        except Exception as e:
            return dict(ip=None, error=str(e)[:60], at=time.time())

    def _ping_loop(self, tg: Target):
        while not self.stop.is_set():
            host = tg.resolve()
            if host:
                ms = tcp_ping(host, tg.port) if tg.kind == "tcp" else icmp_ping(host)
                with self.lock:
                    tg.hist.append(ms)
            self.stop.wait(self._iv(1.0, 3.0) if tg.kind == "tcp" else self._iv(4.0, 10.0))

    def _dns_loop(self):
        self.stop.wait(3)
        while not self.stop.is_set():
            servers = []
            for s in list((self.netcfg.get(self.primary, {}) or {}).get("dns", [])):
                if s and "%" not in s and not s.lower().startswith("fe80") and s not in servers:
                    servers.append(s)
            sysn = set(servers)
            for s in ("1.1.1.1", "8.8.8.8"):
                if s not in servers:
                    servers.append(s)
            servers = servers[:6]
            for s in servers:
                if self.stop.is_set():
                    return
                ms = dns_query(s)
                with self.lock:
                    d = self.dns.setdefault(s, dict(hist=deque(maxlen=30), sys=s in sysn))
                    d["sys"] = s in sysn
                    d["hist"].append(ms)
            with self.lock:
                self.dns_order = servers
            self.stop.wait(self._iv(4, 15))

    def _captive_loop(self):
        self.stop.wait(2)
        while not self.stop.is_set():
            res = check_captive()
            with self.lock:
                self.conn_check = res
            self.stop.wait(self._iv(30, 90) if res["state"] == "ok" else self._iv(10, 30))

    def lan_name(self, ip: str) -> str:
        if ip in self._dns_cache:
            return self._dns_cache[ip]
        if ip not in self._dns_pending and len(self._dns_pending) < 200:
            self._dns_pending.add(ip)
            self._dns_q.put(ip)
        return ""

    def _read_arp(self):
        if sys.platform.startswith("linux"):
            try:
                with open("/proc/net/arp") as f:
                    text = f.read()
            except OSError:
                text = ""
        else:
            text = run_cmd(["arp", "-a"] if IS_WIN else ["arp", "-an"], timeout=6)
        gw = self._gateway()
        devs = []
        for ip, mac in parse_arp(text)[:64]:
            vendor, private = mac_info(mac)
            devs.append(dict(ip=ip, mac=mac, vendor=vendor, private=private, router=ip == gw))
        return devs

    def _lan_loop(self):
        self.stop.wait(6)
        while not self.stop.is_set():
            devs = self._read_arp()
            with self.lock:
                self.lan = devs
            self._wait_event(self.lan_event, self._iv(60, 180))

    def hostname(self, ip: str) -> str:
        if ip in self._dns_cache:
            return self._dns_cache[ip]
        if not is_private_ip(ip) and ip not in self._dns_pending and len(self._dns_pending) < 200:
            self._dns_pending.add(ip)
            self._dns_q.put(ip)
        return ""

    def _dns_worker(self):
        while not self.stop.is_set():
            try:
                ip = self._dns_q.get(timeout=2.0)
            except queue.Empty:
                continue
            try:
                name = socket.gethostbyaddr(ip)[0]
            except Exception:
                name = ""
            if len(self._dns_cache) > 3000:
                self._dns_cache.clear()
            self._dns_cache[ip] = name
            self._dns_pending.discard(ip)

    def _pname(self, pid):
        if pid is None:
            return "—"
        n = self._names.get(pid)
        if n:
            return n
        try:
            n = psutil.Process(pid).name()
        except Exception:
            n = "System" if pid in (0, 4) else "pid %s" % pid
        if pid == 0:
            n = "System Idle"
        self._names[pid] = n
        return n

    @staticmethod
    def _io_bytes(p):
        io = p.io_counters()
        if hasattr(io, "other_bytes"):
            return io.read_bytes + io.write_bytes + io.other_bytes
        if hasattr(io, "read_chars"):
            return io.read_chars + io.write_chars
        return io.read_bytes + io.write_bytes

    def _conn_loop(self):
        last_clear = time.time()
        while not self.stop.is_set():
            try:
                self._scan_connections()
            except Exception as e:
                with self.lock:
                    self.conn.error = str(e)[:80]
            if time.time() - last_clear > 90:
                self._names.clear()
                last_clear = time.time()
            self.stop.wait(self._iv(3.0, 8.0))

    def _scan_connections(self):
        t = time.monotonic()
        try:
            conns = psutil.net_connections(kind="inet")
        except (psutil.AccessDenied, PermissionError):
            with self.lock:
                self.conn = SimpleNamespace(updated=time.time(), error="Access denied (run as Administrator)",
                                            states=Counter(), est=[], listen=[], procs=[], remotes=[], total=0)
            return
        states, est, listen = Counter(), [], []
        per = defaultdict(lambda: dict(n=0, udp=0, rem=Counter()))
        active = ("ESTABLISHED", "UDP", "SYN_SENT", "CLOSE_WAIT", "FIN_WAIT1", "FIN_WAIT2", "LAST_ACK")
        rem = defaultdict(lambda: dict(n=0, procs=set()))
        for c in conns:
            tcp = c.type == socket.SOCK_STREAM
            proto = ("TCP" if tcp else "UDP") + ("6" if c.family == socket.AF_INET6 else "")
            st = c.status if tcp else "UDP"
            states[st] += 1
            if c.status == "LISTEN":
                listen.append((proto, c.laddr.ip if c.laddr else "", c.laddr.port if c.laddr else 0,
                               self._pname(c.pid)))
                continue
            if not c.raddr:
                if not tcp and c.pid and c.laddr and not c.laddr.ip.startswith("127.") and c.laddr.ip != "::1":
                    per[c.pid]["udp"] += 1
                continue
            if is_local_ip(c.raddr.ip):
                continue
            name = self._pname(c.pid)
            if c.pid and st in active:
                per[c.pid]["n"] += 1
                per[c.pid]["rem"][c.raddr.ip] += 1
            if st in active:
                rem[c.raddr.ip]["n"] += 1
                rem[c.raddr.ip]["procs"].add(name)
            if st in active:
                est.append(dict(proc=name, pid=c.pid, proto=proto, lip=c.laddr.ip if c.laddr else "",
                                lport=c.laddr.port if c.laddr else 0, rip=c.raddr.ip, rport=c.raddr.port, state=st))
        live = set(per.keys())
        for pid in list(self._procs):
            if pid not in live:
                self._procs.pop(pid, None)
        rows = []
        for pid, d in sorted(per.items(), key=lambda kv: -(kv[1]["n"] + kv[1]["udp"]))[:120]:
            delta = None
            try:
                entry = self._procs.get(pid)
                if entry is None:
                    entry = [psutil.Process(pid), None, None]
                    self._procs[pid] = entry
                cur = self._io_bytes(entry[0])
                if entry[1] is not None and t > entry[2]:
                    delta = max(0, cur - entry[1])
                entry[1], entry[2] = cur, t
            except Exception:
                self._procs.pop(pid, None)
            rows.append(dict(pid=pid, name=self._pname(pid), conns=d["n"], socks=d["n"] + d["udp"], rem=d["rem"],
                             delta=delta))
        pidrate = self._attribute(rows, t)
        groups = {}
        for r in rows:
            g = groups.setdefault(r["name"], dict(name=r["name"], pids=0, conns=0, peers=set(), net_rate=0.0))
            g["pids"] += 1
            g["conns"] += r["conns"]
            g["socks"] = g.get("socks", 0) + r["socks"]
            g["peers"].update(r["rem"].keys())
            g["net_rate"] += pidrate.get(r["pid"], 0.0)
        procs = [dict(name=g["name"], pids=g["pids"], conns=g["conns"], peers=len(g["peers"]),
                      net_rate=g["net_rate"]) for g in groups.values()]
        procs.sort(key=lambda p: (-p["net_rate"], -p["conns"]))
        for e in est:
            e["act"] = pidrate.get(e["pid"], 0.0)
        est.sort(key=lambda e: (-e["act"], e["proc"].lower(), e["rip"]))
        remotes = sorted(((ip, v["n"], sorted(v["procs"])) for ip, v in rem.items()), key=lambda x: -x[1])
        with self.lock:
            self.conn = SimpleNamespace(updated=time.time(), error=None, states=states, est=est, listen=listen,
                                        procs=procs, remotes=remotes, total=len(conns))

    def _attribute(self, rows, t):
        with self.lock:
            inc = self._included()
            rx = sum(self.sess[n][0] for n in inc if n in self.sess)
            tx = sum(self.sess[n][1] for n in inc if n in self.sess)
            last, self._att = self._att, (rx, tx, t)
        if last is None:
            return {}
        d_rx, d_tx = max(0, rx - last[0]), max(0, tx - last[1])
        dt = max(1e-3, t - last[2])
        if d_rx + d_tx <= 0:
            return {}
        w = [float(r["delta"] or 0) for r in rows]
        tot = sum(w)
        if tot <= 0:
            w = [float(r["socks"]) for r in rows]
            tot = sum(w)
        agg, dagg, pidrate = {}, {}, {}
        if tot <= 0:
            agg["(unattributed)"] = [d_rx, d_tx]
        else:
            for r, wi in zip(rows, w):
                if wi <= 0:
                    continue
                f = wi / tot
                prx, ptx = d_rx * f, d_tx * f
                a = agg.setdefault(r["name"], [0.0, 0.0])
                a[0] += prx
                a[1] += ptx
                pidrate[r["pid"]] = (prx + ptx) / dt
                n_rem = sum(r["rem"].values())
                for ip, cnt in (r["rem"].items() if n_rem else ()):
                    dd = dagg.setdefault(ip, [0.0, 0.0])
                    dd[0] += prx * cnt / n_rem
                    dd[1] += ptx * cnt / n_rem
        now = time.time()
        with self.lock:
            for name, (a, b) in agg.items():
                u = self.app_usage.setdefault(name, dict(rx=0.0, tx=0.0, first=now, last=now))
                u["rx"] += a
                u["tx"] += b
                u["last"] = now
            for ip, (a, b) in dagg.items():
                v = self.dest_usage.setdefault(ip, [0.0, 0.0])
                v[0] += a
                v[1] += b
            if len(self.dest_usage) > 2500:
                keep = sorted(self.dest_usage.items(), key=lambda kv: -(kv[1][0] + kv[1][1]))[:1500]
                self.dest_usage = dict(keep)
        self.store.add_apps(agg)
        return pidrate

    def start_speedtest(self):
        with self.lock:
            if self.speed["state"] == "running":
                self.speed_cancel.set()
                return "cancelling"
        threading.Thread(target=self._speed_run, daemon=True).start()
        return "started"

    def _speed_set(self, **kw):
        with self.lock:
            self.speed.update(kw)

    def _speed_run(self):
        cancel = self.speed_cancel
        cancel.clear()
        self._speed_set(state="running", phase="latency", dl=None, ul=None, lat=None, jit=None, live=0.0,
                        progress=0.0, error=None, server="Cloudflare")
        t_begin = time.time()
        try:
            lats, dl_url, up_url = [], SPEED_DL, SPEED_UP
            for i in range(6):
                if cancel.is_set():
                    raise RuntimeError("cancelled")
                t0 = time.perf_counter()
                try:
                    with urllib.request.urlopen(urllib.request.Request(SPEED_LAT, headers=UA), timeout=6) as r:
                        r.read(16)
                    lats.append((time.perf_counter() - t0) * 1000.0)
                except Exception:
                    if i == 0:
                        break
            if not lats:
                dl_url, up_url = SPEED_FALLBACK_DL, None
                self._speed_set(server="tele2 (download only)")
                ms = tcp_ping("speedtest.tele2.net", 80, 4)
                lats = [ms] if ms else []
            lat = min(lats) if lats else None
            jit = (sum(abs(lats[i] - lats[i - 1]) for i in range(1, len(lats))) / (len(lats) - 1)) if len(lats) > 1 else 0.0
            self._speed_set(lat=lat, jit=jit)
            idle = []
            for _ in range(5):
                idle.append(tcp_ping(SPEED_PING_HOST, SPEED_PING_PORT, 1.5))
                time.sleep(0.15)
            idle_ms = median(idle)
            self._speed_loaded = {}
            dl = self._speed_phase("download", dl_url, None, SPEED_DL_SECONDS, 4, SPEED_DL_CAP)
            self._speed_set(dl=dl)
            ul = None
            if up_url:
                ul = self._speed_phase("upload", up_url, b"\x00" * 500000, SPEED_UL_SECONDS, 4, SPEED_UL_CAP)
                self._speed_set(ul=ul)
            if dl is None and ul is None:
                raise RuntimeError("no connection to speed servers")
            load_dl, load_ul = median(self._speed_loaded.get("download", [])), median(self._speed_loaded.get("upload", []))
            incs = [x - idle_ms for x in (load_dl, load_ul) if x is not None and idle_ms is not None]
            bloat = max(incs) if incs else None
            grade = bloat_grade(max(0.0, bloat)) if bloat is not None else None
            with self.lock:
                self.speed["results"].insert(0, dict(at=time.time(), dl=dl, ul=ul, lat=lat, jit=jit,
                                                     server=self.speed["server"], idle=idle_ms, load_dl=load_dl,
                                                     load_ul=load_ul, bloat=bloat, grade=grade))
                del self.speed["results"][10:]
            self._speed_set(state="done", phase="", live=0.0, progress=1.0)
            self.event("ok", "Speed test: ↓ %s  ↑ %s  ping %s ms%s" % (
                fmt_rate(dl, True), fmt_rate(ul, True) if ul else "n/a", fmt_ms(lat),
                "  bufferbloat %s" % grade if grade else ""))
        except Exception as e:
            msg = str(e) or e.__class__.__name__
            self._speed_set(state="error" if msg != "cancelled" else "idle", phase="", live=0.0, error=msg[:80])
            if msg != "cancelled":
                self.event("warn", "Speed test failed: %s (%.0fs)" % (msg[:60], time.time() - t_begin))

    def _speed_phase(self, kind, url, payload, seconds, workers, cap):
        cancel = self.speed_cancel
        counter, cl = [0], threading.Lock()
        t0 = time.time()
        deadline = t0 + seconds

        def dl_worker():
            while time.time() < deadline and not cancel.is_set() and counter[0] < cap:
                try:
                    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=8) as r:
                        while time.time() < deadline and not cancel.is_set() and counter[0] < cap:
                            ch = r.read(65536)
                            if not ch:
                                break
                            with cl:
                                counter[0] += len(ch)
                except Exception:
                    time.sleep(0.3)

        def ul_worker():
            hdr = dict(UA)
            hdr["Content-Type"] = "application/octet-stream"
            while time.time() < deadline and not cancel.is_set() and counter[0] < cap:
                try:
                    req = urllib.request.Request(url, data=payload, method="POST", headers=hdr)
                    with urllib.request.urlopen(req, timeout=10) as r:
                        r.read(64)
                    with cl:
                        counter[0] += len(payload)
                except Exception:
                    time.sleep(0.3)

        loaded = []
        self._speed_loaded[kind] = loaded

        def pinger():
            while time.time() < deadline and not cancel.is_set():
                ms = tcp_ping(SPEED_PING_HOST, SPEED_PING_PORT, 1.0)
                if ms is not None and time.time() - t0 > 0.5:
                    loaded.append(ms)
                time.sleep(0.2)

        ths = [threading.Thread(target=dl_worker if kind == "download" else ul_worker, daemon=True)
               for _ in range(workers)]
        for th in ths:
            th.start()
        threading.Thread(target=pinger, daemon=True).start()
        last_c, last_t, mark = 0, t0, None
        while time.time() < deadline and not cancel.is_set() and any(th.is_alive() for th in ths):
            time.sleep(0.25)
            now, c = time.time(), counter[0]
            self._speed_set(phase=kind, live=max(0.0, (c - last_c) / max(1e-3, now - last_t)),
                            progress=min(1.0, (now - t0) / seconds))
            last_c, last_t = c, now
            if mark is None and now - t0 >= 1.0:
                mark = (now, c)
            if c == 0 and now - t0 > 3.0:
                deadline = 0
                break
        if cancel.is_set():
            raise RuntimeError("cancelled")
        now, c = time.time(), counter[0]
        if c <= 0:
            return None
        if mark and now - mark[0] > 0.5 and c > mark[1]:
            return (c - mark[1]) / (now - mark[0])
        return c / max(1e-3, now - t0)

    def start_trace(self, host=None):
        with self.lock:
            if self.trace["running"]:
                return False
        threading.Thread(target=self._trace_run, args=(host or "1.1.1.1",), daemon=True).start()
        return True

    def _trace_run(self, host):
        with self.lock:
            self.trace.update(running=True, host=host, lines=[], started=time.time())

        def add(line):
            with self.lock:
                self.trace["lines"].append(line)
                del self.trace["lines"][:-60]
        try:
            if IS_WIN:
                args = ["tracert", "-d", "-h", "20", "-w", "800", host]
            elif shutil.which("traceroute"):
                args = ["traceroute", "-n", "-m", "20", "-w", "1", host]
            elif shutil.which("tracepath"):
                args = ["tracepath", "-n", host]
            else:
                add("traceroute / tracepath not found on this system")
                return
            p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 creationflags=0x08000000 if IS_WIN else 0)
            t0 = time.time()
            for raw in iter(p.stdout.readline, b""):
                line = raw.decode("utf-8", "replace").rstrip()
                if line.strip():
                    add(line)
                if self.stop.is_set() or time.time() - t0 > 90:
                    p.kill()
                    break
            p.wait(timeout=5)
        except Exception as e:
            add("error: %s" % str(e)[:60])
        finally:
            with self.lock:
                self.trace["running"] = False

    @staticmethod
    def _alert_state():
        return dict(status=None, pending=None, pending_t=0.0, cnt=0, ip=None, pri="?", up=None, bssid=None, sig_low=False,
                    lat_hi=False, loss_hi=False, rate_n=0, rate_hi=False, caps=set(), day=date.today(), apps=set(),
                    health_t=None, down_since=None, down_kind="OFFLINE")

    def _alert_loop(self):
        st = self._alert_state()
        self.stop.wait(8)
        while not self.stop.is_set():
            try:
                self._alert_tick(st)
            except Exception as e:
                self.errors["alerts"] = str(e)[:80]
            self.stop.wait(self._iv(3, 6))

    def _alert_tick(self, st):
        s = self.snapshot(max_age=2.5)
        new = s.status[0]
        now = time.time()
        down_states = ("OFFLINE", "NO LINK")
        if st["health_t"] is not None and new != "STARTING":
            net = [p for p in s.pings if p.role == "net" and p.avg is not None]
            dt = min(now - st["health_t"], 15.0)
            self.store.add_health(dt, dt if new in down_states else 0.0,
                                  sum(p.avg for p in net) / len(net) if net else None)
        st["health_t"] = now
        if new != st["pending"]:
            st["pending_t"] = now
        st["cnt"] = st["cnt"] + 1 if new == st["pending"] else 1
        st["pending"] = new
        if st["cnt"] >= 3 and new != st["status"]:
            old = st["status"]
            st["status"] = new
            if new in down_states and old not in down_states:
                st["down_since"], st["down_kind"] = st["pending_t"], new
            lasted = ""
            if old in down_states and new not in down_states and st["down_since"]:
                self.store.add_outage(st["down_since"], now, st["down_kind"])
                lasted = " after %s" % fmt_dur(now - st["down_since"])
                st["down_since"] = None
            if old is not None:
                if new == "OFFLINE":
                    self.event("crit", "Internet is DOWN")
                elif new == "NO LINK":
                    self.event("crit", "No active network link")
                elif new == "DEGRADED":
                    self.event("warn", "Connection degraded (high latency or packet loss)" if not lasted
                               else "Connection restored but degraded" + lasted)
                elif new == "ONLINE":
                    self.event("ok", "Back online" + lasted)
        ip = (s.pubip or {}).get("ip")
        if ip and st["ip"] and ip != st["ip"]:
            self.event("info", "Public IP changed: %s → %s" % (st["ip"], ip))
        if ip:
            st["ip"] = ip
        if st["pri"] != "?" and s.primary != st["pri"]:
            self.event("info", "Primary adapter: %s → %s" % (st["pri"] or "none", s.primary or "none"))
        st["pri"] = s.primary
        up = set(r["name"] for r in s.ifaces if r["up"] and r["kind"] != "Loopback")
        if st["up"] is not None:
            for n in sorted(up - st["up"]):
                self.event("info", "Adapter up: %s" % n)
            for n in sorted(st["up"] - up):
                self.event("info", "Adapter down: %s" % n)
        st["up"] = up
        w = s.wifi
        if w:
            b = w.get("BSSID", "")
            if st["bssid"] and b and b != st["bssid"]:
                self.event("info", "Wi-Fi roamed to %s (%s)" % (b, w.get("SSID", "")))
            st["bssid"] = b or st["bssid"]
            try:
                pct = int(w.get("Signal", "0%").strip("% "))
                if pct < 25 and not st["sig_low"]:
                    st["sig_low"] = True
                    self.event("warn", "Weak Wi-Fi signal (%d%%)" % pct)
                elif pct > 40:
                    st["sig_low"] = False
            except ValueError:
                pass
        net = [p for p in s.pings if p.role == "net" and p.n]
        recent = [x for p in net for x in p.hist[-5:] if x is not None]
        if recent:
            avg = sum(recent) / len(recent)
            if avg > self.opts.alert_latency and not st["lat_hi"]:
                st["lat_hi"] = True
                self.event("warn", "High latency: %.0f ms" % avg)
            elif avg < self.opts.alert_latency * 0.6:
                st["lat_hi"] = False
        if net:
            loss = max(p.loss for p in net)
            if loss >= 20 and not st["loss_hi"]:
                st["loss_hi"] = True
                self.event("warn", "Packet loss: %.0f%%" % loss)
            elif loss < 5:
                st["loss_hi"] = False
        lim = self.opts.alert_rate * 1024 * 1024
        if lim > 0:
            if s.rx > lim or s.tx > lim:
                st["rate_n"] += 1
                if st["rate_n"] >= 5 and not st["rate_hi"]:
                    st["rate_hi"] = True
                    self.event("warn", "Sustained high traffic: ↓ %s  ↑ %s" % (fmt_rate(s.rx), fmt_rate(s.tx)))
            else:
                st["rate_n"], st["rate_hi"] = 0, False
        lim_app = getattr(self.opts, "alert_app", 0) * 1024 * 1024
        if lim_app > 0:
            for a in s.apps:
                if a["name"] != "(unattributed)" and a["rx"] + a["tx"] >= lim_app and a["name"] not in st["apps"]:
                    st["apps"].add(a["name"])
                    self.event("warn", "%s used %s this session" % (a["name"], fmt_bytes(a["rx"] + a["tx"])))
        if st["day"] != date.today():
            st["day"], st["caps"] = date.today(), set()
        h = s.hist
        for label, used, cap in (("Daily", sum(h.today), self.opts.daily_cap), ("Monthly", sum(h.month), self.opts.monthly_cap)):
            if cap > 0:
                frac = used / (cap * 1e9)
                for thr, lvl in ((1.0, "crit"), (0.8, "warn")):
                    key = (label, thr)
                    if frac >= thr and key not in st["caps"]:
                        st["caps"].add(key)
                        self.event(lvl, "%s data usage at %d%% of %.1f GB cap" % (label, int(frac * 100), cap))
                        break

    LOG_COLUMNS = ["time", "down_Mbps", "up_Mbps", "session_down_MB", "session_up_MB", "status", "avg_latency_ms",
                   "max_packet_loss_pct", "gateway_ms", "dns_ms", "adapter", "wifi_ssid", "wifi_signal_pct",
                   "public_ip", "top_app"]

    def _log_row(self, s):
        net = [p for p in s.pings if p.role == "net" and p.avg is not None]
        gw = next((p for p in s.pings if p.role == "gw"), None)
        dns = [d["last"] for d in s.dns if d["last"] is not None]
        top = max(s.conn.procs, key=lambda p: p["net_rate"], default=None)
        mb = 1048576.0
        return [datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "%.2f" % (s.rx * 8 / 1e6), "%.2f" % (s.tx * 8 / 1e6),
                "%.2f" % (s.tot_rx / mb), "%.2f" % (s.tot_tx / mb), s.status[0],
                "%.1f" % (sum(p.avg for p in net) / len(net)) if net else "",
                "%.0f" % max([p.loss for p in s.pings if p.role == "net"] or [0]),
                "%.1f" % gw.last if gw and isinstance(gw.last, float) else "",
                "%.1f" % (sum(dns) / len(dns)) if dns else "",
                s.primary or "", (s.wifi or {}).get("SSID", ""), (s.wifi or {}).get("Signal", "").strip("%"),
                (s.pubip or {}).get("ip") or "", top["name"] if top and top["net_rate"] > 0 else ""]

    def _log_loop(self):
        daily = self.opts.log == "__daily__"
        cur, f, w, warned = None, None, None, False
        try:
            while not self.stop.is_set():
                try:
                    path = (os.path.join(self.store.dir, "csv", "netpulse-%s.csv" % date.today().isoformat())
                            if daily else self.opts.log)
                    if path != cur:
                        if f:
                            f.close()
                        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
                        new = not os.path.exists(path) or os.path.getsize(path) == 0
                        f = open(path, "a", newline="", encoding="utf-8-sig" if new else "utf-8")
                        w, cur = csv.writer(f), path
                        if new:
                            w.writerow(self.LOG_COLUMNS)
                    w.writerow(self._log_row(self.snapshot(max_age=2.5)))
                    f.flush()
                    warned = False
                except Exception as e:
                    if not warned:
                        self.event("warn", "CSV log write failed: %s" % str(e)[:60])
                        warned = True
                    try:
                        if f:
                            f.close()
                    except Exception:
                        pass
                    f, cur = None, None
                self.stop.wait(self.opts.log_interval)
        finally:
            if f:
                f.close()

    def snapshot(self, max_age=0.0):
        c = self._snap_cache
        if max_age and c and time.time() - c[0] < max_age:
            return c[1]
        s = self._build_snapshot()
        self._snap_cache = (time.time(), s)
        return s

    def _build_snapshot(self):
        with self.lock:
            inc = self._included()
            now = time.time()
            s = SimpleNamespace()
            s.now, s.start, s.elapsed = now, self.start_time, max(1e-6, now - self.start_time)
            s.version, s.eco, s.interval = self.version, self.eco, self.cur_interval()
            s.wifi_sig = list(self.wifi_sig)
            s.rx, s.tx, s.prx, s.ptx = self.cur
            s.peak_rx, s.peak_tx = self.peak_rx, self.peak_tx
            s.h_rx, s.h_tx = list(self.h_rx), list(self.h_tx)
            tot, boot, err, rows = [0, 0, 0, 0], [0, 0], [0, 0, 0, 0], []
            prev = self.prev or {}
            for name, d in self.ifaces.items():
                r = self.rates.get(name, (0, 0, 0, 0))
                ss = self.sess[name] if name in self.sess else [0, 0, 0, 0]
                c = prev.get(name)
                row = dict(d)
                row.update(rx=r[0], tx=r[1], s_rx=ss[0], s_tx=ss[1], included=name in inc,
                           primary=name == self.primary, hist=list(self.if_hist[name]) if name in self.if_hist else [],
                           boot_rx=c.bytes_recv if c else 0, boot_tx=c.bytes_sent if c else 0,
                           errin=c.errin if c else 0, errout=c.errout if c else 0,
                           dropin=c.dropin if c else 0, dropout=c.dropout if c else 0)
                rows.append(row)
                if name in inc:
                    for i in range(4):
                        tot[i] += ss[i]
                    boot[0] += row["boot_rx"]; boot[1] += row["boot_tx"]
                    err[0] += row["errin"]; err[1] += row["errout"]
                    err[2] += row["dropin"]; err[3] += row["dropout"]
            s.tot_rx, s.tot_tx, s.tot_prx, s.tot_ptx = tot
            s.boot_rx, s.boot_tx = boot
            s.errin, s.errout, s.dropin, s.dropout = err
            s.ifaces, s.primary = rows, self.primary
            s.pri = next((r for r in rows if r["primary"]), None)
            s.cfg = self.netcfg.get(self.primary, {}) if self.primary else {}
            s.wifi, s.pubip = self.wifi, self.pubip
            s.public_ip_on, s.show_virtual = self.public_ip_on, self.show_virtual
            s.pings = [t.stats() for t in self.targets]
            s.conn, s.conn_check = self.conn, self.conn_check
            s.dns = []
            for sv in self.dns_order:
                d = self.dns.get(sv)
                if d:
                    h = list(d["hist"])
                    ok = [x for x in h if x is not None]
                    s.dns.append(dict(server=sv, sys=d["sys"], last=h[-1] if h else None, n=len(h),
                                      avg=(sum(ok) / len(ok)) if ok else None,
                                      fail=100.0 * (len(h) - len(ok)) / len(h) if h else 0.0, hist=h))
            procmap = {p["name"]: p for p in self.conn.procs}
            apps = []
            for name, u in self.app_usage.items():
                p = procmap.get(name)
                apps.append(dict(name=name, rx=u["rx"], tx=u["tx"], first=u["first"], last=u["last"],
                                 conns=p["conns"] if p else 0, pids=p["pids"] if p else 0,
                                 rate=p["net_rate"] if p else 0.0))
            apps.sort(key=lambda a: -(a["rx"] + a["tx"]))
            s.apps, s.app_map = apps, {a["name"]: a for a in apps}
            s.lan = [dict(d, name=self.lan_name(d["ip"])) for d in self.lan]
            s.dests = [(ip, v[0], v[1]) for ip, v in
                       sorted(self.dest_usage.items(), key=lambda kv: -(kv[1][0] + kv[1][1]))[:80]]
            s.speed = dict(self.speed)
            s.speed["results"] = list(self.speed["results"])
            s.trace = dict(self.trace)
            s.trace["lines"] = list(self.trace["lines"])
            s.events = list(self.events)[:60]
            s.self_cpu, s.self_mem = self.self_cpu, self.self_mem
            s.errors = dict(self.errors)
            s.hostname = self.hostname
            s.hostn = socket.gethostname()
            s.vpn = any(r["kind"] == "VPN" and r["up"] for r in rows)
            s.ipv6 = any(p.role == "ipv6" and any(x is not None for x in p.hist[-3:]) for p in s.pings)
            s.status = self._status(s, inc)
            s.logging = self.opts.log
            s.store_on, s.store_err = self.store.enabled, self.store.err
        s.hist = self.store.summary()
        s.diag = diagnose(s)
        return s

    @staticmethod
    def _status(s, inc):
        if not inc:
            return ("NO LINK", C_BAD)
        net = [p for p in s.pings if p.role == "net" and p.hist]
        if not net:
            return ("STARTING", C_DIM)
        if all(all(x is None for x in p.hist[-3:]) for p in net):
            return ("OFFLINE", C_BAD)
        avgs = [p.avg for p in net if p.avg is not None]
        loss = max(p.loss for p in net)
        if loss > 10 or (avgs and sum(avgs) / len(avgs) > 200):
            return ("DEGRADED", C_WARN)
        return ("ONLINE", C_OK)


def diagnose(s):
    if s.status[0] == "NO LINK":
        return ("No active adapter — check cable/Wi-Fi.", C_BAD)
    net = [p for p in s.pings if p.role == "net" and p.n]
    if not net:
        return ("Measuring…", C_DIM)
    gw = [p for p in s.pings if p.role == "gw" and p.n]
    net_ok = any(isinstance(p.last, float) for p in net)
    gw_ok = bool(gw) and isinstance(gw[0].last, float)
    if not net_ok:
        if gw and not gw_ok:
            return ("Router unreachable — check Wi-Fi/cable.", C_BAD)
        if gw_ok:
            return ("Router OK, internet down (ISP issue).", C_BAD)
        return ("Internet unreachable.", C_BAD)
    cc = s.conn_check
    if cc and cc["state"] == "captive":
        return ("Captive portal — log in via browser.", C_WARN)
    dns = [d for d in s.dns if d["n"]]
    if dns and all(d["last"] is None for d in dns):
        return ("DNS servers not answering.", C_WARN)
    if s.status[0] == "DEGRADED":
        return ("Connected, but slow / losing packets.", C_WARN)
    return ("All good — connection is healthy.", C_OK)


class Fit:
    def __init__(self, fn):
        self.fn = fn

    def __rich_console__(self, console, options):
        w, h = options.max_width, options.height or 12
        try:
            out = self.fn(w, h)
        except Exception as e:
            out = Text("render error: %s" % e, style=C_BAD)
        yield from console.render(out, options)


def panel(fn, title, color=None, right=None):
    t = Text.assemble(("● ", color or C_ACC), (title, "bold " + C_TXT))
    sub = Text(right, style=C_DIM) if right else None
    return Panel(Fit(fn), title=t, title_align="left", subtitle=sub, subtitle_align="right",
                 border_style=C_BORDER, box=box.ROUNDED, padding=(0, 1))


def fit_cell(cell, width, align="l"):
    t = cell.copy() if isinstance(cell, Text) else Text(str(cell))
    if t.cell_len > width:
        t.truncate(max(0, width), overflow="ellipsis")
    pad = width - t.cell_len
    if pad > 0:
        if align == "r":
            t = Text(" " * pad) + t
        else:
            t.append(" " * pad)
    return t


def row_text(cells, widths, aligns=None, sep=" "):
    out = Text(no_wrap=True, overflow="crop")
    for i, (c, w) in enumerate(zip(cells, widths)):
        if i:
            out.append(sep)
        out.append_text(fit_cell(c, w, (aligns[i] if aligns else "l")))
    return out


class KV:
    def __init__(self, label_w=9):
        self.rows, self.label_w = [], label_w

    def add_row(self, label, value=""):
        self.rows.append((label, value))

    def text(self, W):
        vw = max(1, W - self.label_w - 1)
        lines = []
        for lab, val in self.rows:
            line = Text(no_wrap=True, overflow="crop")
            lt = lab if isinstance(lab, Text) else Text(str(lab), style=C_DIM)
            line.append_text(fit_cell(lt, self.label_w))
            line.append(" ")
            v = val.copy() if isinstance(val, Text) else Text(str(val))
            if v.cell_len > vw:
                v.truncate(vw, overflow="ellipsis")
            line.append_text(v)
            lines.append(line)
        return lines_to_text(lines)


def kv(label_w: int = 9) -> KV:
    return KV(label_w)


def stack(*items):
    g = Table.grid(expand=True)
    g.add_column()
    for it in items:
        g.add_row(it)
    return g


def lines_to_text(rows) -> Text:
    t = Text(no_wrap=True, overflow="crop")
    for i, r in enumerate(rows):
        if i:
            t.append("\n")
        t.append_text(r)
    return t


def signal_bar(pct: int) -> Text:
    n = max(0, min(5, round(pct / 20)))
    col = C_OK if pct >= 60 else C_WARN if pct >= 35 else C_BAD
    return Text.assemble(("▰" * n, col), ("▱" * (5 - n), C_DIM))


def dim_dash() -> Text:
    return Text("—", style=C_DIM)


def w_chart(snap, bits):
    def build(W, H):
        out = []
        chart_rows = max(0, H - 2)
        if H >= 7:
            n_dl, n_ul = (chart_rows + 1) // 2, chart_rows // 2
        elif H >= 4:
            n_dl = n_ul = 1
        else:
            n_dl = n_ul = 0
        for label, color, grad, hist, cur, peak, tot_n in (
                ("↓ DOWN", C_DL, DL_GRAD, snap.h_rx, snap.rx, snap.peak_rx, n_dl),
                ("↑ UP", C_UL, UL_GRAD, snap.h_tx, snap.tx, snap.peak_tx, n_ul)):
            vis = hist[-W:]
            vmax = max(max(vis) if vis else 0, 16 * 1024) * 1.12
            head = Text(no_wrap=True, overflow="crop")
            head.append(label + "  ", style="bold " + color)
            head.append(fmt_rate(cur, bits), style="bold " + C_HI)
            head.append("   peak %s" % fmt_rate(peak, bits), style=C_DIM)
            right = "scale %s" % fmt_rate(vmax, bits)
            if head.cell_len + len(right) + 2 <= W:
                head.append(" " * (W - head.cell_len - len(right)))
                head.append(right, style=C_DIM)
            out.append(head)
            if tot_n:
                for i, r in enumerate(area_rows(hist, W, tot_n, vmax)):
                    t = 1.0 if tot_n == 1 else 1 - i / (tot_n - 1)
                    out.append(Text(r, style=lerp_hex(grad[0], grad[1], t), no_wrap=True, overflow="crop"))
        return lines_to_text(out)
    return build


def w_stats(snap, bits):
    def build(W, H):
        lw = 11
        cw = max(8, (W - lw - 2) // 2)
        widths, al = [lw, cw, cw], ["l", "r", "r"]

        def row(lab, a, b, la=None, sa=None, sb=None):
            return row_text([Text(lab, style=la or C_DIM), Text(str(a), style=sa or ""), Text(str(b), style=sb or "")],
                            widths, al)
        h = snap.hist
        rows = [
            row("", "↓ DOWN", "↑ UP", sa="bold " + C_DL, sb="bold " + C_UL),
            row("Now", fmt_rate(snap.rx, bits), fmt_rate(snap.tx, bits)),
            row("Average", fmt_rate(snap.tot_rx / snap.elapsed, bits), fmt_rate(snap.tot_tx / snap.elapsed, bits)),
            row("Peak", fmt_rate(snap.peak_rx, bits), fmt_rate(snap.peak_tx, bits)),
            row("Session", fmt_bytes(snap.tot_rx), fmt_bytes(snap.tot_tx), "bold " + C_TXT, "bold " + C_DL, "bold " + C_UL),
            row("Σ Total", fmt_bytes(snap.tot_rx + snap.tot_tx), "", "bold " + C_TXT, "bold " + C_HI),
            row("Today", fmt_bytes(h.today[0]), fmt_bytes(h.today[1])),
            row("Since boot", fmt_bytes(snap.boot_rx), fmt_bytes(snap.boot_tx)),
            row("Packets/s", fmt_int(snap.prx), fmt_int(snap.ptx)),
            row("Err / Drop", "%s / %s" % (fmt_int(snap.errin), fmt_int(snap.dropin)),
                "%s / %s" % (fmt_int(snap.errout), fmt_int(snap.dropout))),
        ]
        return lines_to_text(rows)
    return build


def wifi_dict_rows(t, w, header=True):
    if header:
        t.add_row(Text("Wi-Fi", style="bold " + C_ACC), w.get("SSID", ""))
    t.add_row("BSSID", w.get("BSSID", ""))
    t.add_row("Channel", ("%s · %s" % (w.get("Channel", "?"), w.get("Band", ""))).strip(" ·"))
    t.add_row("Radio", w.get("Radio type", ""))
    try:
        pct = int(w.get("Signal", "0%").strip("% "))
        t.add_row("Signal", Text.assemble(signal_bar(pct), "  %d%%  ≈ %d dBm" % (pct, pct // 2 - 100)))
    except ValueError:
        pass
    t.add_row("Rate", "↓ %s / ↑ %s Mbps" % (w.get("Receive rate (Mbps)", "?"), w.get("Transmit rate (Mbps)", "?")))
    t.add_row("Security", ("%s · %s" % (w.get("Authentication", ""), w.get("Cipher", ""))).strip(" ·"))


def local_rows(snap, with_wifi=True):
    t = kv()
    p = snap.pri
    if not p:
        t.add_row("Status", Text("No active network interface", style=C_BAD))
        return t
    cfg = snap.cfg
    t.add_row("Interface", Text.assemble((p["name"], "bold " + C_TXT), ("  %s" % p["kind"], C_DIM)))
    if p["v4"]:
        a, m = p["v4"][0]
        t.add_row("IPv4", "%s/%s" % (a, prefix_len(m)) if m else a)
    v6 = [x for x in p["v6"] if not x.lower().startswith("fe80")] or p["v6"]
    t.add_row("IPv6", clip(v6[0], 40) if v6 else dim_dash())
    t.add_row("Gateway", cfg.get("gw4") or dim_dash())
    t.add_row("DNS", ", ".join(cfg.get("dns", [])) or dim_dash())
    t.add_row("MAC", p["mac"] or "—")
    link = []
    if p["speed"]:
        link.append("%s Mbps" % fmt_int(p["speed"]))
    if p["duplex"]:
        link.append(p["duplex"])
    if p["mtu"]:
        link.append("MTU %s" % p["mtu"])
    t.add_row("Link", " · ".join(link) or "—")
    if cfg.get("dhcp"):
        t.add_row("DHCP", cfg["dhcp"])
    if cfg.get("profile"):
        t.add_row("Network", "%s (%s)" % (cfg["profile"], cfg.get("category", "")))
    if with_wifi and snap.wifi:
        t.add_row("", "")
        wifi_dict_rows(t, snap.wifi)
    return t


def quality(snap):
    net = [p for p in snap.pings if p.role == "net" and p.n and p.avg is not None]
    if not net:
        return None
    avg = sum(p.avg for p in net) / len(net)
    jit = sum(p.jitter for p in net) / len(net)
    loss = max(p.loss for p in net)
    score = 100.0 - min(45.0, max(0.0, avg - 30.0) * 0.30) - min(25.0, jit * 1.2) - min(40.0, loss * 2.0)
    score = int(max(0, min(100, round(score))))
    label = "Excellent" if score >= 90 else "Good" if score >= 75 else "Fair" if score >= 55 else "Poor" if score >= 30 else "Bad"
    color = C_OK if score >= 75 else C_WARN if score >= 45 else C_BAD
    return score, label, color, avg, jit, loss


def suitability(q):
    _s, _l, _c, avg, jit, loss = q
    return [("Web", 1 if avg < 300 and loss < 5 else 0.5 if avg < 600 and loss < 15 else 0),
            ("Video", 1 if avg < 150 and loss < 2 else 0.5 if avg < 300 and loss < 6 else 0),
            ("Calls", 1 if avg < 150 and jit < 30 and loss < 2 else 0.5 if avg < 250 and jit < 60 and loss < 5 else 0),
            ("Game", 1 if avg < 60 and jit < 15 and loss < 1 else 0.5 if avg < 110 and jit < 30 and loss < 3 else 0)]


def lat_lines(snap, W):
    sw = W - 36
    widths = [10, 7, 5, 5, 5] + ([sw] if sw >= 6 else [])
    al = ["l", "r", "r", "r", "r", "l"]
    head = [Text("RTT ms", style="bold " + C_TXT), Text("last", style=C_DIM), Text("avg", style=C_DIM),
            Text("jit", style=C_DIM), Text("loss", style=C_DIM), ""]
    out = [row_text(head[:len(widths)], widths, al)]
    for p in snap.pings:
        if not p.n and p.role == "gw":
            cells = [Text(p.name, style=C_DIM), Text("n/a", style=C_DIM), dim_dash(), dim_dash(), dim_dash(), ""]
        else:
            last = p.last
            lt = Text("wait", style=C_DIM) if last == "wait" else (
                Text("timeout", style=C_BAD) if last is None else Text(fmt_ms(last), style="bold " + lat_color(last)))
            cells = [Text(clip(p.name, 10), style=C_DIM), lt,
                     Text(fmt_ms(p.avg), style=lat_color(p.avg)) if p.avg is not None else dim_dash(),
                     Text(fmt_ms(p.jitter)) if p.avg is not None else dim_dash(),
                     Text("%.0f%%" % p.loss, style=C_BAD if p.loss > 5 else C_DIM),
                     lat_spark(p.hist, sw) if sw >= 6 else ""]
        out.append(row_text(cells[:len(widths)], widths, al))
    return out


def w_internet(snap, bits):
    def build(W, H):
        ntab = 1 + len(snap.pings)
        avail = max(1, H - ntab)
        txt, col = snap.diag
        extra = Text()
        if snap.ipv6:
            extra.append("  IPv6 ✓", style=C_OK)
        if snap.vpn:
            extra.append("  VPN ●", style=C_ACC)
        ip = snap.pubip
        kvs = {}
        if not snap.public_ip_on:
            kvs["ip"] = ("Public IP", Text.assemble(("lookup off (press i)", C_DIM), extra))
        elif ip is None:
            kvs["ip"] = ("Public IP", Text("looking up…", style=C_DIM))
        elif not ip.get("ip"):
            kvs["ip"] = ("Public IP", Text.assemble(("unavailable", C_BAD), extra))
        else:
            kvs["ip"] = ("Public IP", Text.assemble((ip["ip"], "bold " + C_TXT), extra))
            isp = ip.get("isp", "")
            if isp or ip.get("asn"):
                kvs["isp"] = ("ISP", "%s%s" % (isp, " · AS%s" % ip["asn"] if ip.get("asn") else ""))
            loc = ", ".join(x for x in (ip.get("city"), ip.get("country")) if x)
            if loc:
                kvs["loc"] = ("Location", loc + (" · %s" % ip["tz"] if ip.get("tz") else ""))
        cc = snap.conn_check
        if cc:
            kvs["acc"] = ("Access", {"ok": Text("internet OK  %s ms" % fmt_ms(cc["ms"]), style=C_OK),
                                     "captive": Text("captive portal!", style=C_WARN),
                                     "fail": Text("no HTTP access", style=C_BAD)}[cc["state"]])
        q = quality(snap)
        if q:
            sc, lab, qc = q[0], q[1], q[2]
            line = Text.assemble(signal_bar(sc), ("  %d " % sc, "bold " + qc), (lab, qc))
            if W >= 38:
                line.append("  MOS %.1f" % mos_score(q[3], q[4], q[5]), style=C_DIM)
            if W >= 62:
                good = Text("   ")
                for nm, v in suitability(q):
                    good.append("%s " % nm, style=C_DIM)
                    good.append("✓ " if v == 1 else "~ " if v else "✗ ", style=C_OK if v == 1 else C_WARN if v else C_BAD)
                line.append_text(good)
            kvs["q"] = ("Quality", line)
        priority = ["diag", "ip", "q", "isp", "acc", "loc"]
        order = ["diag", "q", "ip", "isp", "loc", "acc"]
        keep = set(priority[:avail])
        out = []
        for key in order:
            if key not in keep:
                continue
            if key == "diag":
                out.append(Text.assemble(("● ", col), (clip(txt, W - 2), "bold " + col), no_wrap=True, overflow="crop"))
            elif key in kvs:
                k = KV()
                k.add_row(*kvs[key])
                out.append(k.text(W))
        out += lat_lines(snap, W)
        return lines_to_text(out)
    return build


def w_talkers(snap, bits, with_bar=True):
    def build(W, H):
        c = snap.conn
        if c.error:
            return Text(c.error, style=C_WARN)
        if not c.procs:
            return Text("Waiting for connection data…", style=C_DIM)
        t = Table(box=None, show_header=True, header_style="bold " + C_DIM, pad_edge=False, expand=True,
                  padding=(0, 1))
        t.add_column("App", no_wrap=True, overflow="ellipsis", ratio=3, style=C_TXT)
        t.add_column("Conn", justify="right", no_wrap=True)
        t.add_column("Session", justify="right", no_wrap=True, style=C_ACC)
        t.add_column("Now ≈", justify="right", no_wrap=True)
        bar = with_bar and W >= 56
        if bar:
            t.add_column("", no_wrap=True, width=8)
        top = max([p["net_rate"] for p in c.procs] + [1])
        for p in c.procs[:max(1, H - 1)]:
            a = snap.app_map.get(p["name"])
            row = [p["name"], str(p["conns"]), fmt_bytes(a["rx"] + a["tx"]) if a else "—",
                   fmt_rate(p["net_rate"], bits) if p["net_rate"] else Text("—", style=C_DIM)]
            if bar:
                row.append(hbar(p["net_rate"] / top, 8, C_DL))
            t.add_row(*row)
        return t
    return build


def app_rows(snap, ui, mon):
    if ui.scope == 0:
        rows = [dict(name=a["name"], rx=a["rx"], tx=a["tx"], conns=a["conns"], rate=a["rate"], last=a["last"])
                for a in snap.apps]
    else:
        tot = mon.store.app_totals(SCOPE_DAYS[ui.scope])
        rows = []
        for k, v in tot.items():
            live = snap.app_map.get(k)
            rows.append(dict(name=k, rx=v[0], tx=v[1], conns=live["conns"] if live else 0,
                             rate=live["rate"] if live else 0.0, last=None))
    q = ui.filter.strip().lower()
    if q:
        rows = [r for r in rows if all(tk in r["name"].lower() for tk in q.split())]
    key = APP_SORTS[ui.app_sort % len(APP_SORTS)]
    if key == "down":
        rows.sort(key=lambda r: -r["rx"])
    elif key == "up":
        rows.sort(key=lambda r: -r["tx"])
    elif key == "name":
        rows.sort(key=lambda r: r["name"].lower())
    else:
        rows.sort(key=lambda r: -(r["rx"] + r["tx"]))
    return rows


def w_apps(snap, ui, mon, bits):
    def build(W, H):
        rows = app_rows(snap, ui, mon)
        if not rows:
            return Text("Collecting data… per-app usage appears after a few seconds of traffic."
                        if ui.scope == 0 else "No stored app usage for this period yet.", style=C_DIM)
        t = Table(box=None, show_header=True, header_style="bold " + C_DIM, pad_edge=False, expand=True,
                  padding=(0, 1))
        t.add_column("#", justify="right", no_wrap=True, style=C_DIM, width=3)
        t.add_column("App", no_wrap=True, overflow="ellipsis", ratio=3)
        t.add_column("↓ Down", justify="right", no_wrap=True, style=C_DL)
        t.add_column("↑ Up", justify="right", no_wrap=True, style=C_UL)
        t.add_column("Total", justify="right", no_wrap=True, style="bold " + C_TXT)
        bar = W >= 66
        if bar:
            t.add_column("Share", no_wrap=True, width=15)
        if W >= 82:
            t.add_column("Now ≈", justify="right", no_wrap=True)
        if W >= 96:
            t.add_column("Conn", justify="right", no_wrap=True, style=C_DIM)
        if W >= 112 and ui.scope == 0:
            t.add_column("Last active", justify="right", no_wrap=True, style=C_DIM)
        total = sum(r["rx"] + r["tx"] for r in rows) or 1.0
        maxr = max(1, H - 1)
        ui.total_rows = len(rows)
        ui.scroll = max(0, min(ui.scroll, max(0, len(rows) - maxr)))
        for i, r in enumerate(rows[ui.scroll:ui.scroll + maxr], ui.scroll + 1):
            tot = r["rx"] + r["tx"]
            share = tot / total
            ghost = r["name"] == "(unattributed)"
            name = Text(r["name"], style=C_DIM if ghost else ("bold " + C_TXT if i <= 3 else C_TXT))
            row = [str(i), name, fmt_bytes(r["rx"]), fmt_bytes(r["tx"]), fmt_bytes(tot)]
            if bar:
                row.append(Text.assemble(hbar(share, 9, C_DL if i > 3 else C_OK), (" %3d%%" % round(share * 100), C_DIM)))
            if W >= 82:
                row.append(fmt_rate(r["rate"], bits) if r["rate"] else Text("—", style=C_DIM))
            if W >= 96:
                row.append(str(r["conns"]) if r["conns"] else "—")
            if W >= 112 and ui.scope == 0:
                ago = time.time() - r["last"] if r["last"] else None
                row.append(fmt_ago(ago) if ago is not None else "—")
            t.add_row(*row)
        return t
    return build


def w_dests(snap, ui, bits):
    def build(W, H):
        if ui.scope != 0:
            return Text("Destinations are tracked per session\n(press m to return to Session).", style=C_DIM)
        if not snap.dests:
            return Text("Collecting data…", style=C_DIM)
        agg = {}
        for ip, rx, tx in snap.dests:
            host = snap.hostname(ip)
            key = domain_of(host) if host else ip
            a = agg.setdefault(key, [0.0, 0.0])
            a[0] += rx
            a[1] += tx
        rows = sorted(agg.items(), key=lambda kv: -(kv[1][0] + kv[1][1]))
        top = max(rows[0][1][0] + rows[0][1][1], 1.0)
        t = Table.grid(padding=(0, 1), expand=True)
        t.add_column(no_wrap=True, overflow="ellipsis", ratio=1)
        t.add_column(justify="right", no_wrap=True, style="bold " + C_TXT)
        if W >= 40:
            t.add_column(no_wrap=True, width=8)
        for name, (rx, tx) in rows[:max(1, H)]:
            row = [Text(name, style=C_TXT), fmt_bytes(rx + tx)]
            if W >= 40:
                row.append(hbar((rx + tx) / top, 8, C_UL))
            t.add_row(*row)
        return t
    return build


def w_app_summary(snap, ui, mon):
    def build(W, H):
        rows = app_rows(snap, ui, mon)
        total = sum(r["rx"] + r["tx"] for r in rows) or 0.0
        t = kv()
        t.add_row("Scope", Text(SCOPES[ui.scope] + (" (since %s)" % fmt_clock(snap.start) if ui.scope == 0 else ""),
                                style="bold " + C_TXT))
        t.add_row("Apps", fmt_int(len([r for r in rows if r["name"] != "(unattributed)"])))
        t.add_row("↓ / ↑", Text.assemble((fmt_bytes(sum(r["rx"] for r in rows)), C_DL), "  ",
                                         (fmt_bytes(sum(r["tx"] for r in rows)), C_UL)))
        real = [r for r in rows if r["name"] != "(unattributed)"]
        if real and total > 0:
            real.sort(key=lambda r: -(r["rx"] + r["tx"]))
            top = real[0]
            t.add_row("Top app", Text.assemble((clip(top["name"], 18), "bold " + C_OK),
                                               ("  %d%%" % round((top["rx"] + top["tx"]) / total * 100), C_DIM)))
            top3 = sum(r["rx"] + r["tx"] for r in real[:3])
            t.add_row("Top 3", "%d%% of traffic" % round(top3 / total * 100))
        un = next((r for r in rows if r["name"] == "(unattributed)"), None)
        if un and total > 0:
            t.add_row("Unattrib.", "%d%%" % round((un["rx"] + un["tx"]) / total * 100))
        note = Text("Estimated: the real bytes seen on your adapters are split between apps by their I/O "
                    "activity. Totals are exact, the per-app split is an approximation.", style=C_DIM)
        return stack(t.text(W), Text(""), note)
    return build


def conn_filtered(snap, ui):
    rows = list(snap.conn.est)
    q = ui.filter.strip().lower()
    if q:
        toks = q.split()
        out = []
        for e in rows:
            hay = " ".join([e["proc"], e["rip"], snap.hostname(e["rip"]), str(e["rport"]), service_name(e["rport"]),
                            e["state"], e["proto"]]).lower()
            if all(tk in hay for tk in toks):
                out.append(e)
        rows = out
    key = SORTS[ui.sort % len(SORTS)]
    if key == "process":
        rows.sort(key=lambda e: (e["proc"].lower(), e["rip"]))
    elif key == "remote":
        rows.sort(key=lambda e: (snap.hostname(e["rip"]) or e["rip"]).lower())
    elif key == "port":
        rows.sort(key=lambda e: e["rport"])
    elif key == "state":
        rows.sort(key=lambda e: (e["state"], e["proc"].lower()))
    return rows


def w_conn_table(snap, ui, bits):
    def build(W, H):
        c = snap.conn
        if c.error:
            return Text(c.error, style=C_WARN)
        t = Table(box=None, show_header=True, header_style="bold " + C_DIM, pad_edge=False, expand=True,
                  padding=(0, 1))
        maxr = max(1, H - 1)
        if ui.listen_view:
            t.add_column("Process", no_wrap=True, overflow="ellipsis", ratio=2, style=C_TXT)
            t.add_column("Proto", no_wrap=True, style=C_DIM)
            t.add_column("Address", no_wrap=True, overflow="ellipsis", ratio=2, style=C_DIM)
            t.add_column("Port", justify="right", no_wrap=True, style=C_ACC)
            t.add_column("Service", no_wrap=True, style=C_ACC)
            q = ui.filter.strip().lower()
            rows = sorted(c.listen, key=lambda x: x[2])
            if q:
                rows = [r for r in rows if all(tk in (" ".join(map(str, r)) + service_name(r[2])).lower() for tk in q.split())]
            ui.total_rows = len(rows)
            ui.scroll = max(0, min(ui.scroll, max(0, len(rows) - maxr)))
            for proto, ip, port, name in rows[ui.scroll:ui.scroll + maxr]:
                exposed = ip in ("0.0.0.0", "::", "")
                t.add_row(name, proto, Text(ip or "*", style=C_WARN if exposed else C_DIM), str(port), service_name(port))
            return t if rows else Text("No listening sockets match.", style=C_DIM)
        if not c.est:
            return Text("No active outbound connections (or still scanning)…", style=C_DIM)
        t.add_column("Process", no_wrap=True, overflow="ellipsis", ratio=2, style=C_TXT)
        t.add_column("Proto", no_wrap=True, style=C_DIM)
        if W >= 90:
            t.add_column("Local", no_wrap=True, overflow="ellipsis", ratio=2, style=C_DIM)
        t.add_column("Remote", no_wrap=True, overflow="ellipsis", ratio=4)
        t.add_column("Service", no_wrap=True, style=C_ACC)
        t.add_column("State", no_wrap=True)
        rows = conn_filtered(snap, ui)
        ui.total_rows = len(rows)
        ui.scroll = max(0, min(ui.scroll, max(0, len(rows) - maxr)))
        if not rows:
            return Text("No connections match the filter.", style=C_DIM)
        for e in rows[ui.scroll:ui.scroll + maxr]:
            host = snap.hostname(e["rip"])
            remote = Text(host or e["rip"], style=C_TXT)
            if host:
                remote.append("  %s" % e["rip"], style=C_DIM)
            row = [e["proc"], e["proto"]]
            if W >= 90:
                row.append("%s:%s" % (e["lip"], e["lport"]))
            row += [Text.assemble(remote, (":%s" % e["rport"], C_DIM)), service_name(e["rport"]),
                    Text(e["state"], style=C_OK if e["state"] == "ESTABLISHED" else C_WARN)]
            t.add_row(*row)
        return t
    return build


def w_states(snap, bits):
    def build(W, H):
        c = snap.conn
        t = kv()
        t.add_row("Sockets", Text(fmt_int(c.total), style="bold " + C_TXT))
        t.add_row("Listening", fmt_int(len(c.listen)))
        for st, n in c.states.most_common(max(1, H - 3)):
            col = C_OK if st == "ESTABLISHED" else C_WARN if st in ("SYN_SENT", "CLOSE_WAIT") else C_DIM
            t.add_row(Text(st.lower(), style=C_DIM), Text(fmt_int(n), style=col))
        return t.text(W)
    return build


def w_remotes(snap, bits):
    def build(W, H):
        c = snap.conn
        if not c.remotes:
            return Text("—", style=C_DIM)
        t = Table.grid(padding=(0, 1), expand=True)
        t.add_column(no_wrap=True, overflow="ellipsis", ratio=1)
        t.add_column(justify="right", no_wrap=True)
        for ip, n, procs in c.remotes[:max(1, H)]:
            host = snap.hostname(ip)
            t.add_row(Text(clip(host or ip, max(10, W - 6)), style=C_TXT), Text(str(n), style=C_ACC))
        return t
    return build


def w_ifaces(snap, bits):
    def build(W, H):
        t = Table(box=None, show_header=True, header_style="bold " + C_DIM, pad_edge=False, expand=True,
                  padding=(0, 1))
        t.add_column("", width=1, no_wrap=True)
        t.add_column("Interface", no_wrap=True, overflow="ellipsis", ratio=3, style=C_TXT)
        t.add_column("Type", no_wrap=True, style=C_DIM)
        t.add_column("State", no_wrap=True)
        if W >= 100:
            t.add_column("Speed", justify="right", no_wrap=True, style=C_DIM)
        t.add_column("IPv4", no_wrap=True, overflow="ellipsis", ratio=2)
        if W >= 130:
            t.add_column("MAC", no_wrap=True, style=C_DIM)
        if W >= 170:
            t.add_column("IPv6", no_wrap=True, overflow="ellipsis", ratio=2, style=C_DIM)
        t.add_column("↓", justify="right", no_wrap=True, style=C_DL)
        t.add_column("↑", justify="right", no_wrap=True, style=C_UL)
        if W >= 100:
            t.add_column("Σ ↓", justify="right", no_wrap=True, style=C_DL)
            t.add_column("Σ ↑", justify="right", no_wrap=True, style=C_UL)
        if W >= 120:
            t.add_column("Err/Drop", justify="right", no_wrap=True, style=C_DIM)
        if W >= 145:
            t.add_column("Activity", no_wrap=True, width=14)
        rows = sorted(snap.ifaces, key=lambda r: (not r["primary"], not r["included"], not r["up"], r["name"]))
        for r in rows[:max(1, H - 1)]:
            mark = Text("★", style=C_WARN) if r["primary"] else Text("●", style=C_OK) if r["included"] else Text("○", style=C_DIM)
            row = [mark, r["name"], r["kind"], Text("up", style=C_OK) if r["up"] else Text("down", style=C_DIM)]
            if W >= 100:
                row.append("%s M" % fmt_int(r["speed"]) if r["speed"] else "—")
            row.append(", ".join(a for a, _ in r["v4"]) or "—")
            if W >= 130:
                row.append(r["mac"] or "—")
            if W >= 170:
                row.append(clip(r["v6"][0], 24) if r["v6"] else "—")
            row += [fmt_rate(r["rx"], bits), fmt_rate(r["tx"], bits)]
            if W >= 100:
                row += [fmt_bytes(r["s_rx"]), fmt_bytes(r["s_tx"])]
            if W >= 120:
                row.append("%s/%s" % (fmt_int(r["errin"] + r["errout"]), fmt_int(r["dropin"] + r["dropout"])))
            if W >= 145:
                row.append(rate_spark(r["hist"], 14, C_DL))
            t.add_row(*row)
        return t
    return build


def w_lan(snap):
    def build(W, H):
        rows = []
        p = snap.pri
        if p and p["v4"]:
            rows.append((p["v4"][0][0], snap.hostn, p["mac"], Text("this PC", style=C_ACC)))
        for d in snap.lan:
            note = Text("router", style="bold " + C_OK) if d["router"] else \
                Text("private MAC", style=C_DIM) if d["private"] and not d["vendor"] else Text("")
            rows.append((d["ip"], d["name"] or d["vendor"] or "—", d["mac"], note))
        if len(rows) <= 1 and not snap.lan:
            return Text("No other devices in the ARP cache yet.\nThey appear as your PC talks to them.", style=C_DIM)
        t = Table(box=None, show_header=True, header_style="bold " + C_DIM, pad_edge=False, expand=True, padding=(0, 1))
        t.add_column("IP", no_wrap=True, style=C_TXT)
        show_mac = W >= 62
        show_note = W >= 40
        t.add_column("Name / vendor", no_wrap=True, overflow="ellipsis", ratio=1, min_width=14)
        if show_mac:
            t.add_column("MAC", no_wrap=True, style=C_DIM)
        if show_note:
            t.add_column("", no_wrap=True)
        for ip, name, mac, note in rows[:max(1, H - 1)]:
            cells = [ip, name]
            if show_mac:
                cells.append(mac or "—")
            if show_note:
                cells.append(note)
            t.add_row(*cells)
        return t
    return build


def w_wifi(snap, bits):
    def build(W, H):
        if not IS_WIN:
            return Text("Wi-Fi details are available on Windows (netsh).", style=C_DIM)
        if not snap.wifi:
            return Text("Not connected to Wi-Fi.", style=C_DIM)
        t = kv()
        w = snap.wifi
        t.add_row("SSID", Text(w.get("SSID", ""), style="bold " + C_TXT))
        if w.get("Network type"):
            t.add_row("Type", w["Network type"])
        if w.get("Connection mode"):
            t.add_row("Mode", w["Connection mode"])
        wifi_dict_rows(t, w, header=False)
        return t.text(W)
    return build


def w_latency_full(snap, bits):
    def build(W, H):
        wide = W >= 96
        t = Table(box=None, show_header=True, header_style="bold " + C_DIM, pad_edge=False, expand=True,
                  padding=(0, 1))
        t.add_column("Target", no_wrap=True, style=C_TXT)
        if wide:
            t.add_column("Host", no_wrap=True, overflow="ellipsis", style=C_DIM, max_width=22)
        t.add_column("Via", no_wrap=True, style=C_DIM)
        t.add_column("Last", justify="right", no_wrap=True)
        t.add_column("Avg", justify="right", no_wrap=True)
        if wide:
            t.add_column("Min", justify="right", no_wrap=True, style=C_DIM)
            t.add_column("Max", justify="right", no_wrap=True, style=C_DIM)
        t.add_column("Jit", justify="right", no_wrap=True)
        t.add_column("Loss", justify="right", no_wrap=True)
        sw = W - (52 if not wide else 96)
        if sw >= 8:
            t.add_column("History", no_wrap=True, overflow="crop")
        for p in snap.pings:
            last = p.last
            ltxt = Text("wait", style=C_DIM) if last == "wait" else (
                Text("timeout", style=C_BAD) if last is None else Text(fmt_ms(last), style="bold " + lat_color(last)))
            row = [clip(p.name, 10)]
            if wide:
                row.append(p.host or "—")
            row += ["ICMP" if p.kind == "icmp" else "TCP %s" % p.port, ltxt,
                    Text(fmt_ms(p.avg), style=lat_color(p.avg)) if p.avg is not None else dim_dash()]
            if wide:
                row += [fmt_ms(p.min), fmt_ms(p.max)]
            row += [fmt_ms(p.jitter) if p.avg is not None else dim_dash(),
                    Text("%.0f%%" % p.loss, style=C_BAD if p.loss > 5 else C_DIM)]
            if sw >= 8:
                row.append(lat_spark(p.hist, sw))
            t.add_row(*row)
        return t
    return build


def w_dns(snap, bits):
    def build(W, H):
        if not snap.dns:
            return Text("Probing DNS servers…", style=C_DIM)
        t = Table(box=None, show_header=True, header_style="bold " + C_DIM, pad_edge=False, expand=True,
                  padding=(0, 1))
        t.add_column("Server", no_wrap=True, style=C_TXT)
        t.add_column("Role", no_wrap=True, style=C_DIM)
        t.add_column("Last", justify="right", no_wrap=True)
        t.add_column("Avg", justify="right", no_wrap=True)
        t.add_column("Fail", justify="right", no_wrap=True)
        sw = W - 48
        if sw >= 8:
            t.add_column("", no_wrap=True, overflow="crop")
        for d in snap.dns[:max(1, H - 1)]:
            row = [clip(d["server"], 26), "system" if d["sys"] else "public",
                   Text(fmt_ms(d["last"]), style=lat_color(d["last"])) if d["n"] else dim_dash(),
                   Text(fmt_ms(d["avg"]), style=lat_color(d["avg"])) if d["avg"] is not None else dim_dash(),
                   Text("%.0f%%" % d["fail"], style=C_BAD if d["fail"] > 0 else C_DIM)]
            if sw >= 8:
                row.append(lat_spark(d["hist"], sw))
            t.add_row(*row)
        return t
    return build


def w_speed(snap, ui):
    def build(W, H):
        S = snap.speed
        out = []
        st = S["state"]
        if st == "running":
            head = Text.assemble(("● ", C_WARN), ("testing %s" % S["phase"], "bold " + C_TXT),
                                 ("   %s" % S["server"], C_DIM))
            out.append(head)
            out.append(Text.assemble(("%-9s" % (S["phase"] or "…"), C_DIM), hbar(S["progress"], max(8, W - 30), C_ACC),
                                     ("  %s" % fmt_rate(S["live"], True), "bold " + C_HI)))
            out.append(Text("press S to cancel", style=C_DIM))
        else:
            if st == "error":
                out.append(Text("✖ %s" % S["error"], style=C_BAD))
            else:
                out.append(Text("Press S twice to start a speed test", style=C_DIM))
                out.append(Text("(downloads up to ~250 MB)", style=C_DIM))
        res = S["results"]
        if st != "running" and res and res[0].get("grade"):
            r0 = res[0]
            gl = Text.assemble(("bufferbloat ", C_DIM), (r0["grade"], "bold " + bloat_color(r0["grade"])),
                               ("  +%d ms under load" % max(0, round(r0["bloat"])), C_DIM), no_wrap=True, overflow="crop")
            out.append(gl)
        if st == "running" and (S["dl"] or S["lat"]):
            out.append(Text.assemble(("ping ", C_DIM), (fmt_ms(S["lat"]) + " ms  ", C_TXT),
                                     ("↓ ", C_DL), (fmt_rate(S["dl"], True) if S["dl"] else "…", "bold " + C_HI)))
        if res:
            out.append(Text("last results", style="bold " + C_DIM))
            for r in res[:max(1, H - len(out))]:
                line = Text(no_wrap=True, overflow="crop")
                line.append("%s  " % fmt_clock(r["at"]), style=C_DIM)
                line.append("↓ %-11s" % fmt_rate(r["dl"], True) if r["dl"] else "↓ —          ", style="bold " + C_DL)
                line.append("↑ %-11s" % (fmt_rate(r["ul"], True) if r["ul"] else "n/a"), style="bold " + C_UL)
                line.append("ping %s ms" % fmt_ms(r["lat"]), style=C_DIM)
                if line.cell_len + 12 <= W:
                    line.append("  jit %s" % fmt_ms(r["jit"]), style=C_DIM)
                if r.get("grade") and line.cell_len + 6 <= W:
                    line.append("  %s" % r["grade"], style="bold " + bloat_color(r["grade"]))
                out.append(line)
        return lines_to_text(out)
    return build


def w_trace(snap):
    def build(W, H):
        tr = snap.trace
        if not tr["lines"] and not tr["running"]:
            return Text("Press T to trace the route to 1.1.1.1", style=C_DIM)
        head = Text("→ %s %s" % (tr["host"], "(running…)" if tr["running"] else "(done)"),
                    style="bold " + (C_WARN if tr["running"] else C_OK))
        lines = [Text(clip(ln.strip(), W), style=C_TXT, no_wrap=True) for ln in tr["lines"][-(H - 1):]]
        return lines_to_text([head] + lines)
    return build


def level_style(lvl):
    return {"ok": ("✔", C_OK), "info": ("•", C_ACC), "warn": ("▲", C_WARN), "crit": ("✖", C_BAD)}.get(lvl, ("•", C_DIM))


def w_events(snap):
    def build(W, H):
        if not snap.events:
            return Text("No events yet — alerts appear here (outages, IP changes, high latency, caps…)", style=C_DIM)
        out = []
        for ts, lvl, msg in snap.events[:H]:
            ic, col = level_style(lvl)
            out.append(Text.assemble((fmt_clock(ts) + " ", C_DIM), (ic + " ", col), (clip(msg, W - 12), C_TXT)))
        return lines_to_text(out)
    return build


def w_hist_table(snap, bits):
    def build(W, H):
        h = snap.hist
        t = Table(box=None, show_header=True, header_style="bold " + C_DIM, pad_edge=False, expand=True,
                  padding=(0, 1))
        t.add_column("Date", no_wrap=True, style=C_TXT)
        t.add_column("↓ Down", justify="right", no_wrap=True, style=C_DL)
        t.add_column("↑ Up", justify="right", no_wrap=True, style=C_UL)
        t.add_column("Total", justify="right", no_wrap=True, style="bold " + C_TXT)
        show_av = W >= 70 and bool(h.health_rows)
        if show_av:
            t.add_column("Avail", justify="right", no_wrap=True)
        bw = W - 46 - (8 if show_av else 0)
        if bw >= 8:
            t.add_column("", no_wrap=True, overflow="crop")
        rows = h.rows[:max(1, H - 1)]
        top = max([r[1] + r[2] for r in rows] + [1])
        for k, rx, tx in rows:
            lab = Text(k, style="bold " + C_ACC) if k == date.today().isoformat() else k
            row = [lab, fmt_bytes(rx), fmt_bytes(tx), fmt_bytes(rx + tx)]
            if show_av:
                av = h.health_rows.get(k, (None, None, 0))[0]
                row.append(Text("—", style=C_DIM) if av is None else
                           Text("%.1f%%" % av, style=C_OK if av >= 99.5 else C_WARN if av >= 97 else C_BAD))
            if bw >= 8:
                n_dl = int(round(rx / top * bw))
                n_ul = int(round(tx / top * bw))
                n_ul = min(n_ul, bw - n_dl)
                row.append(Text.assemble(("█" * n_dl, C_DL), ("█" * n_ul, C_UL)))
            t.add_row(*row)
        return t
    return build


def w_hist_summary(snap, mon):
    opts = mon.opts

    def build(W, H):
        h = snap.hist
        t = Table.grid(padding=(0, 1), expand=True)
        t.add_column(style=C_DIM, no_wrap=True)
        t.add_column(justify="right", no_wrap=True, style=C_DL)
        t.add_column(justify="right", no_wrap=True, style=C_UL)
        t.add_column(justify="right", no_wrap=True, style="bold " + C_TXT)
        t.add_row("", "↓", "↑", "Σ")
        for lab, v in (("Today", h.today), ("Yesterday", h.yday), ("Last 7 days", h.d7), ("Last 30 days", h.d30),
                       ("This month", h.month), ("All time", h.all)):
            t.add_row(lab, fmt_bytes(v[0]), fmt_bytes(v[1]), fmt_bytes(v[0] + v[1]))
        out = [t]
        info = kv(15)
        info.add_row("Avg / day (7d)", fmt_bytes(sum(h.d7) / 7.0))
        if h.best:
            info.add_row("Busiest day", "%s  %s" % (h.best[0], fmt_bytes(sum(h.best[1]))))
        if h.since:
            info.add_row("Tracking since", "%s (%d days)" % (h.since, h.nd))
        proj = sum(h.month) / max(1, h.dom) * h.dim
        info.add_row("Month forecast", fmt_bytes(proj))
        if h.avail30 is not None:
            col = C_OK if h.avail30 >= 99.5 else C_WARN if h.avail30 >= 97 else C_BAD
            info.add_row("Availability", Text("%.2f %%  " % h.avail30, style="bold " + col) + Text("last 30 days", style=C_DIM))
            info.add_row("Outages", "%d  ·  %s down" % (h.outages30, fmt_dur(h.down30)))
            if h.lat30 is not None:
                info.add_row("Avg latency", "%s ms" % fmt_ms(h.lat30))
        out.append(info.text(W))
        for label, used, cap in (("Daily cap", sum(h.today), opts.daily_cap), ("Monthly cap", sum(h.month), opts.monthly_cap)):
            if cap > 0:
                frac = used / (cap * 1e9)
                col = C_OK if frac < 0.8 else C_WARN if frac < 1 else C_BAD
                out.append(Text.assemble((label + "  ", C_DIM), hbar(frac, max(8, W - 22), col),
                                         ("  %d%%" % int(frac * 100), "bold " + col)))
        if h.outages:
            out.append(Text("recent outages", style="bold " + C_DIM))
            for o in h.outages[:3]:
                out.append(Text.assemble((o["start_time"][5:16] + "  ", C_DIM), (o["duration"] + "  ", C_BAD),
                                         (o.get("kind", "OFFLINE").lower(), C_DIM), no_wrap=True, overflow="crop"))
        if sum(h.hours7) > 0:
            peak = max(range(24), key=lambda i: h.hours7[i])
            top = max(h.hours7)
            strip = Text(no_wrap=True, overflow="crop")
            for b in h.hours7:
                strip.append(SPARK[min(7, int(b / top * 7.999))] if b else "·", style=C_ACC if b else C_DIM)
            ticks = list(" " * 24)
            for pos, lab in ((0, "0"), (6, "6"), (12, "12"), (18, "18")):
                for i, ch in enumerate(lab):
                    ticks[pos + i] = ch
            out.append(Text("usage by hour · 7 days", style="bold " + C_DIM))
            out.append(strip)
            out.append(Text("".join(ticks), style=C_DIM, no_wrap=True, overflow="crop"))
            out.append(Text("busiest %02d:00-%02d:00 · %d%% of traffic" % (peak, (peak + 1) % 24,
                                                                          round(100.0 * h.hours7[peak] / sum(h.hours7))),
                            style=C_DIM, no_wrap=True, overflow="crop"))
        if h.sessions:
            out.append(Text("recent sessions", style="bold " + C_DIM))
            for r in h.sessions:
                out.append(Text.assemble((datetime.fromtimestamp(r["start"]).strftime("%m-%d %H:%M  "), C_DIM),
                                         (fmt_dur(r["secs"]) + "  ", C_TXT),
                                         ("↓ %s " % fmt_bytes(r["rx"]), C_DL), ("↑ %s" % fmt_bytes(r["tx"]), C_UL),
                                         no_wrap=True, overflow="crop"))
        tot7 = mon.store.app_totals(7)
        if tot7:
            out.append(Text("top apps · 7 days", style="bold " + C_DIM))
            for name, v in sorted(tot7.items(), key=lambda kv: -(kv[1][0] + kv[1][1]))[:4]:
                out.append(Text.assemble((clip(name, max(8, W - 14)) + "  ", C_TXT), (fmt_bytes(v[0] + v[1]), C_ACC),
                                         no_wrap=True, overflow="crop"))
        if not snap.store_on:
            out.append(Text("History storage is disabled (--no-store).", style=C_WARN))
        elif snap.store_err:
            out.append(Text("⚠ " + snap.store_err, style=C_WARN))
        return stack(*out)
    return build


class UI:
    def __init__(self, bits):
        self.page, self.paused, self.bits = 0, False, bits
        self.scroll, self.sort, self.filter, self.filter_edit = 0, 0, "", False
        self.listen_view, self.help = False, False
        self.scope, self.app_sort = 0, 0
        self.total_rows = 0
        self.flash = None
        self.speed_confirm = 0.0

    def say(self, msg, color=None, secs=4):
        self.flash = (msg, color or C_ACC, time.time() + secs)


def page_overview(snap, ui, mon, W, H):
    bits = ui.bits
    chart = panel(w_chart(snap, bits), "Live traffic", C_DL, "bits/s" if bits else "bytes/s")
    stats = panel(w_stats(snap, bits), "Usage", C_UL, "session since %s" % fmt_clock(snap.start))
    local = panel(lambda w, h: local_rows(snap).text(w), "Local network", C_ACC)
    inet = panel(w_internet(snap, bits), "Internet", C_OK)
    talk = panel(w_talkers(snap, bits), "Top apps", C_WARN, "estimated share · 2 = details")
    root = Layout()
    if W < 70 or H < 14:
        root.split_column(Layout(chart, ratio=3), Layout(stats, ratio=2) if H >= 20 else Layout(visible=False))
        return root
    if H < 22:
        root.split_row(Layout(chart, ratio=3), Layout(stats, ratio=2))
        return root
    top_h = max(12, min(19, int(H * 0.46)))
    root.split_column(Layout(name="t", size=top_h), Layout(name="b"))
    root["t"].split_row(Layout(chart, ratio=3), Layout(stats, ratio=2))
    if W >= 110:
        root["b"].split_row(Layout(local, ratio=1), Layout(inet, ratio=1), Layout(talk, ratio=1))
    else:
        root["b"].split_row(Layout(local, ratio=1), Layout(inet, ratio=1))
    return root


def page_apps(snap, ui, mon, W, H):
    bits = ui.bits
    table = panel(w_apps(snap, ui, mon, bits), "Usage by app · %s" % SCOPES[ui.scope], C_OK,
                  "%sm scope · o sort: %s · / filter · ↑↓ scroll · estimated" % (
                      "filter: '%s' · " % ui.filter if ui.filter else "", APP_SORTS[ui.app_sort % len(APP_SORTS)]))
    root = Layout()
    if W < 110 or H < 14:
        root.update(table)
        return root
    side = Layout(name="side", size=max(42, W * 3 // 10))
    side.split_column(Layout(panel(w_dests(snap, ui, bits), "Top destinations", C_UL, "grouped by domain"), ratio=3),
                      Layout(panel(w_app_summary(snap, ui, mon), "Summary", C_ACC), ratio=3))
    root.split_row(Layout(table, ratio=1), side)
    return root


def page_connections(snap, ui, mon, W, H):
    bits = ui.bits
    shown = ui.total_rows
    title = "Listening ports" if ui.listen_view else "Active connections"
    sub = "%d rows · sort: %s · %s%s" % (shown, SORTS[ui.sort % len(SORTS)], "filter: '%s' · " % ui.filter if ui.filter else "",
                                        "↑↓ PgUp/PgDn scroll · / filter · o sort · l ports")
    table = panel(w_conn_table(snap, ui, bits), title, C_ACC, sub)
    root = Layout()
    if W < 110 or H < 16:
        root.update(table)
        return root
    side = Layout(name="side", size=max(40, W * 3 // 10))
    side.split_column(
        Layout(panel(w_talkers(snap, bits, False), "Top apps", C_WARN), ratio=3),
        Layout(panel(w_states(snap, bits), "Socket states", C_OK), ratio=2),
        Layout(panel(w_remotes(snap, bits), "Top remote hosts", C_DL), ratio=3))
    root.split_row(Layout(table, ratio=1), side)
    return root


def page_interfaces(snap, ui, mon, W, H):
    bits = ui.bits
    inc = "incl. virtual" if snap.show_virtual else "physical only"
    tbl = panel(w_ifaces(snap, bits), "Adapters", C_ACC, "★ primary  ● counted in totals (%s)  ○ ignored" % inc)
    root = Layout()
    if H < 22:
        root.update(tbl)
        return root
    top_h = max(6, min(len(snap.ifaces) + 3, H // 2 + 2))
    root.split_column(Layout(tbl, size=top_h), Layout(name="b"))
    primary = panel(lambda w, h: local_rows(snap, with_wifi=False).text(w), "Primary interface", C_OK)
    lan = panel(w_lan(snap), "Devices on this network", C_DL, "%d seen · ARP cache" % len(snap.lan))
    if W >= 140:
        root["b"].split_row(Layout(primary, ratio=3), Layout(panel(w_wifi(snap, bits), "Wi-Fi", C_UL), ratio=2),
                            Layout(lan, ratio=5))
    else:
        root["b"].split_row(Layout(primary, ratio=1), Layout(lan, ratio=1))
    return root


def page_diag(snap, ui, mon, W, H):
    bits = ui.bits
    txt, col = snap.diag
    lat = panel(w_latency_full(snap, bits), "Latency · TCP & ICMP", C_OK, txt)
    speed = panel(w_speed(snap, ui), "Speed test", C_DL, "Mbps")
    dns = panel(w_dns(snap, bits), "DNS servers", C_ACC, "UDP query RTT")
    trace = panel(w_trace(snap), "Traceroute", C_WARN, "T to run")
    events = panel(w_events(snap), "Events & alerts", C_UL, "%d recorded" % len(snap.events))
    root = Layout()
    if W < 100 or H < 20:
        if H < 18:
            root.update(lat)
        else:
            root.split_column(Layout(lat, ratio=3), Layout(speed, ratio=3), Layout(events, ratio=2))
        return root
    root.split_column(Layout(name="a", ratio=5), Layout(name="b", ratio=4), Layout(name="c", ratio=4))
    root["a"].split_row(Layout(lat, ratio=3), Layout(speed, ratio=2))
    root["b"].split_row(Layout(dns, ratio=3), Layout(trace, ratio=2))
    root["c"].update(events)
    return root


def page_history(snap, ui, mon, W, H):
    bits = ui.bits
    table = panel(w_hist_table(snap, bits), "Daily usage · last 30 days", C_ACC, "█ down  █ up")
    summ = panel(w_hist_summary(snap, mon), "Totals", C_UL, "saved in ./log")
    root = Layout()
    if W < 100:
        root.update(table)
        return root
    root.split_row(Layout(table, ratio=3), Layout(summ, ratio=2))
    return root


HELP = [("q", "quit"), ("1-6  ← →", "switch page"), ("h / ?", "this help"), ("p", "pause / resume display"),
        ("u", "bits ⇄ bytes"), ("c / C", "next / previous colour theme (%d themes)" % len(THEMES)),
        ("z", "ECO mode: minimum CPU, slower refresh"), ("v", "count virtual adapters (VPN/Hyper-V/…) in totals"),
        ("r", "reset session counters"), ("i", "public-IP lookup on/off (privacy)"), ("e", "export snapshot to JSON"),
        ("s", "speed test (press twice to confirm)"), ("t", "traceroute to 1.1.1.1"),
        ("↑ ↓ PgUp PgDn Home End", "scroll connection list"), ("/", "filter connections (Enter ok, Esc clear)"),
        ("m", "Apps page: scope session / today / 7 days / 30 days"),
        ("o", "cycle sort order (apps / connections)"), ("l", "connections ⇄ listening ports")]


def page_help(W, H):
    t = Table.grid(padding=(0, 3))
    t.add_column(style="bold " + C_ACC, no_wrap=True)
    t.add_column(style=C_TXT)
    for k, d in HELP:
        t.add_row(k, d)
    t.add_row("", "")
    t.add_row("Note", "Per-app usage is ESTIMATED: real adapter bytes are split by each app's I/O activity.")
    return Panel(t, title=Text.assemble(("● ", C_ACC), ("NETPULSE %s — keys" % VERSION, "bold " + C_TXT)),
                 title_align="left", border_style=C_BORDER, box=box.ROUNDED, padding=(1, 2))


def header(snap, ui, W):
    label, color = snap.status
    l1 = Text(no_wrap=True, overflow="crop")
    l1.append("◉ %s" % APP, style="bold " + C_ACC)
    l1.append("  %s  " % snap.hostn, style=C_DIM)
    l1.append(" ● %s " % label, style="bold " + C_INV + " on " + color)
    if ui.paused:
        l1.append("  ⏸ PAUSED", style="bold " + C_WARN)
    if snap.speed["state"] == "running":
        l1.append("  ⚡ speed test", style="bold " + C_DL)
    r1 = Text(datetime.now().strftime("%a %d %b %Y   %H:%M:%S"), style=C_TXT)
    inner = max(10, W - 4)
    names = PAGES if inner >= 112 else PAGES_SHORT
    l2 = Text(no_wrap=True, overflow="crop")
    for i, name in enumerate(names):
        l2.append(" %d %s " % (i + 1, name), style="bold " + C_INV + " on " + C_ACC if i == ui.page else C_DIM)
        l2.append(" ")
    r2 = Text(no_wrap=True)
    r2.append("↓ ", style=C_DL); r2.append(fmt_rate(snap.rx, ui.bits), style="bold " + C_HI)
    r2.append("   ↑ ", style=C_UL); r2.append(fmt_rate(snap.tx, ui.bits), style="bold " + C_HI)
    r2b = r2.copy()
    r2.append("   session %s" % fmt_dur(snap.elapsed), style=C_DIM)

    def join(left, *rs):
        for r in rs:
            gap = inner - left.cell_len - r.cell_len
            if gap >= 1:
                out = left.copy()
                out.append(" " * gap)
                out.append_text(r)
                return out
        return left
    return Panel(lines_to_text([join(l1, r1), join(l2, r2, r2b)]), border_style=C_BORDER, box=box.ROUNDED, padding=(0, 1))


def footer(snap, ui, W):
    right = "cpu %.1f%% · %s " % (snap.self_cpu, fmt_bytes(snap.self_mem))
    t = Text(no_wrap=True, overflow="crop", style=C_DIM)
    if ui.filter_edit:
        left = " filter ▸ %s▌   (Enter = apply, Esc = clear)" % ui.filter
        t.append(left, style="bold " + C_WARN)
    elif ui.flash and ui.flash[2] > time.time():
        left = " " + ui.flash[0]
        t.append(left, style="bold " + ui.flash[1])
    elif snap.events and time.time() - snap.events[0][0] < 30:
        ts, lvl, msg = snap.events[0]
        ic, col = level_style(lvl)
        left = " %s %s  %s" % (ic, fmt_clock(ts), msg)
        t.append(left, style="bold " + col)
    else:
        left = " q quit · h help · 1-6 pages · m scope · s speed · t trace · / filter · u units · c theme · e export"
        if len(left) + len(right) + 1 > W:
            left = " q quit · h help · 1-6 pages"
        t.append(left)
    if len(left) + len(right) < W:
        t.append(" " * (W - len(left) - len(right)))
        t.append(right)
    return t


class Dashboard:
    def __init__(self, ui, mon):
        self.ui, self.mon, self.snap = ui, mon, None

    def __rich_console__(self, console, options):
        W, H = options.max_width, options.height or console.size.height
        snap = self.snap
        if snap is None:
            yield Text("starting…", style=C_DIM)
            return
        if W < 44 or H < 9:
            yield Text("\n  Window too small — please enlarge the terminal.", style=C_WARN)
            return
        try:
            if self.ui.help:
                body = Layout(page_help(W, H - 5))
            else:
                body = (page_overview, page_apps, page_connections, page_interfaces, page_diag, page_history)[self.ui.page](
                    snap, self.ui, self.mon, W, H - 5)
            root = Layout()
            root.split_column(Layout(header(snap, self.ui, W), size=4), Layout(body, ratio=1),
                              Layout(footer(snap, self.ui, W), size=1))
        except Exception as e:
            root = Layout(Text("UI error: %s" % e, style=C_BAD))
        yield from console.render(root, options)


def key_reader(q: queue.Queue, stop: threading.Event):
    try:
        if IS_WIN:
            import msvcrt
            special = {"K": "left", "M": "right", "H": "up", "P": "down", "I": "pgup", "Q": "pgdn",
                       "G": "home", "O": "end"}
            while not stop.is_set():
                ch = msvcrt.getwch()
                if ch in ("\x00", "\xe0"):
                    q.put(special.get(msvcrt.getwch(), ""))
                elif ch == "\x03":
                    q.put("q")
                else:
                    q.put(ch)
        else:
            import select
            import termios
            import tty
            if not sys.stdin.isatty():
                return
            fd = sys.stdin.fileno()
            old = termios.tcgetattr(fd)
            names = {"[A": "up", "[B": "down", "[C": "right", "[D": "left", "[H": "home", "[F": "end",
                     "[5": "pgup", "[6": "pgdn", "[1": "home", "[4": "end"}
            try:
                tty.setcbreak(fd)
                while not stop.is_set():
                    if select.select([sys.stdin], [], [], 0.5)[0]:
                        ch = sys.stdin.read(1)
                        if ch == "\x1b" and select.select([sys.stdin], [], [], 0.02)[0]:
                            seq = sys.stdin.read(2)
                            if seq in ("[5", "[6", "[1", "[4") and select.select([sys.stdin], [], [], 0.02)[0]:
                                sys.stdin.read(1)
                            q.put(names.get(seq, ""))
                        else:
                            q.put(ch)
            finally:
                termios.tcsetattr(fd, termios.TCSADRAIN, old)
    except Exception:
        pass


def export_snapshot(snap, mon):
    d = os.path.join(mon.store.dir, "snapshots")
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, "snapshot-%s.json" % datetime.now().strftime("%Y%m%d-%H%M%S"))
    c = snap.conn
    data = dict(
        time=datetime.now().isoformat(timespec="seconds"), host=snap.hostn, status=snap.status[0],
        diagnosis=snap.diag[0], primary=snap.primary, session_seconds=int(snap.elapsed),
        rates_Bps=dict(down=snap.rx, up=snap.tx, peak_down=snap.peak_rx, peak_up=snap.peak_tx),
        session_bytes=dict(down=snap.tot_rx, up=snap.tot_tx), boot_bytes=dict(down=snap.boot_rx, up=snap.boot_tx),
        interfaces=[{k: v for k, v in r.items() if k != "hist"} for r in snap.ifaces],
        netcfg=snap.cfg, wifi=snap.wifi, public_ip=snap.pubip,
        latency=[{k: v for k, v in vars(p).items() if k != "hist"} for p in snap.pings],
        dns=[{k: v for k, v in x.items() if k != "hist"} for x in snap.dns],
        connection_check=snap.conn_check, speed_results=snap.speed["results"],
        connections=snap.conn.est[:300], listening=[list(x) for x in c.listen],
        top_apps_now=c.procs[:30],
        app_usage_session=[dict(name=a["name"], down=int(a["rx"]), up=int(a["tx"]), note="estimated") for a in snap.apps],
        destinations_session=[dict(ip=ip, host=snap.hostname(ip), down=int(rx), up=int(tx)) for ip, rx, tx in snap.dests], events=[dict(time=fmt_clock(a), level=b, msg=m) for a, b, m in snap.events],
        usage_history=dict(today=snap.hist.today, d7=snap.hist.d7, d30=snap.hist.d30, month=snap.hist.month,
                           all=snap.hist.all, days=snap.hist.rows))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, default=str, ensure_ascii=False)
    mon.store.save(force=True)
    mon.store.export_csv()
    return path


def handle_key(k, ui, mon, store, snap):
    prev = ui.page
    alive = _handle_key(k, ui, mon, store, snap)
    if ui.page == P_IFACE and prev != P_IFACE:
        mon.lan_event.set()
    return alive


def _handle_key(k, ui, mon, store, snap):
    if not k:
        return True
    if ui.filter_edit:
        if k in ("\r", "\n"):
            ui.filter_edit = False
        elif k == "\x1b":
            ui.filter_edit, ui.filter = False, ""
        elif k in ("\x08", "\x7f"):
            ui.filter = ui.filter[:-1]
        elif len(k) == 1 and k.isprintable():
            ui.filter += k
            ui.scroll = 0
        return True
    k_raw = k
    if len(k) == 1:
        k = k.lower()
    if ui.help and k not in ("q",):
        ui.help = False
        if k in ("h", "?", "\x1b"):
            return True
    if k == "q":
        return False
    if k in ("1", "2", "3", "4", "5", "6"):
        ui.page, ui.scroll = int(k) - 1, 0
    elif k == "right":
        ui.page, ui.scroll = (ui.page + 1) % len(PAGES), 0
    elif k == "left":
        ui.page, ui.scroll = (ui.page - 1) % len(PAGES), 0
    elif k in ("h", "?"):
        ui.help = not ui.help
    elif k == "p":
        ui.paused = not ui.paused
    elif k == "u":
        ui.bits = not ui.bits
        ui.say("Units: %s" % ("bits/s" if ui.bits else "bytes/s"))
    elif k == "c":
        step = -1 if k_raw == "C" else 1
        set_theme(THEME_NAMES[(THEME_NAMES.index(THEME) + step) % len(THEME_NAMES)])
        ui.say("Theme: %s  (%d/%d)  ·  c next · C previous" % (THEME, THEME_NAMES.index(THEME) + 1, len(THEME_NAMES)))
    elif k == "z":
        mon.eco = not mon.eco
        ui.say("ECO mode %s — %s" % ("ON" if mon.eco else "OFF",
                                    "slower sampling & redraw, minimum CPU" if mon.eco else "full live speed"),
               C_OK if mon.eco else C_ACC)
    elif k == "v":
        mon.show_virtual = not mon.show_virtual
        ui.say("Virtual adapters %s in totals" % ("INCLUDED" if mon.show_virtual else "excluded"))
    elif k == "r":
        mon.reset_session()
        ui.say("Session counters reset")
    elif k == "i":
        mon.public_ip_on = not mon.public_ip_on
        if mon.public_ip_on:
            mon.force_ip.set()
        ui.say("Public-IP lookup %s" % ("ON" if mon.public_ip_on else "OFF"))
    elif k == "e":
        try:
            ui.say("Saved: %s" % export_snapshot(snap, mon), C_OK, 8)
        except Exception as e:
            ui.say("Export failed: %s" % str(e)[:60], C_BAD)
    elif k == "s":
        if mon.speed["state"] == "running":
            mon.start_speedtest()
            ui.say("Cancelling speed test…", C_WARN)
        elif time.time() < ui.speed_confirm:
            ui.speed_confirm, ui.page = 0.0, P_DIAG
            mon.start_speedtest()
        else:
            ui.speed_confirm = time.time() + 4
            ui.say("Speed test uses up to ~330 MB of data — press S again to start", C_WARN, 4)
    elif k == "t":
        if mon.start_trace():
            ui.page = P_DIAG
        else:
            ui.say("Traceroute already running", C_WARN)
    elif k == "/":
        ui.page, ui.filter_edit, ui.scroll = (ui.page if ui.page == P_APPS else P_CONN), True, 0
    elif k == "o":
        if ui.page == P_APPS:
            ui.app_sort = (ui.app_sort + 1) % len(APP_SORTS)
            ui.say("Sort apps by: %s" % APP_SORTS[ui.app_sort])
        else:
            ui.sort = (ui.sort + 1) % len(SORTS)
            ui.say("Sort: %s" % SORTS[ui.sort])
    elif k == "m":
        ui.page = P_APPS
        ui.scope, ui.scroll = (ui.scope + 1) % len(SCOPES), 0
        ui.say("App usage scope: %s" % SCOPES[ui.scope])
    elif k == "l":
        ui.listen_view, ui.scroll, ui.page = not ui.listen_view, 0, P_CONN
    elif k == "\x1b":
        ui.filter = ""
    elif k == "up":
        ui.scroll = max(0, ui.scroll - 1)
    elif k == "down":
        ui.scroll += 1
    elif k == "pgup":
        ui.scroll = max(0, ui.scroll - 10)
    elif k == "pgdn":
        ui.scroll += 10
    elif k == "home":
        ui.scroll = 0
    elif k == "end":
        ui.scroll = 10 ** 6
    return True


def session_record(s):
    apps = [a for a in s.apps if a["rx"] + a["tx"] > 0][:10]
    atot = sum(a["rx"] + a["tx"] for a in apps) or 1
    fmt = "%Y-%m-%d %H:%M:%S"
    return dict(
        start=int(s.start), end=int(s.now), secs=int(s.elapsed), rx=int(s.tot_rx), tx=int(s.tot_tx),
        start_time=datetime.fromtimestamp(s.start).strftime(fmt), end_time=datetime.fromtimestamp(s.now).strftime(fmt),
        duration=fmt_dur(s.elapsed), down=fmt_bytes(s.tot_rx), up=fmt_bytes(s.tot_tx),
        total=fmt_bytes(s.tot_rx + s.tot_tx), iface=s.primary or "",
        apps=[dict(name=a["name"], down=fmt_bytes(a["rx"]), up=fmt_bytes(a["tx"]), total=fmt_bytes(a["rx"] + a["tx"]),
                   share_pct=round(100.0 * (a["rx"] + a["tx"]) / atot, 1), down_bytes=int(a["rx"]),
                   up_bytes=int(a["tx"])) for a in apps],
        note="per-app numbers are estimated")


def once_data(s):
    q = quality(s)
    return dict(
        version=VERSION, time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"), status=s.status[0], diagnosis=s.diag[0],
        adapter=s.primary, ipv4=(s.pri["v4"][0][0] if s.pri and s.pri["v4"] else None), gateway=s.cfg.get("gw4") or None,
        dns=s.cfg.get("dns", []), ipv6_reachable=bool(s.ipv6),
        rate_now_bps=dict(down=round(s.rx * 8), up=round(s.tx * 8)),
        rate_avg_bps=dict(down=round(s.tot_rx * 8 / s.elapsed), up=round(s.tot_tx * 8 / s.elapsed)),
        latency=[dict(name=p.name, host=p.host, kind=p.kind, last_ms=p.last if isinstance(p.last, float) else None,
                      avg_ms=None if p.avg is None else round(p.avg, 2), jitter_ms=round(p.jitter, 2),
                      loss_pct=round(p.loss, 1)) for p in s.pings if p.n],
        quality=None if not q else dict(score=q[0], label=q[1], mos=round(mos_score(q[3], q[4], q[5]), 2)),
        internet_check=(s.conn_check or {}).get("state"), public_ip=(s.pubip or {}).get("ip"),
        wifi=None if not s.wifi else dict(ssid=s.wifi.get("SSID"), signal_pct=s.wifi.get("Signal", "").strip("% ")),
        dns_servers=[dict(server=d["server"], avg_ms=None if d["avg"] is None else round(d["avg"], 1)) for d in s.dns])


def run_once(seconds, as_json, public_ip, targets, bits=False):
    mon = Monitor(1.0, 60, public_ip, targets, Store(False), None)
    mon.start()
    try:
        end = time.time() + max(3.0, seconds)
        while time.time() < end:
            time.sleep(0.2)
        if public_ip:
            end = time.time() + 5
            while mon.pubip is None and time.time() < end:
                time.sleep(0.2)
        s = mon.snapshot()
    finally:
        mon.shutdown()
    d = once_data(s)
    if as_json:
        print(json.dumps(d, indent=2, ensure_ascii=False))
    else:
        print("NETPULSE %s  %s" % (VERSION, d["time"]))
        print("Status    : %s - %s" % (d["status"], d["diagnosis"]))
        print("Adapter   : %s  %s  gateway %s" % (d["adapter"] or "-", d["ipv4"] or "-", d["gateway"] or "-"))
        print("Speed     : down %s  up %s   (average %s / %s)" % (
            fmt_rate(d["rate_now_bps"]["down"] / 8.0, bits), fmt_rate(d["rate_now_bps"]["up"] / 8.0, bits),
            fmt_rate(d["rate_avg_bps"]["down"] / 8.0, bits), fmt_rate(d["rate_avg_bps"]["up"] / 8.0, bits)))
        if d["quality"]:
            net = [p for p in d["latency"] if p["avg_ms"] is not None]
            print("Quality   : %d (%s)  MOS %.1f  latency %s ms  loss %s%%" % (
                d["quality"]["score"], d["quality"]["label"], d["quality"]["mos"],
                fmt_ms(sum(p["avg_ms"] for p in net) / len(net)) if net else "-", max([p["loss_pct"] for p in net] or [0])))
        if d["public_ip"]:
            print("Public IP : %s" % d["public_ip"])
        if d["wifi"]:
            print("Wi-Fi     : %s  signal %s%%" % (d["wifi"]["ssid"], d["wifi"]["signal_pct"]))
        if d["dns_servers"]:
            print("DNS       : " + ", ".join("%s (%s ms)" % (x["server"], fmt_ms(x["avg_ms"])) for x in d["dns_servers"]))
    return {"ONLINE": 0, "DEGRADED": 2}.get(d["status"], 1)


def parse_targets(s):
    out = []
    for item in s.split(","):
        item = item.strip()
        if item:
            host, _, port = item.partition(":")
            out.append((host, host, int(port or 443)))
    return out


def main():
    ap = argparse.ArgumentParser(description="NETPULSE %s - live terminal network command-center" % VERSION)
    ap.add_argument("--interval", type=float, default=1.0, help="sampling interval in seconds (default 1.0)")
    ap.add_argument("--fps", type=float, default=2.0, help="screen refresh rate (default 2)")
    ap.add_argument("--bits", action="store_true", help="show speeds in bits/s (Mbps)")
    ap.add_argument("--theme", choices=THEME_NAMES, help="colour theme")
    ap.add_argument("--no-public-ip", action="store_true", help="never contact the external IP-info service")
    ap.add_argument("--targets", type=str, default="", help="TCP latency targets, e.g. 1.1.1.1:443,8.8.8.8:53")
    ap.add_argument("--history", type=int, default=300, help="chart history length in samples")
    ap.add_argument("--log", nargs="?", const="__default__", default=None, metavar="CSV",
                    help="log metrics to CSV (default: one file per day in <script folder>/log/csv/)")
    ap.add_argument("--log-interval", type=float, default=5.0, help="seconds between log rows (default 5)")
    ap.add_argument("--no-store", action="store_true", help="do not keep daily usage history on disk")
    ap.add_argument("--daily-cap-gb", type=float, default=0, help="warn at 80%%/100%% of this daily data cap")
    ap.add_argument("--monthly-cap-gb", type=float, default=0, help="warn at 80%%/100%% of this monthly data cap")
    ap.add_argument("--alert-rate-mb", type=float, default=0, help="alert on sustained traffic above N MB/s")
    ap.add_argument("--alert-latency-ms", type=float, default=250, help="high-latency alert threshold (default 250)")
    ap.add_argument("--alert-app-mb", type=float, default=0, help="alert when one app exceeds N MB in a session")
    ap.add_argument("--bell", action="store_true", help="terminal bell on warnings/critical events")
    ap.add_argument("--eco", action="store_true", help="ultra-light mode: slower sampling & redraw (toggle live with z)")
    ap.add_argument("--list-themes", action="store_true", help="print the available colour themes and exit")
    ap.add_argument("--once", nargs="?", const=6.0, type=float, metavar="SECONDS",
                    help="no UI: measure for SECONDS (default 6), print a health summary and exit "
                         "(exit code 0 = online, 2 = degraded, 1 = offline)")
    ap.add_argument("--json", action="store_true", help="with --once: print machine-readable JSON")
    ap.add_argument("--version", action="version", version="%s %s" % (APP.lower(), VERSION))
    args = ap.parse_args()
    if args.list_themes:
        print("Themes: " + ", ".join(THEME_NAMES))
        return 0

    try:
        if IS_WIN:
            psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
        else:
            os.nice(10)
    except Exception:
        pass
    try:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        if IS_WIN:
            import ctypes
            ctypes.windll.kernel32.SetConsoleTitleW("NETPULSE")
    except Exception:
        pass

    targets = None
    if args.targets:
        try:
            targets = parse_targets(args.targets)
        except ValueError:
            print("Invalid --targets format. Example: --targets 1.1.1.1:443,8.8.8.8:53")
            return 2

    if args.once is not None:
        return run_once(args.once, args.json, not args.no_public_ip, targets, args.bits)

    console = Console()
    if not console.is_terminal:
        print("NETPULSE needs an interactive terminal. (Use --once for a one-shot, non-interactive summary.)")
        return 1

    store = Store(not args.no_store)
    cfg = store.config
    set_theme(args.theme or cfg.get("theme", "ocean"))
    log_path = None
    if args.log:
        log_path = "__daily__" if args.log == "__default__" else args.log
    opts = SimpleNamespace(log=log_path, log_interval=max(1.0, args.log_interval), bell=args.bell,
                           daily_cap=args.daily_cap_gb, monthly_cap=args.monthly_cap_gb,
                           alert_rate=args.alert_rate_mb, alert_latency=args.alert_latency_ms,
                           alert_app=args.alert_app_mb, eco=args.eco or bool(cfg.get("eco", False)))
    mon = Monitor(args.interval, args.history, not args.no_public_ip, targets, store, opts)
    mon.show_virtual = bool(cfg.get("show_virtual", False))
    ui = UI(args.bits or bool(cfg.get("bits", False)))
    dash = Dashboard(ui, mon)
    keys, kstop = queue.Queue(), threading.Event()
    kt = threading.Thread(target=key_reader, args=(keys, kstop), daemon=True)

    mon.start()
    kt.start()
    dash.snap = mon.snapshot()
    frame = 1.0 / max(0.5, min(args.fps, 10))
    last_draw, last_size, last_title, last_title_t = 0.0, None, "", 0.0
    last_version, cost = -1, 0.015
    import gc
    gc.collect()
    gc.freeze()
    try:
        with Live(dash, console=console, screen=True, auto_refresh=False, redirect_stderr=False,
                  transient=True) as live:
            running = True
            while running:
                dirty = False
                wait_s = 0.1 if mon.speed["state"] == "running" else (0.5 if mon.eco else 0.25)
                pending = []
                try:
                    pending.append(keys.get(timeout=wait_s))
                    while not keys.empty():
                        pending.append(keys.get_nowait())
                except queue.Empty:
                    pass
                for k in pending:
                    dirty = True
                    try:
                        running = handle_key(k, ui, mon, store, dash.snap) and running
                    except Exception as e:
                        ui.say("key error: %s" % str(e)[:50], C_BAD)
                if mon.bell_pending:
                    mon.bell_pending = False
                    if opts.bell:
                        sys.stdout.write("\a")
                        sys.stdout.flush()
                size = console.size
                now = time.monotonic()
                new_data = mon.version != last_version
                speed_live = mon.speed["state"] == "running" and now - last_draw >= 0.25
                gap = max(frame, cost * 25.0)
                due = (not ui.paused) and (new_data or speed_live) and now - last_draw >= gap
                if (dirty or size != last_size or due) and size.width > 0 and size.height > 0:
                    t_draw = time.perf_counter()
                    try:
                        if not ui.paused:
                            dash.snap = mon.snapshot()
                        live.update(dash, refresh=True)
                        title = "NETPULSE  ↓ %s  ↑ %s" % (fmt_rate(dash.snap.rx, ui.bits), fmt_rate(dash.snap.tx, ui.bits))
                        if title != last_title and now - last_title_t >= 2.0:
                            console.set_window_title(title)
                            last_title, last_title_t = title, now
                    except Exception as e:
                        ui.say("draw error: %s" % str(e)[:60], C_BAD)
                    cost = 0.8 * cost + 0.2 * (time.perf_counter() - t_draw)
                    last_draw, last_size, last_version = now, size, mon.version
    except KeyboardInterrupt:
        pass
    finally:
        try:
            final = mon.snapshot()
        except Exception:
            final = dash.snap
        mon.shutdown()
        kstop.set()
        kt.join(timeout=1)
        store.save_config(dict(theme=THEME, bits=ui.bits, show_virtual=mon.show_virtual, eco=mon.eco))
    s = final
    report = None
    try:
        if s.elapsed >= 10:
            store.add_session(session_record(s))
            report = store.write_session_report(s)
        store.export_csv()
    except Exception:
        pass
    console.print("[bold %s]NETPULSE[/] closed. Session: ↓ %s  ↑ %s  in %s" % (
        C_ACC, fmt_bytes(s.tot_rx), fmt_bytes(s.tot_tx), fmt_dur(s.elapsed)))
    shown = [a for a in s.apps if a["rx"] + a["tx"] > 0][:6]
    if shown:
        console.print(Text("\nTop consumers this session (estimated):", style="bold"))
        for a in shown:
            console.print(Text("  %-30s ↓ %-10s ↑ %-10s total %s" % (
                clip(a["name"], 30), fmt_bytes(a["rx"]), fmt_bytes(a["tx"]), fmt_bytes(a["rx"] + a["tx"]))))
    if store.enabled:
        console.print(Text("\nSaved to %s" % store.dir, style=C_DIM))
        if report:
            console.print(Text("Session report: %s" % report, style=C_DIM))
        if store.err:
            console.print(Text("Note: %s" % store.err, style=C_WARN))
    return 0


if __name__ == "__main__":
    sys.exit(main())
