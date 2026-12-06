from __future__ import annotations

import math
import os
import random
import tempfile
import time
from collections import Counter, deque
from types import SimpleNamespace

DEMO_HOST = "DESKTOP-DEMO"

APPS = [
    ("chrome.exe", 10.0, 0.08), ("Code.exe", 3.2, 0.25), ("Spotify.exe", 2.6, 0.02), ("Discord.exe", 2.1, 0.30),
    ("steam.exe", 1.7, 0.03), ("OneDrive.exe", 1.2, 0.70), ("msedgewebview2.exe", 0.9, 0.10),
    ("Teams.exe", 0.7, 0.45), ("python.exe", 0.4, 0.20), ("svchost.exe", 0.3, 0.30),
]
DESTS = [
    ("198.51.100.10", "edge-12.video-cdn.example.net", 9.0), ("198.51.100.24", "api.search.example.com", 4.0),
    ("203.0.113.7", "cdn.music.example.org", 3.0), ("203.0.113.55", "gateway.chat.example.com", 2.2),
    ("198.51.100.77", "content.games.example.net", 1.8), ("203.0.113.90", "files.cloud.example.com", 1.3),
    ("198.51.100.130", "ec2-198-51-100-130.compute.example.net", 0.8), ("203.0.113.201", "", 0.5),
]


