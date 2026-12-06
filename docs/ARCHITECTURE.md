# Architecture

NETPULSE is a single file, `netpulse.py`, on purpose: it is easy to copy, audit and run anywhere Python runs.
This page explains how it is organised and why it stays light.

## Overview

```
 background threads (data collection)                    main thread (UI)
 ─────────────────────────────────────                   ─────────────────────────────
 sampler        adapter counters, rates, session  ─┐      sleep on the key queue (2-4 wake-ups / s)
 conn scanner   sockets, processes, attribution    │      when `version` changed or a key arrived:
 probes         TCP / ICMP latency, gateway        ├─►  Monitor.snapshot() ─► Dashboard ─► rich.Live
 dns / captive  DNS health, captive portal         │      (immutable copy of everything the UI needs)
 netcfg / wifi  gateway, DNS, Wi-Fi (Windows)      │
 public IP      optional lookup                    │
 alerts / log   events, CSV                        ─┘
```

* **`Monitor`** owns all state and all worker threads. Workers only write to it under a lock; the UI never touches the
  network or the operating system.
* **`snapshot()`** builds one immutable `SimpleNamespace` with everything the screen needs. Rendering therefore never
  races with data collection, and pausing the display is just "keep drawing the old snapshot".
* **`Dashboard`** is a `rich` renderable. Each page builds a `Layout`; every panel is a `Fit` widget that receives the
  *exact* width and height it may draw into, so the interface is responsive without any manual size arithmetic.
* **`Store`** persists history (daily totals, per-app usage, sessions, config) and writes reports and CSV files.

## Why it is cheap

| Technique | Where |
|---|---|
| Redraw only when the sampler produced new data (`Monitor.version`) | main loop |
| Block on the key queue instead of polling; blocking `getwch()` on Windows | main loop, key reader |
| Probes that spawn processes (`ping`, `netsh`, PowerShell) are throttled; PowerShell only re-runs when adapters change | workers |
| Snapshot cache (`snapshot(max_age=...)`) for background consumers | alerts, CSV log |
| Below-normal process priority at start-up | `main()` |
| **ECO mode** multiplies every interval | `Monitor._iv()` |

## Per-app usage estimation

Operating systems do not expose "bytes per process" without kernel tracing (ETW on Windows, packet capture elsewhere).
NETPULSE does not need admin rights or drivers, so it uses a calibrated estimate:

1. The sampler keeps exact per-adapter byte counters (virtual adapters such as VPN / Hyper-V / WSL are excluded by
   default so traffic is not counted twice; key `v` toggles this).
2. Every scan (a few seconds) the conn scanner collects the processes that own non-loopback network sockets
   (established TCP connections and bound UDP sockets, e.g. QUIC) and each process's I/O counter delta.
3. The *real* bytes moved by the adapters since the last scan are split between those processes in proportion to their
   I/O delta (falling back to socket counts when no I/O information is available). Traffic that cannot be assigned
   goes to `(unattributed)`.
4. Each process's share is further divided across its remote IPs, which gives the "top destinations" list.

Properties: totals always equal the real adapter counters, the split is an estimate, and loopback traffic never counts. Download / upload shares of an app follow the overall ratio of the
interval, because the OS does not report direction per process.

## Availability tracking

The alert loop samples the connection status every few seconds and adds the monitored time, the time spent `OFFLINE` /
`NO LINK` and a latency sample to `health.json`. A status change must persist for three samples (debounce) before it
counts, so a single lost probe never creates an outage. When the connection returns, the outage (start, duration) is
saved to `outages.json`. Availability therefore only reflects the time NETPULSE was actually running.

## Network devices

The device list is passive: it parses the operating system's ARP cache (`arp -a`, `arp -an`, `/proc/net/arp`), skips
incomplete, broadcast and multicast entries, marks the router and flags locally-administered (randomised) MAC addresses.
The vendor table is intentionally tiny (virtualisation and Raspberry Pi prefixes) so that nothing is mislabelled.

## Data flow of a session

```
start ─► Store loads usage / apps / sessions / config (damaged files are set aside, never overwritten)
run   ─► counters ─► attribution ─► in-memory session + Store (saved every ~30 s, atomically)
exit  ─► sessions.json record, log/reports/session-*.txt, daily-usage.csv, app-usage.csv
```

## Robustness

* Every worker runs under `Monitor._guard`, which restarts it after an error instead of letting it die silently.
* Every widget is wrapped by `Fit`, which turns an exception into an inline message instead of crashing the screen.
* Data files are written atomically and damaged ones are set aside instead of overwritten.

## Tests

`tests/` contains a pytest suite that never touches the network or the user's real data. `tests/demo_data.py` builds a
complete, synthetic `Monitor` without starting threads; the UI tests render every page at many sizes and every theme,
probes are tested against local sockets, and the attribution maths is checked for conservation of bytes.
