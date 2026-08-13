# Neewer BLE-to-HTTP Bridge (Windows)

A small background app that runs on a Windows PC near your Neewer light, keeps a
Bluetooth connection to it, and exposes an HTTP API so Home Assistant (which may
be too far from the light) can control it over the network.

```
Home Assistant  ──HTTP──▶  Windows PC (this bridge)  ──Bluetooth LE──▶  Neewer TL60
```

## Requirements

- Windows 10/11 with a working Bluetooth adapter that can already see the light.
- [NSSM](https://nssm.cc/download) (to run it as a service) — unzip and note the path to `nssm.exe`.
- [Python 3.10+](https://www.python.org/downloads/) — needed to run the script,
  or to *build* the standalone `.exe`. If you use a prebuilt `.exe`, the PC that
  runs the light does **not** need Python.

You can run the bridge two ways. Pick one:

- **A — Standalone `.exe`** (no Python on the target PC). See step 1A.
- **B — Python script** (simplest if Python is already installed). See step 1B.

## 1A. Get a standalone exe

You have two ways to obtain `neewer-bridge.exe`:

**Download a prebuilt exe (easiest).** Every push to `main` builds the exe on a
Windows runner via GitHub Actions:

- For a tagged release (`v*`), download `neewer-bridge.exe` from the
  [Releases](https://github.com/harryjms/neewer-homeassistant/releases) page.
- Otherwise, open the latest **Build Windows bridge exe** run under the repo's
  **Actions** tab and download the `neewer-bridge-exe` artifact.

**Or build it yourself.** On any machine with Python, from this `windows-bridge`
folder:

```powershell
.\build-exe.ps1
```

Either way you end up with a single self-contained file that bundles Python,
`bleak` and `aiohttp` (`dist\neewer-bridge.exe` when built locally). Copy that
`.exe` to a permanent folder on the PC near the light (e.g. `C:\NeewerBridge\`),
and put a `config.ini` next to it (see step 2). `config.ini` and the `logs\`
folder are always read from the same folder as the `.exe`.

Wherever the commands below say `python neewer_bridge.py`, use
`.\neewer-bridge.exe` instead.

## 1B. Install from the Python script

Open **PowerShell** in this `windows-bridge` folder and install the dependencies:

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

Press `Ctrl+C` to stop, then set it up to run in the background. Pick **one** of
the two options below — **4A (Task Scheduler, no extra tools)** or **4B (NSSM
service)**.

## 4A. Run in the background with Task Scheduler (no NSSM)

The simplest option — uses only built-in Windows tools. It registers a task that
starts the bridge hidden at logon and restarts it if it stops. Because it runs
inside your user session, Bluetooth works reliably.

> **Set a log file first.** Task Scheduler does not capture console output, so in
> `config.ini` set `[logging] file = logs\bridge.log` to be able to see what the
> bridge is doing.

> **Runs at logon**, so the PC must log in automatically (or have someone logged
> in) for the light to be controllable.

```powershell
# In this folder:

# From the standalone exe:
.\install-task.ps1 -Exe "C:\NeewerBridge\neewer-bridge.exe"

# ...or from the Python script:
.\install-task.ps1
```

Manage it with:

```powershell
Get-ScheduledTask -TaskName NeewerBridge
Stop-ScheduledTask -TaskName NeewerBridge
Start-ScheduledTask -TaskName NeewerBridge
.\uninstall-task.ps1
```

## 4B. Run as a Windows service (NSSM)

> **Bluetooth + services caveat:** Windows Bluetooth LE usually does **not**
> work under the default *Local System* service account. Run the service as a
> normal Windows user account (one that has already used the light) by passing
> `-User` / `-Password`.

```powershell
# Run PowerShell as Administrator, in this folder.

# From the standalone exe:
.\install-service.ps1 -Nssm "C:\path\to\nssm.exe" -Exe "C:\NeewerBridge\neewer-bridge.exe" -User ".\YourWindowsUser" -Password "yourpassword"

# ...or from the Python script:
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
