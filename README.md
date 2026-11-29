# Jio TV Dashboard

A small Windows-hosted local dashboard for controlling an Android TV box you own and have already authorized with ADB. It offers a status check, navigation keys, approved app launch buttons, and file upload to the TV's Download folder.

## Requirements

- Windows 10/11 on the same private Wi-Fi/LAN as the TV.
- Python 3.10+ (`py -3 --version`).
- Android Platform Tools (`adb`) on `PATH`, or set `JIO_TV_ADB` to the full `adb.exe` path.
- The TV has ADB debugging enabled and has accepted this PC's RSA authorization prompt.
- Python package: `cryptography`.

## Quick start

1. Install Platform Tools and Python. In PowerShell, run `py -3 -m pip install -r requirements.txt` from this folder.
2. On the TV, enable ADB debugging and approve this PC's key on the TV screen. Connect it with `adb connect TV_IP:5555` (or pair using the TV's Wireless debugging screen, if available).
3. Find the PC's IPv4 address on the same Wi-Fi. Set the environment values for this terminal, for example:

   ```powershell
   $env:JIO_TV_SERIAL = '192.168.1.50:5555'
   $env:JIO_TV_BIND = '192.168.1.20'
   $env:JIO_TV_ADB = 'adb'
   ```

   `JIO_TV_SERIAL` is the ADB endpoint shown by `adb devices`; `JIO_TV_BIND` is this PC's LAN IPv4 address. For a non-/24 subnet, set `JIO_TV_ALLOW_NETWORK` to the correct CIDR (for example `192.168.1.0/24`).
4. Start the server: `py -3 dashboard.py --bind $env:JIO_TV_BIND`.
5. For one-click startup later, run `Run Dashboard.cmd` and enter those two addresses. On another device on that LAN, open `https://PC_IP:8743/`. The first launch creates a random password and a local TLS certificate. The browser may warn that the certificate is self-signed; only continue for the exact PC address on your own LAN. Do not expose port 8743 to the internet.
6. Get the password locally with `Show Dashboard Password.cmd`. Username is `tv`. The random password is encrypted with Windows DPAPI for the current account and is not stored in this repository.

Optional: run `Allow Dashboard on Wi-Fi.cmd` from an elevated terminal to add a Private-profile firewall rule restricted to the local subnet. It does not open a router port.

## Device compatibility and limits

This copy was built for an authorized Jio JMSD200A running Android 11. The device model check is intentional. The app list is a fixed allowlist; the server does not accept arbitrary shell commands. The TV must already trust the PC's ADB key. This project does not bypass ADB pairing, device-owner policy, provisioning, DRM, or provider restrictions. A JHSC200 model is different and is not verified by this dashboard.

The browser-to-PC connection uses HTTPS and a random Basic-auth password. The TV control path uses ADB on the LAN. Keep both devices on a trusted private network, remove the firewall rule when no longer needed, and turn off ADB debugging when you are done. Uploads are limited to 64 MiB and saved under `/sdcard/Download/TV-Dashboard/`.

## Configuration

| Variable/option | Purpose |
|---|---|
| `JIO_TV_SERIAL` / `--serial` | Authorized TV endpoint (`adb devices` format) |
| `JIO_TV_ADB` / `--adb` | ADB executable; defaults to `adb` on `PATH` |
| `JIO_TV_BIND` / `--bind` | PC's private IPv4 address |
| `JIO_TV_ALLOW_NETWORK` / `--allow-network` | Allowed client subnet; defaults to the bind address's `/24` |

Password and certificate files are stored under `%LOCALAPPDATA%\JioTVDashboard`, outside the source folder.