def build_monitor(home=None, now=None, seed=7):
    import netpulse as n

    rnd = random.Random(seed)
    home = home or tempfile.mkdtemp(prefix="netpulse-demo-")
    os.environ["NETPULSE_HOME"] = home
    now = now or time.time()
    store = n.Store(True)
    opts = SimpleNamespace(log=None, log_interval=5, bell=False, daily_cap=0, monthly_cap=0, alert_rate=0,
                           alert_latency=250, alert_app=0, eco=False)
    m = n.Monitor(1.0, 300, False, None, store, opts)
    m.public_ip_on = True
    m.start_time = now - 47 * 60 - 12

    def nic(name, kind, up, v4, mac, speed, mtu=1500):
        return dict(name=name, kind=kind, up=up, v4=v4, v6=[], mac=mac, speed=speed, mtu=mtu, duplex="Full")

    m.ifaces = {
        "Wi-Fi": nic("Wi-Fi", "Wi-Fi", True, [("192.168.1.23", "255.255.255.0")], "AA:BB:CC:11:22:33", 866),
        "Ethernet": nic("Ethernet", "Ethernet", False, [], "AA:BB:CC:44:55:66", 0),
        "vEthernet (WSL)": nic("vEthernet (WSL)", "Virtual", True, [("172.24.48.1", "255.255.240.0")],
                               "00:15:5D:00:00:01", 10000),
        "Loopback Pseudo-Interface 1": nic("Loopback Pseudo-Interface 1", "Loopback", True,
                                          [("127.0.0.1", "255.0.0.0")], "", 1073),
    }
    m.ifaces["Wi-Fi"]["v6"] = ["2001:db8:85a3::8a2e:370:7334"]
    m.primary = "Wi-Fi"
    m.netcfg = {"Wi-Fi": dict(gw4="192.168.1.1", gw6="", dns=["192.168.1.1", "1.1.1.1"], dhcp="Enabled",
                              profile="Home-WiFi-5G", category="Private")}
    m.wifi = {"State": "connected", "SSID": "Home-WiFi-5G", "BSSID": "aa:bb:cc:dd:ee:01", "Network type": "Infrastructure",
              "Radio type": "802.11ax", "Authentication": "WPA3-Personal", "Cipher": "CCMP", "Connection mode": "Profile",
              "Band": "5 GHz", "Channel": "44", "Receive rate (Mbps)": "1201", "Transmit rate (Mbps)": "1201",
              "Signal": "88%"}
    m.wifi_sig.extend(int(84 + 5 * math.sin(i / 9.0) + rnd.randint(-2, 2)) for i in range(120))
    m.pubip = dict(ip="203.0.113.42", isp="Example Telecom", asn="64500", city="Frankfurt", country="Germany",
                   tz="Europe/Berlin", type="IPv4", at=now)

    n_pts = 300
    rx, tx = [], []
    for i in range(n_pts):
        base = 1.6e6 + 1.1e6 * math.sin(i / 17.0) + 0.7e6 * math.sin(i / 5.3)
        burst = (9e6 * math.exp(-((i - 262) ** 2) / 70.0) + 5e6 * math.exp(-((i - 236) ** 2) / 40.0)
                 + 3.5e6 * math.exp(-((i - 291) ** 2) / 25.0))
        rx.append(max(2e4, base + burst + rnd.random() * 3e5))
        tx.append(max(5e3, 2.4e5 + 1.8e5 * math.sin(i / 11.0) + 1.1e6 * math.exp(-((i - 268) ** 2) / 90.0)
                      + 6e5 * math.exp(-((i - 241) ** 2) / 50.0) + rnd.random() * 6e4))
    m.h_rx.extend(rx)
    m.h_tx.extend(tx)
    m.cur = (rx[-1], tx[-1], 1480.0, 920.0)
    m.peak_rx, m.peak_tx = max(rx) * 1.15, max(tx) * 1.2
    elapsed = now - m.start_time
    tot_rx, tot_tx = sum(rx) * (elapsed / n_pts), sum(tx) * (elapsed / n_pts)
    m.sess["Wi-Fi"] = [int(tot_rx), int(tot_tx), int(tot_rx / 900), int(tot_tx / 800)]
    m.sess["vEthernet (WSL)"] = [int(2.2e6), int(1.4e6), 3100, 2500]
    m.rates = {"Wi-Fi": (rx[-1], tx[-1], 1480.0, 920.0), "vEthernet (WSL)": (3e3, 2e3, 6.0, 5.0)}
    m.prev = {
        "Wi-Fi": SimpleNamespace(bytes_recv=int(96.4e9), bytes_sent=int(7.8e9), errin=0, errout=0, dropin=3, dropout=0),
        "vEthernet (WSL)": SimpleNamespace(bytes_recv=int(1.9e8), bytes_sent=int(8.1e7), errin=0, errout=0,
                                           dropin=0, dropout=0),
        "Ethernet": SimpleNamespace(bytes_recv=int(12.1e9), bytes_sent=int(1.2e9), errin=0, errout=0, dropin=0,
                                    dropout=0),
    }
    for name in ("Wi-Fi", "vEthernet (WSL)"):
        m.if_hist[name].extend((rx[-40:] if name == "Wi-Fi" else [3e3 + 2e3 * rnd.random() for _ in range(40)]))
    m.self_cpu, m.self_mem = 0.6, 38 * 1024 * 1024

    def series(lo, hi, lost=()):
        vals = [lo + (hi - lo) * (0.5 + 0.5 * math.sin(i / 6.0 + rnd.random())) for i in range(60)]
        for i in lost:
            vals[i] = None
        return vals
    plans = [(1.5, 5.5, ()), (13, 21, ()), (15, 27, (31,)), (17, 33, ()), (13, 20, ()), (16, 25, ())]
    for tg, (lo, hi, lost) in zip(m.targets, plans):
        tg.hist.extend(series(lo, hi, lost))
    for server, sysn, (lo, hi) in (("192.168.1.1", True, (2, 6)), ("1.1.1.1", True, (13, 20)), ("8.8.8.8", False, (15, 26))):
        m.dns[server] = dict(hist=deque(series(lo, hi), maxlen=30), sys=sysn)
    m.dns_order = ["192.168.1.1", "1.1.1.1", "8.8.8.8"]
    m.conn_check = dict(state="ok", ms=34.0, at=now)

    total_weight = sum(w for _, w, _ in APPS)
    budget = tot_rx + tot_tx
    procs, est = [], []
    for i, (name, w, up_share) in enumerate(APPS):
        tot = budget * w / total_weight
        m.app_usage[name] = dict(rx=tot * (1 - up_share), tx=tot * up_share, first=now - elapsed + 60,
                                 last=now - (0 if i < 5 else rnd.randint(8, 400)))
        rate = (rx[-1] + tx[-1]) * (w / total_weight) * (1.0 if i < 6 else 0.1)
        conns = max(1, int(w * 2))
        procs.append(dict(name=name, pids=1 + (i == 0) * 6, conns=conns, peers=max(1, conns // 2), net_rate=rate))
        for j in range(min(conns, 3)):
            ip, host, _ = DESTS[(i + j) % len(DESTS)]
            est.append(dict(proc=name, pid=1000 + i, proto="TCP", lip="192.168.1.23", lport=50000 + i * 7 + j,
                            rip=ip, rport=443 if j else 5228 if name == "Discord.exe" else 443,
                            state="ESTABLISHED", act=rate))
    m.app_usage["(unattributed)"] = dict(rx=budget * 0.012, tx=budget * 0.004, first=now - elapsed, last=now - 30)
    for ip, host, w in DESTS:
        m.dest_usage[ip] = [tot_rx * w / 22.0, tot_tx * w / 40.0]
        m._dns_cache[ip] = host
    procs.sort(key=lambda p: -p["net_rate"])
    est.sort(key=lambda e: -e["act"])
    m.conn = SimpleNamespace(
        updated=now, error=None, states=Counter({"ESTABLISHED": 41, "TIME_WAIT": 9, "CLOSE_WAIT": 2, "SYN_SENT": 1, "UDP": 63}),
        est=est, procs=procs, total=116,
        listen=[("TCP", "0.0.0.0", 135, "svchost.exe"), ("TCP", "0.0.0.0", 445, "System"), ("TCP", "127.0.0.1", 5432, "postgres.exe"),
                ("TCP", "0.0.0.0", 3389, "svchost.exe"), ("TCP6", "::", 5357, "System"), ("UDP", "0.0.0.0", 5353, "chrome.exe")],
        remotes=[(ip, int(w * 3), ["chrome.exe"]) for ip, _, w in DESTS])

    for age, lvl, msg in ((2400, "info", "Wi-Fi roamed to aa:bb:cc:dd:ee:02 (Home-WiFi-5G)"), (1500, "warn", "High latency: 312 ms"),
                          (1380, "ok", "Back online"), (900, "ok", "Speed test: ↓ 412 Mbps  ↑ 38.4 Mbps  ping 14 ms"),
                          (200, "info", "Adapter up: vEthernet (WSL)")):
        m.events.appendleft((now - age, lvl, msg))
    m.speed.update(state="done", results=[
        dict(at=now - 900, dl=412e6 / 8, ul=38.4e6 / 8, lat=14.2, jit=1.8, server="Cloudflare", idle=14.0, load_dl=22.0,
             load_ul=31.0, bloat=17.0, grade="A"),
        dict(at=now - 9000, dl=398e6 / 8, ul=36.9e6 / 8, lat=15.1, jit=2.2, server="Cloudflare", idle=15.0, load_dl=61.0,
             load_ul=118.0, bloat=103.0, grade="C")])

    for ip, mac, name, vendor, private, router in (
            ("192.168.1.1", "AA:BB:CC:00:00:01", "router.lan", None, False, True),
            ("192.168.1.12", "B8:27:EB:12:34:56", "homeserver.lan", "Raspberry Pi", False, False),
            ("192.168.1.31", "3E:7A:51:9C:20:11", "pixel-phone.lan", None, True, False),
            ("192.168.1.44", "AA:BB:CC:00:00:44", "living-room-tv.lan", None, False, False),
            ("192.168.1.58", "9A:15:C3:77:0D:42", "", None, True, False),
            ("192.168.1.77", "AA:BB:CC:00:00:77", "printer.lan", None, False, False)):
        m.lan.append(dict(ip=ip, mac=mac, vendor=vendor, private=private, router=router))
        m._dns_cache[ip] = name
    m.trace.update(running=False, host="1.1.1.1", lines=[
        "Tracing route to 1.1.1.1 over a maximum of 20 hops", "  1     2 ms     2 ms     3 ms  192.168.1.1",
        "  2     9 ms     8 ms     9 ms  203.0.113.1", "  3    10 ms    11 ms    10 ms  198.51.100.9",
        "  4    14 ms    13 ms    14 ms  198.51.100.45", "  5    13 ms    14 ms    13 ms  1.1.1.1", "Trace complete."])

    from datetime import date, timedelta
    today = date.fromtimestamp(now)
    for d in range(30):
        key = (today - timedelta(days=d)).isoformat()
        scale = 0.4 + 1.2 * rnd.random() + (1.5 if d % 7 in (5, 6) else 0)
        day_rx, day_tx = int(4.2e9 * scale), int(3.1e8 * scale)
        store.days[key] = [day_rx, day_tx]
        store.apps[key] = {name: [int(day_rx * w / total_weight), int(day_tx * w / total_weight)] for name, w, _ in APPS}
    profile = [0.8, 0.5, 0.3, 0.2, 0.2, 0.3, 0.8, 1.8, 2.6, 2.8, 2.9, 3.0, 3.4, 3.0, 2.8, 3.0, 3.6, 4.4, 5.6, 7.2,
               8.4, 8.8, 6.2, 2.4]
    psum = sum(profile)
    for d in range(30):
        key = (today - timedelta(days=d)).isoformat()
        tot = store.days[key][0] + store.days[key][1]
        store.hours[key] = [int(tot * v / psum) for v in profile]
        mon = 3600.0 * (22 + rnd.random() * 2) if d else 3600.0 * 14.5
        outs = rnd.choice([0, 0, 0, 1, 1, 2]) if d else 1
        down = outs * rnd.uniform(40, 420)
        n_lat = int(mon / 3)
        store.health[key] = dict(mon=mon, down=down, out=outs, lat_sum=n_lat * rnd.uniform(15, 27), lat_n=n_lat)
    store.outages = [
        dict(start=int(now - 3 * 3600 - 130), end=int(now - 3 * 3600), secs=130, kind="OFFLINE",
             start_time="2026-03-14 11:29:58", end_time="2026-03-14 11:32:08", duration="00:02:10"),
        dict(start=int(now - 86400 - 3700), end=int(now - 86400 - 3300), secs=400, kind="OFFLINE",
             start_time="2026-03-13 12:10:20", end_time="2026-03-13 12:17:00", duration="00:06:40"),
        dict(start=int(now - 4 * 86400 - 600), end=int(now - 4 * 86400 - 560), secs=40, kind="NO LINK",
             start_time="2026-03-10 18:41:00", end_time="2026-03-10 18:41:40", duration="00:00:40")]
    store.sessions = [
        dict(start=int(now - 86400 * 1 - 7000), end=int(now - 86400 * 1), secs=7000, rx=int(1.9e9), tx=int(1.4e8)),
        dict(start=int(now - 86400 * 2 - 4000), end=int(now - 86400 * 2), secs=4000, rx=int(8.2e8), tx=int(6.1e7)),
        dict(start=int(now - 86400 * 3 - 12000), end=int(now - 86400 * 3), secs=12000, rx=int(3.7e9), tx=int(2.2e8)),
    ]
    return m, home
