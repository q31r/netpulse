# Data files

All files live in the data folder: `log/` next to `netpulse.py`, otherwise `~/.netpulse` (used when the folder is not
writable or when installed with `pip`). Set `NETPULSE_HOME` to override. Units: **1 MB = 1024 x 1024 bytes**.

| File | Format | Written | Purpose |
|---|---|---|---|
| `README.txt` | text | start-up | explains the folder |
| `daily-usage.csv` | CSV | exit, key `e` | total download / upload per day |
| `daily-health.csv` | CSV | exit, key `e` | availability, downtime, outages, average latency per day |
| `app-usage.csv` | CSV | exit, key `e` | per-app usage per day (last 30 days, **estimated split**) |
| `csv/netpulse-YYYY-MM-DD.csv` | CSV | with `--log` | live metrics, one file per day |
| `reports/session-*.txt` | text | exit (sessions of 10 s or more) | readable session report |
| `snapshots/snapshot-*.json` | JSON | key `e` | full state dump (may contain private data: review before sharing) |
| `usage.json` | JSON | every ~30 s | `{"YYYY-MM-DD": [down_bytes, up_bytes]}` |
| `apps.json` | JSON | every ~30 s | `{"YYYY-MM-DD": {"app.exe": [down_bytes, up_bytes]}}` (top 150 apps per day) |
| `sessions.json` | JSON | exit | list of finished sessions (last 50) |
| `health.json` | JSON | every ~30 s | `{"YYYY-MM-DD": {"mon": monitored_s, "down": offline_s, "out": outages, "lat_sum": ms, "lat_n": samples}}` |
| `hours.json` | JSON | every ~30 s | `{"YYYY-MM-DD": [24 byte counts, one per local hour]}` |
| `outages.json` | JSON | on recovery | the last 100 outages: start, end, duration, kind (`OFFLINE` / `NO LINK`) |
| `config.json` | JSON | exit | theme, units, ECO mode, virtual adapters |

JSON files are valid JSON with one entry per line so they are pleasant to read and diff.
CSV files are written with a UTF-8 BOM so Excel shows non-Latin text correctly.

## `csv/netpulse-YYYY-MM-DD.csv`

| Column | Meaning |
|---|---|
| `time` | local time, `YYYY-MM-DD HH:MM:SS` |
| `down_Mbps`, `up_Mbps` | current speed in megabits per second |
| `session_down_MB`, `session_up_MB` | traffic since the session started |
| `status` | `ONLINE`, `DEGRADED`, `OFFLINE`, `NO LINK`, `STARTING` |
| `avg_latency_ms` | average of the internet targets |
| `max_packet_loss_pct` | worst packet loss among the internet targets |
| `gateway_ms` | ICMP latency to the router (empty if unknown) |
| `dns_ms` | average last DNS query time |
| `adapter`, `wifi_ssid`, `wifi_signal_pct`, `public_ip` | context (empty when not available) |
| `top_app` | app with the highest estimated current traffic |

## `daily-health.csv`

| Column | Meaning |
|---|---|
| `date` | day |
| `monitored_hours` | how long NETPULSE watched the connection that day |
| `downtime_minutes` | time the status was `OFFLINE` or `NO LINK` |
| `outages` | number of finished outages |
| `availability_pct` | `100 x (1 - downtime / monitored)`; only counts the time NETPULSE was running |
| `avg_latency_ms` | average latency to the internet targets |

## `sessions.json` record

```json
{"start": 1796160000, "end": 1796163000, "secs": 3000, "rx": 123456789, "tx": 2345678,
 "start_time": "2026-12-02 12:00:00", "end_time": "2026-12-02 12:50:00", "duration": "00:50:00",
 "down": "117.7 MB", "up": "2.2 MB", "total": "119.9 MB", "iface": "Wi-Fi",
 "apps": [{"name": "chrome.exe", "down": "80.1 MB", "up": "1.0 MB", "total": "81.1 MB", "share_pct": 67.6,
           "down_bytes": 83984998, "up_bytes": 1048576}],
 "note": "per-app numbers are estimated"}
```

Older records that stored `apps` as `[name, down, up]` lists are still read correctly.

## Housekeeping

* Writes are atomic (temporary file + replace), so a crash cannot leave half-written files.
* A damaged JSON file is renamed to `<name>.corrupt-<timestamp>` instead of being overwritten.
* Cleaned up automatically at start-up: 40 snapshots, 90 reports and 60 daily CSV files are kept.
* `--no-store` disables history files entirely (CSV logging with `--log` is independent).
