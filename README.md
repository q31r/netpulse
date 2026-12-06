<div align="center">

# NETPULSE

**A live, full-screen network command-center for your terminal.**
Real-time traffic, per-app usage, latency, DNS, Wi-Fi, speed test, alerts and history, in one lightweight Python script.

[![CI](https://github.com/q31r/netpulse/actions/workflows/ci.yml/badge.svg)](https://github.com/q31r/netpulse/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![Platforms](https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey)

<img src="docs/screenshots/overview.png" alt="NETPULSE overview page" width="900">

</div>

> The screenshots in this repository are rendered by the real UI from synthetic demo data.
> They contain no real network information.

## Why NETPULSE?

Task Manager tells you *that* the network is busy. NETPULSE tells you **who** is using it, **how good** the connection
really is, and **what happened** while you were away, without a heavy GUI and with almost no CPU.

## Features

**Live traffic**
- Download / upload charts, current, average and peak speed, packets/s, errors and drops
- Session totals since the script started, plus daily history that survives restarts
- Bits or bytes, 21 colour themes, fully responsive layout (works from 44 columns up to ultra-wide)

**Who is using the internet**
- **Usage by app** since the session started (or today / 7 days / 30 days), with share bars
- Top destinations grouped by domain (reverse DNS), active connections with process names, listening ports
- Filter, sort and scroll the connection list

**Connection quality**
- Latency, jitter and packet loss over TCP and ICMP, gateway ping, IPv6 reachability
- One-line **diagnosis** ("Router OK, internet down - ISP problem", captive portal, DNS failure...)
- Quality score with a voice-call **MOS** estimate and a "good for web / video / calls / gaming" verdict
- DNS server health (direct UDP queries), traceroute
- Built-in **speed test with a bufferbloat grade** (how much latency rises while the line is busy)
- **Availability tracking**: every outage is recorded; the History page shows 30-day availability, downtime and a
  per-day availability column (handy evidence when talking to your ISP)

**Local network**
- Interface, IPv4/IPv6, gateway, DNS, DHCP, MAC, link speed; Wi-Fi SSID, BSSID, band, channel, signal (dBm), rates, security (Windows)
- **Devices on this network** (passive, from the ARP cache): IP, name, MAC, router / this PC, randomised-MAC hint
- Public IP, ISP, ASN and location (optional)

**Alerts and logs**
- Outage / recovery, IP change, adapter up/down, Wi-Fi roaming and weak signal, high latency, packet loss, sustained high traffic,
  per-app and daily/monthly data caps, optional terminal bell
- Daily CSV log with human units (Mbps, MB), readable text report for every session, JSON snapshots, Excel-friendly summaries
- **`--once`**: a headless, scriptable health check (text or JSON, meaningful exit code)

**Light on resources**
- Background probes are throttled, redraws happen only when data changes, the process runs at below-normal priority,
  and an **ECO mode** (`z` / `--eco`) goes even lower. See [Resource usage](#resource-usage).

## Screenshots

| Apps | Connections |
|---|---|
| <img src="docs/screenshots/apps.png" width="440"> | <img src="docs/screenshots/connections.png" width="440"> |
| **Diagnostics** | **History** |
| <img src="docs/screenshots/diagnostics.png" width="440"> | <img src="docs/screenshots/history.png" width="440"> |
| **Interfaces** | **Help overlay** |
| <img src="docs/screenshots/interfaces.png" width="440"> | <img src="docs/screenshots/help.png" width="440"> |

<details>
<summary>Themes</summary>

| Dracula | Nord | Paper (light terminals) |
|---|---|---|
| <img src="docs/screenshots/theme-dracula.png" width="290"> | <img src="docs/screenshots/theme-nord-apps.png" width="290"> | <img src="docs/screenshots/theme-paper.png" width="290"> |

Available: `ocean` `neon` `sunset` `forest` `mono` `aurora` `dracula` `nord` `gruvbox` `solarized` `cyberpunk` `matrix`
`rose` `lava` `ice` `candy` `midnight` `mint` `gold` `contrast` `paper`
</details>

## Quick start

Requires **Python 3.10+**. On Windows, use [Windows Terminal](https://aka.ms/terminal) for the best look.

```bash
git clone https://github.com/q31r/netpulse.git
cd netpulse
pip install -r requirements.txt
python netpulse.py
```

Or install it as a command:

```bash
pip install .          # then run:  netpulse
```

Handy variations:

```bash
python netpulse.py --bits --theme dracula       # Mbps and a different look
python netpulse.py --log                        # also write a daily CSV log
python netpulse.py --eco                        # lowest possible CPU use
python netpulse.py --daily-cap-gb 5 --alert-app-mb 500
python netpulse.py --no-public-ip               # never contact the IP-info service
python netpulse.py --once --json                # no UI: one JSON health report (for scripts / cron)
```

On Windows you can also double-click [`netpulse.bat`](netpulse.bat).

## Pages

| Key | Page | What you get |
|---|---|---|
| `1` | **Overview** | live charts, usage, local network, internet health, top apps |
| `2` | **Apps** | usage by app (session / today / 7 days / 30 days), top destinations, summary |
| `3` | **Connections** | active connections or listening ports, filter / sort / scroll |
| `4` | **Interfaces** | every adapter with rates and totals, primary interface, Wi-Fi details, devices on the network |
| `5` | **Diagnostics** | latency (TCP + ICMP), DNS servers, speed test + bufferbloat, traceroute, events and alerts |
| `6` | **History** | daily usage and availability for 30 days, totals, outages, usage by hour, recent sessions, top apps |

## Keyboard

| Key | Action | Key | Action |
|---|---|---|---|
| `q` | quit | `1`-`6`, `←` `→` | switch page |
| `h` / `?` | help | `p` | pause / resume display |
| `u` | bits / bytes | `c` / `C` | next / previous theme |
| `z` | ECO mode | `v` | count virtual adapters in totals |
| `r` | reset session | `i` | public-IP lookup on / off |
| `e` | export snapshot + CSV summaries | `m` | Apps scope: session / today / 7d / 30d |
| `o` | sort (apps / connections) | `l` | connections / listening ports |
| `/` | filter connections / apps | `↑ ↓ PgUp PgDn Home End` | scroll |
| `s` | speed test (press twice) | `t` | traceroute |

## Command-line options

| Option | Description |
|---|---|
| `--interval SECONDS` | sampling interval (default `1.0`) |
| `--fps N` | maximum redraw rate (default `2`; the screen only redraws when data changes) |
| `--bits` | show speeds in bits/s |
| `--theme NAME` / `--list-themes` | colour theme / list themes |
| `--eco` | ultra-light mode (also toggled with `z`) |
| `--no-public-ip` | never contact the public-IP service |
| `--targets HOST:PORT,...` | TCP latency targets (default Cloudflare, Google DNS, Quad9) |
| `--history N` | chart history length |
| `--log [CSV]` | write a metrics CSV (default: one file per day in `log/csv/`) |
| `--log-interval S` | seconds between CSV rows (default `5`) |
| `--no-store` | do not keep history on disk |
| `--daily-cap-gb N`, `--monthly-cap-gb N` | warn at 80 % / 100 % of a data cap |
| `--alert-rate-mb N` | alert on sustained traffic above N MB/s |
| `--alert-latency-ms N` | high-latency alert threshold (default `250`) |
| `--alert-app-mb N` | alert when one app exceeds N MB in a session |
| `--bell` | terminal bell on warnings |
| `--once [SECONDS]` | no UI: measure, print a summary and exit (exit code `0` online, `2` degraded, `1` offline) |
| `--json` | with `--once`: machine-readable output |
| `--version` | print the version |

## Where your data goes

Everything is stored locally in a `log/` folder next to `netpulse.py` (or `~/.netpulse` if that folder is not writable
or NETPULSE was installed with `pip`). Set the `NETPULSE_HOME` environment variable to choose another folder.

```
log/
 ├─ README.txt                 what each file is
 ├─ daily-usage.csv            total download / upload per day (open in Excel)
 ├─ daily-health.csv           availability, downtime, outages and latency per day
 ├─ app-usage.csv              per-app usage per day, last 30 days
 ├─ csv/netpulse-YYYY-MM-DD.csv  live metrics, one file per day (with --log)
 ├─ reports/session-*.txt      readable report of every finished session
 ├─ snapshots/snapshot-*.json  full dumps created with the E key
 └─ usage / apps / sessions / health / hours / outages / config .json   internal data (plain JSON)
```

Damaged files are never overwritten (they are kept as `*.corrupt-<timestamp>`), and old snapshots, reports and CSV files
are cleaned up automatically. Details: [docs/DATA_FILES.md](docs/DATA_FILES.md).

## How per-app usage works (and its limits)

Windows does not report bandwidth per process without kernel tracing. NETPULSE therefore uses a transparent estimate:

1. It measures the **real** bytes that crossed your network adapters (exact).
2. Every few seconds it splits those bytes between the apps that own network sockets, in proportion to each app's I/O
   activity during that interval, and accumulates the result.

So the **totals are exact**, while the **split between apps is an estimate**. It reliably surfaces the big consumers,
but do not use it for billing. Traffic carried by a local proxy or VPN client is attributed to that client.
More in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Resource usage

NETPULSE is designed to stay out of your way:

- background probes run at relaxed intervals; processes that need spawning (`ping`, `netsh`, PowerShell) are throttled
- the UI sleeps on the keyboard queue and redraws only when new data arrived
- it lowers its own CPU priority (below normal) at start-up
- **ECO mode** slows sampling, probes and redraws further (typically less than half the CPU)

Typical use is around 1 % of one core in normal mode and well under that in ECO mode, with roughly 40 MB of RAM.
Numbers depend on your machine and terminal.

## Privacy

NETPULSE has **no telemetry** and sends nothing about you anywhere. Its optional outbound requests are:

| Purpose | Destination | When |
|---|---|---|
| Public IP / ISP lookup | `ipwho.is` (fallback `api.ipify.org`) | unless `--no-public-ip` / key `i` |
| Captive-portal check | `msftconnecttest.com`, `connectivitycheck.gstatic.com` | periodically |
| Latency probes | TCP/ICMP to `1.1.1.1`, `8.8.8.8`, `9.9.9.9`, Cloudflare IPv6 and your gateway | periodically (`--targets` to change) |
| DNS health | UDP queries to your configured DNS servers, `1.1.1.1`, `8.8.8.8` | periodically |
| Speed test | `speed.cloudflare.com` (fallback `speedtest.tele2.net`) | only when you press `s` twice |
| Reverse DNS | your system resolver, for remote IPs and LAN devices shown in the UI | on demand |
| Bufferbloat probe | TCP connections to `1.1.1.1:443` | only during the speed test |

The device list reads the operating system's ARP cache with `arp` (or `/proc/net/arp`). It never scans your network.

## Platform support

| Feature | Windows | Linux | macOS |
|---|:-:|:-:|:-:|
| Traffic, charts, history, logs, alerts | yes | yes | yes |
| Latency, DNS health, speed test, traceroute | yes | yes (needs `ping`, `traceroute`) | yes |
| Availability tracking, hourly usage, `--once` | yes | yes | yes |
| Gateway / DNS / DHCP / network profile | PowerShell | `/proc`, `resolv.conf` | not yet |
| Devices on the network (ARP cache) | yes | yes | yes |
| Wi-Fi details (SSID, signal...) | `netsh` | not yet | not yet |
| Connections and per-app usage | yes | own processes unless root | needs `sudo` |

NETPULSE is developed and used on Windows 10/11 with Windows Terminal. The test-suite runs on Windows and Linux in CI; macOS support is best-effort.

## Troubleshooting

See [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md): garbled boxes, "Access denied", empty Wi-Fi panel, high CPU, and more.

## Development

```bash
pip install -e ".[dev]"
python -m pytest            # no network needed
ruff check .
```

Project layout:

```
netpulse.py            the whole application (single file by design)
tests/                 pytest suite
docs/                  architecture, data formats, troubleshooting, screenshots
.github/               CI, release workflow, issue / PR templates
```

Contributions are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) and the [Code of Conduct](CODE_OF_CONDUCT.md).
Security issues: see [SECURITY.md](SECURITY.md). Release notes: [CHANGELOG.md](CHANGELOG.md).

## License

[MIT](LICENSE) - made by [q31r](https://github.com/q31r).
