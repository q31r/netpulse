# Troubleshooting

## Boxes, question marks or misaligned borders
Use a terminal and font with good Unicode support. On Windows, **Windows Terminal** with *Cascadia Mono / Code* is
recommended. The old `conhost` window works but may lack some glyphs; try a font such as *Consolas* or *Cascadia*.
Resize the window after changing the font.

## "Window too small" or a cut-off layout
The layout adapts from 44 x 9 up to very large windows, but small windows show fewer panels. Try at least 120 x 30 for
the full Overview page.

## "Access denied (run as Administrator)" in the Connections page
Listing sockets of other users' processes needs more privileges on some systems. On Windows, start the terminal as
Administrator. On macOS use `sudo`. On Linux you only see your own processes without root.

## The Wi-Fi panel is empty
Wi-Fi details come from `netsh wlan show interfaces` and are Windows-only. NETPULSE reads English field names, so on a
non-English Windows some fields may be blank. Make sure the Wi-Fi adapter is connected.

## Gateway / DNS show "-"
They are read with PowerShell (`Get-NetIPConfiguration`) on Windows and from `/proc` on Linux. If PowerShell is blocked by
policy they stay empty; everything else keeps working.

## Per-app numbers look odd
They are an *estimate* (see [ARCHITECTURE.md](ARCHITECTURE.md)). Traffic that goes through a local proxy or VPN client is
attributed to that client. Disk-heavy programs can attract a larger share than their network traffic deserves.

## CPU use seems high
Press `z` (or start with `--eco`). Also check that the window is not extremely large, since a bigger screen needs more
drawing. If you run `--log` with a very small `--log-interval`, increase it.

## The speed test fails
It uses `speed.cloudflare.com` (fallback `speedtest.tele2.net`, download only). Networks that block these hosts will show
"no connection to speed servers".

## Public IP shows "unavailable"
`ipwho.is` and `api.ipify.org` may be blocked on your network. Use `--no-public-ip` to turn the lookup off.

## Files in `log/` are missing or the folder is elsewhere
If the folder next to `netpulse.py` is not writable, `~/.netpulse` is used instead. Set `NETPULSE_HOME` to pick a folder.
A line in the **History** page tells you if a data file was damaged and set aside.

## `daily-usage.csv` is not updating
Excel locks open files on Windows. Close the file (or open a copy); NETPULSE will update it on the next export.

## Reporting a bug
Open an issue and include your version (`python netpulse.py --version`), OS, terminal, Python version, the terminal size and
what you saw. **Remove private data** (public IP, Wi-Fi name, MAC addresses) from anything you attach.
