# Neewer BLE-to-HTTP Bridge (Windows)

A small background app that runs on a Windows PC near your Neewer light, keeps a
Bluetooth connection to it, and exposes an HTTP API so Home Assistant (which may
be too far from the light) can control it over the network.

```
Home Assistant  ──HTTP──▶  Windows PC (this bridge)  ──Bluetooth LE──▶  Neewer TL60
```

## Requirements

- Windows 10/11 with a working Bluetooth adapter that can already see the light.
- [Python 3.10+](https://www.python.org/downloads/) (tick *"Add python.exe to PATH"* during install).
- [NSSM](https://nssm.cc/download) (to run it as a service) — unzip and note the path to `nssm.exe`.

## 1. Install

Open **PowerShell** in this `windows-bridge` folder and install the Python dependencies:

```powershell
python -m pip install -r requirements.txt
```

## 2. Configure

Find your light's Bluetooth address (turn the light on first):

```powershell
python neewer_bridge.py --scan
```

You'll see something like:

```
  A1:B2:C3:D4:E5:F6   NEEWER-TL60   (rssi -52 dBm)
```

Copy `config.example.ini` to `config.ini` and paste the address in:

```ini
[light]
address = A1:B2:C3:D4:E5:F6

[server]
host = 0.0.0.0
port = 8787
api_key =
```

Optionally set `api_key` to a secret string; if you do, Home Assistant must send
the same key (the integration has a field for it).

## 3. Test it (foreground)

```powershell
python neewer_bridge.py
```

From another machine on your LAN (or the same PC), check it works:

```powershell
curl http://<windows-pc-ip>:8787/api/status
curl -X POST http://<windows-pc-ip>:8787/api/power -H "Content-Type: application/json" -d "{\"on\": true}"
```

Press `Ctrl+C` to stop, then set it up as a service.

## 4. Run as a Windows service (NSSM)

> **Bluetooth + services caveat:** Windows Bluetooth LE usually does **not**
> work under the default *Local System* service account. Run the service as a
> normal Windows user account (one that has already used the light) by passing
> `-User` / `-Password`.

```powershell
# Run PowerShell as Administrator, in this folder:
.\install-service.ps1 -Nssm "C:\path\to\nssm.exe" -User ".\YourWindowsUser" -Password "yourpassword"
```

This installs an auto-start service called **NeewerBridge** that restarts itself
if it ever stops, and writes logs to the `logs\` folder.

Manage it with:

```powershell
nssm status NeewerBridge
nssm restart NeewerBridge
.\uninstall-service.ps1 -Nssm "C:\path\to\nssm.exe"
```

## HTTP API reference

All values are in the light's native units. Every endpoint returns the full
status JSON. Include `-H "X-Api-Key: <key>"` if you set an `api_key`.

| Method & path       | Body                                             | Effect |
| ------------------- | ------------------------------------------------ | ------ |
| `GET /api/status`   | –                                                | Current state |
| `POST /api/power`   | `{"on": true}` / `{"on": false}`                 | Power on/off |
| `POST /api/cct`     | `{"kelvin": 5600, "brightness": 100}`            | White, 2500–10000 K, brightness 0–100 |
| `POST /api/hsi`     | `{"hue": 240, "saturation": 100, "brightness": 100}` | Colour, hue 0–360, sat/brightness 0–100 |

## Troubleshooting

- **Service starts but commands fail / "Could not reach the light":** almost
  always the Bluetooth-under-service issue above — reinstall with `-User`.
- **`--scan` finds nothing:** pair or connect the light once via Windows
  Bluetooth settings, keep it on and close, then scan again.
- **Home Assistant can't connect:** confirm Windows Firewall allows inbound TCP
  on your chosen port (8787), and that `host = 0.0.0.0` in `config.ini`.
- **Logs:** see `logs\bridge.out.log` and `logs\bridge.err.log`. Set
  `level = DEBUG` in `config.ini` to log every Bluetooth command.
