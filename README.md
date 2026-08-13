# Neewer Lights for Home Assistant

A custom [Home Assistant](https://www.home-assistant.io/) integration for
controlling **Neewer RGB lights** — such as the **Neewer TL60 RGB** — directly
over Home Assistant's built-in Bluetooth stack. No hub, no cloud, and no
`NeewerLite-Python` bridge required.

The Bluetooth command protocol is derived from the excellent
[NeewerLite-Python](https://github.com/taburineagle/NeewerLite-Python) project.

## Features

- **Local push over Bluetooth LE** — works with a local Bluetooth adapter or an
  [ESPHome Bluetooth proxy](https://esphome.io/components/bluetooth_proxy.html).
- **Automatic discovery** — Neewer lights are found and offered to you in the
  Home Assistant UI.
- **CCT mode** — colour temperature from **2500 K to 10000 K** with brightness.
- **HSI / RGB mode** — full hue and saturation control with brightness.
- Exposes a standard Home Assistant `light` entity, so it works with the UI,
  scenes, automations, voice assistants, etc.

## Supported hardware

Designed and tested against the **Neewer TL60 RGB**, which uses Neewer's newer
"Infinity" Bluetooth protocol. Other Infinity-protocol Neewer lights that
advertise a `NEEWER…`, `NW-…` or `NWR…` Bluetooth name are likely to work too,
but are currently untested.

> **Note:** the Infinity protocol embeds the light's own MAC address in every
> command, which the integration reads from the Bluetooth device address. This
> works on Home Assistant's Linux/BlueZ stack and via Bluetooth proxies, where
> the device address is the hardware MAC.

## Installation

### HACS (recommended)

1. In HACS, add this repository as a **custom repository** of type
   *Integration*.
2. Install **Neewer Lights**.
3. Restart Home Assistant.

### Manual

1. Copy the `custom_components/neewer` folder into your Home Assistant
   `config/custom_components/` directory.
2. Restart Home Assistant.

## Setup

1. Power on your Neewer light and make sure it is in range of a Bluetooth
   adapter or proxy.
2. Home Assistant should discover it automatically — look for a notification
   under **Settings → Devices & Services**, then click **Configure**.
3. If it is not auto-discovered, go to **Settings → Devices & Services →
   Add Integration**, search for **Neewer Lights**, and pick your light from
   the list.

## How it works

Neewer "Infinity" lights are controlled by writing to a GATT characteristic
(`69400002-…`). Each command is a small byte string terminated by a one-byte
checksum (`sum(bytes) & 0xFF`):

| Command | Bytes (before checksum) |
| ------- | ----------------------- |
| Power   | `78 8D 08 <6-byte MAC> 81 <01=on / 00=off>` |
| CCT     | `78 90 0B <6-byte MAC> 87 <brightness 0-100> <Kelvin/100> <GM> 04` |
| HSI     | `78 8F 0B <6-byte MAC> 86 <hue lo> <hue hi> <saturation 0-100> <brightness 0-100>` |

Home Assistant's 0-255 brightness is mapped to the light's 0-100 range, and
colour temperature is sent as Kelvin ÷ 100. State is tracked optimistically
because the lights do not reliably report their current settings.

## Credits

- Protocol reverse-engineering:
  [NeewerLite-Python](https://github.com/taburineagle/NeewerLite-Python) by
  Zach Glenwright, itself based on
  [NeewerLite](https://github.com/keefo/NeewerLite) by @keefo.

## Disclaimer

This is an unofficial integration and is not affiliated with or endorsed by
Neewer.
