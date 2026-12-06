# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [2.1.0] - 2026-12-05

First public release.

### Added
- Six pages: Overview, Apps, Connections, Interfaces, Diagnostics, History
- Live download / upload charts, session totals, daily history that survives restarts
- **Usage by app** (session, today, 7 days, 30 days) with filter and sorting, and top destinations grouped by domain
- Connection list with process names, reverse DNS, filter, sort, scroll and a listening-ports view
- **Devices on this network**: passive list from the ARP cache (router and this PC marked, private / randomised MACs flagged)
- Latency over TCP and ICMP, gateway ping, jitter, packet loss, IPv6 check, captive-portal detection,
  connection quality score with a **voice-call MOS estimate**, and a one-line diagnosis
- Built-in speed test with a **bufferbloat grade** (latency under load, A+ to F), DNS server health checks, traceroute
- **Availability tracking**: outages are recorded (start, duration), 30-day availability %, downtime and average latency
  on the History page, per-day availability column and `daily-health.csv`
- **Usage by hour of day** for the last 7 days (busiest hour) on the History page
- **`--once` / `--json`**: headless health summary for scripts and cron (exit code 0 online, 2 degraded, 1 offline)
- Wi-Fi details on Windows (SSID, BSSID, band, channel, signal, rates, security)
- Alerts: outage / recovery (with outage length), IP change, adapter changes, Wi-Fi roaming and weak signal, high latency,
  packet loss, sustained traffic, per-app and daily / monthly data caps
- 21 colour themes (`c` / `C`, `--theme`)
- ECO mode (`z`, `--eco`) and below-normal process priority for minimal resource use
- Data folder next to the script (`NETPULSE_HOME` to override) with daily CSV logs, session reports, JSON snapshots,
  Excel-friendly `daily-usage.csv` / `app-usage.csv` / `daily-health.csv`, automatic clean-up and protection against
  damaged files
- Test-suite, CI for Windows / Linux, release workflow, issue and PR templates

[2.1.0]: https://github.com/q31r/netpulse/releases/tag/v2.1.0
