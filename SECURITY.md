# Security policy

## Supported versions

Only the latest release receives security fixes.

## Reporting a vulnerability

Please **do not open a public issue**. Use GitHub's private reporting:
**Security tab > Report a vulnerability** (`https://github.com/q31r/netpulse/security/advisories/new`).
Include the version, your OS and clear steps to reproduce. You can expect an acknowledgement within a few days.

## What NETPULSE does (security-relevant facts)

* It is a local, read-only monitor: it opens **no listening sockets** and runs no server.
* It only makes the outbound requests listed in the README's *Privacy* section. There is no telemetry.
* It executes a few fixed system commands (`ping`, `arp`, `netsh`, `tracert` / `traceroute`, PowerShell `Get-NetIPConfiguration`)
  with arguments that are never taken from untrusted input (the only user-controlled value is the `--targets` host list,
  passed as separate arguments, never through a shell).
* It stores history and logs in a local folder; snapshots (key `e`) can contain your public IP, Wi-Fi name and app names.
  Review them before sharing.
