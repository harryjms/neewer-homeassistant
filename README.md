# Neewer Lights for Home Assistant

Control **Neewer RGB lights** — such as the **Neewer TL60 RGB** — from
[Home Assistant](https://www.home-assistant.io/), even when the light is out of
Bluetooth range of your Home Assistant server.

A small **bridge app runs on a Windows PC near the light**, keeps the Bluetooth
connection, and exposes an HTTP API. The Home Assistant integration then talks
to that bridge over your network:

```
Home Assistant  ──HTTP (LAN)──▶  Windows PC (bridge app)  ──Bluetooth LE──▶  Neewer TL60
```

The Bluetooth command protocol is derived from the excellent
[NeewerLite-Python](https://github.com/taburineagle/NeewerLite-Python) project.

## Why a bridge?

Home Assistant can control Bluetooth lights directly, but only if a Bluetooth
adapter (or an ESPHome proxy) is within range. If your HA server is too far from
the light and keeps dropping the connection, running the radio on a nearby
Windows machine and reaching it over the LAN is far more reliable.

## Repository layout

| Folder | What it is |
| ------ | ---------- |
| [`windows-bridge/`](windows-bridge/) | The Windows app: BLE ↔ HTTP bridge, run as a background service. |
| [`custom_components/neewer/`](custom_components/neewer/) | The Home Assistant integration (HTTP client of the bridge). |

## Features

- **CCT mode** — colour temperature from **2500 K to 10000 K** with brightness.
- **HSI / RGB mode** — full hue and saturation control with brightness.
- A standard Home Assistant `light` entity (UI, scenes, automations, voice).
- State is polled back from the bridge, so HA stays in sync.

## Supported hardware

Designed against the **Neewer TL60 RGB**, which uses Neewer's newer "Infinity"
Bluetooth protocol. Other Infinity-protocol Neewer lights (advertising a
`NEEWER…`, `NW-…` or `NWR…` Bluetooth name) are likely to work too, but are
currently untested.

## Setup

### 1. Install and run the Windows bridge

Follow [`windows-bridge/README.md`](windows-bridge/README.md). In short: install
Python + the dependencies, run `python neewer_bridge.py --scan` to find your
light's address, put it in `config.ini`, then install it as a background service
with `install-service.ps1` (NSSM). Note the PC's IP address and the port (8787).

### 2. Install the Home Assistant integration

**HACS (recommended):** add this repository as a custom repository of type
*Integration*, install **Neewer Lights**, and restart Home Assistant.

**Manual:** copy `custom_components/neewer` into your HA
`config/custom_components/` directory and restart.

### 3. Add the light in Home Assistant

Go to **Settings → Devices & Services → Add Integration**, search for **Neewer
Lights**, and enter the Windows PC's **host/IP**, **port** (default `8787`), and
the **API key** if you set one in the bridge config.

## How it works

The bridge translates simple HTTP requests into the Neewer "Infinity" Bluetooth
protocol. Each command is a byte string terminated by a one-byte checksum
(`sum(bytes) & 0xFF`) and embeds the light's own MAC address:

| Command | Bytes (before checksum) |
| ------- | ----------------------- |
| Power   | `78 8D 08 <6-byte MAC> 81 <01=on / 02=off>` |
| CCT     | `78 90 0B <6-byte MAC> 87 <brightness 0-100> <Kelvin/100> <GM> 04` |
| HSI     | `78 8F 0B <6-byte MAC> 86 <hue lo> <hue hi> <saturation 0-100> <brightness 0-100>` |

Home Assistant's 0–255 brightness is mapped to the light's 0–100 range, and
colour temperature is sent as Kelvin. See the
[bridge README](windows-bridge/README.md) for the full HTTP API.

## Credits

- Protocol reverse-engineering:
  [NeewerLite-Python](https://github.com/taburineagle/NeewerLite-Python) by
  Zach Glenwright, itself based on
  [NeewerLite](https://github.com/keefo/NeewerLite) by @keefo.

## Disclaimer

This is an unofficial integration and is not affiliated with or endorsed by
Neewer.
