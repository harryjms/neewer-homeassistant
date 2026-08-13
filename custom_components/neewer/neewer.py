"""Bluetooth LE client and protocol for Neewer "Infinity" lights (e.g. TL60 RGB).

The command structure is derived from the NeewerLite-Python project
(https://github.com/taburineagle/NeewerLite-Python). Newer Neewer lights use
the so-called "Infinity" protocol, where every command embeds the light's own
6-byte MAC address and is terminated with a single-byte checksum.

Packet layout (before the trailing checksum byte)::

    Power:  78 8D 08 <6 mac bytes> 81 <01 on | 00 off>
    CCT:    78 90 0B <6 mac bytes> 87 <bri> <temp> <gm> 04
    HSI:    78 8F 0B <6 mac bytes> 86 <hue_lo> <hue_hi> <sat> <bri>

All values 78/8D/... are the decimal 120/141/... tags from the reference
project written in hex. The checksum is ``sum(payload) & 0xFF`` appended to the
end.
"""

from __future__ import annotations

import asyncio
import logging

from bleak.backends.device import BLEDevice
from bleak_retry_connector import (
    BleakClientWithServiceCache,
    establish_connection,
)

from .const import CONTROL_CHARACTERISTIC, GM_NEUTRAL, MAX_KELVIN, MIN_KELVIN

_LOGGER = logging.getLogger(__name__)

# Colour modes tracked internally.
MODE_CCT = "cct"
MODE_HSI = "hsi"


def _clamp(value: int, low: int, high: int) -> int:
    """Constrain ``value`` to the inclusive range [low, high]."""
    return max(low, min(high, value))


def _brightness_to_pct(brightness: int) -> int:
    """Convert a Home Assistant 0-255 brightness to a Neewer 0-100 value."""
    return _clamp(round(brightness / 255 * 100), 0, 100)


def _pct_to_brightness(pct: int) -> int:
    """Convert a Neewer 0-100 value back to a Home Assistant 0-255 brightness."""
    return _clamp(round(pct / 100 * 255), 0, 255)


class NeewerInstance:
    """Manage the connection to, and command building for, a single light."""

    def __init__(self, ble_device: BLEDevice) -> None:
        """Initialise the instance for the given discovered BLE device."""
        self._ble_device = ble_device
        self._client: BleakClientWithServiceCache | None = None
        self._connect_lock = asyncio.Lock()
        self._write_lock = asyncio.Lock()

        # Optimistic state — Neewer lights do not reliably report their state,
        # so we remember what we last asked them to do.
        self._is_on = False
        self._brightness = 255
        self._color_mode = MODE_CCT
        self._color_temp_kelvin = 5600
        self._hs_color: tuple[float, float] = (0.0, 0.0)

    # ------------------------------------------------------------------
    # Device / connection helpers
    # ------------------------------------------------------------------
    @property
    def address(self) -> str:
        """Return the Bluetooth address of the light."""
        return self._ble_device.address

    @property
    def name(self) -> str:
        """Return the advertised name (falls back to the address)."""
        return self._ble_device.name or self._ble_device.address

    def set_ble_device(self, ble_device: BLEDevice) -> None:
        """Update the cached BLE device (e.g. after a fresh advertisement)."""
        self._ble_device = ble_device

    @property
    def _mac_bytes(self) -> bytes:
        """Return the 6 MAC-address bytes embedded in every Infinity command.

        On the Linux BlueZ stack that Home Assistant uses, the Bluetooth
        address *is* the hardware MAC address, so we can derive it directly.
        """
        parts = self._ble_device.address.split(":")
        if len(parts) != 6:
            raise ValueError(
                f"Cannot derive MAC bytes from address {self._ble_device.address!r}; "
                "the Neewer Infinity protocol requires a colon-separated MAC address."
            )
        return bytes(int(part, 16) for part in parts)

    # ------------------------------------------------------------------
    # State (read by the light entity)
    # ------------------------------------------------------------------
    @property
    def is_on(self) -> bool:
        return self._is_on

    @property
    def brightness(self) -> int:
        return self._brightness

    @property
    def color_mode(self) -> str:
        return self._color_mode

    @property
    def color_temp_kelvin(self) -> int:
        return self._color_temp_kelvin

    @property
    def hs_color(self) -> tuple[float, float]:
        return self._hs_color

    # ------------------------------------------------------------------
    # Command builders
    # ------------------------------------------------------------------
    @staticmethod
    def _with_checksum(payload: bytes) -> bytes:
        """Append the single-byte checksum (sum of bytes, low 8 bits)."""
        return payload + bytes([sum(payload) & 0xFF])

    def _power_command(self, turn_on: bool) -> bytes:
        # The primary on/off path in NeewerLite-Python sends 0x01 for on and
        # 0x02 for off (0x00 is used by a secondary helper but does not reliably
        # turn Infinity lights off).
        return self._with_checksum(
            bytes([0x78, 0x8D, 0x08]) + self._mac_bytes + bytes([0x81, 0x01 if turn_on else 0x02])
        )

    def _cct_command(self, brightness_pct: int, temp_byte: int, gm: int = GM_NEUTRAL) -> bytes:
        return self._with_checksum(
            bytes([0x78, 0x90, 0x0B])
            + self._mac_bytes
            + bytes([0x87, brightness_pct, temp_byte, gm, 0x04])
        )

    def _hsi_command(self, hue: int, saturation_pct: int, brightness_pct: int) -> bytes:
        return self._with_checksum(
            bytes([0x78, 0x8F, 0x0B])
            + self._mac_bytes
            + bytes([0x86, hue & 0xFF, (hue >> 8) & 0xFF, saturation_pct, brightness_pct])
        )

    # ------------------------------------------------------------------
    # High-level actions (called by the light entity)
    # ------------------------------------------------------------------
    async def turn_on(self) -> None:
        """Power the light on and re-apply the last known colour settings."""
        await self._send(self._power_command(True))
        self._is_on = True
        # Re-apply the last colour/brightness so the light matches HA's state.
        if self._color_mode == MODE_HSI:
            await self.set_hsi(self._hs_color, self._brightness)
        else:
            await self.set_cct(self._color_temp_kelvin, self._brightness)

    async def turn_off(self) -> None:
        """Power the light off."""
        await self._send(self._power_command(False))
        self._is_on = False

    async def set_cct(self, kelvin: int, brightness: int) -> None:
        """Set colour-temperature mode with the given Kelvin and 0-255 brightness."""
        kelvin = _clamp(kelvin, MIN_KELVIN, MAX_KELVIN)
        temp_byte = _clamp(round(kelvin / 100), MIN_KELVIN // 100, MAX_KELVIN // 100)
        brightness_pct = _brightness_to_pct(brightness)

        await self._send(self._cct_command(brightness_pct, temp_byte))

        self._color_mode = MODE_CCT
        self._color_temp_kelvin = kelvin
        self._brightness = _pct_to_brightness(brightness_pct)
        self._is_on = True

    async def set_hsi(self, hs_color: tuple[float, float], brightness: int) -> None:
        """Set HSI mode from a Home Assistant (hue 0-360, saturation 0-100) tuple."""
        hue = _clamp(round(hs_color[0]), 0, 360)
        saturation_pct = _clamp(round(hs_color[1]), 0, 100)
        brightness_pct = _brightness_to_pct(brightness)

        await self._send(self._hsi_command(hue, saturation_pct, brightness_pct))

        self._color_mode = MODE_HSI
        self._hs_color = (float(hue), float(saturation_pct))
        self._brightness = _pct_to_brightness(brightness_pct)
        self._is_on = True

    async def set_brightness(self, brightness: int) -> None:
        """Change only the brightness, keeping the current colour mode."""
        if self._color_mode == MODE_HSI:
            await self.set_hsi(self._hs_color, brightness)
        else:
            await self.set_cct(self._color_temp_kelvin, brightness)

    # ------------------------------------------------------------------
    # Low-level Bluetooth I/O
    # ------------------------------------------------------------------
    async def _ensure_connected(self) -> BleakClientWithServiceCache:
        """Connect to the light if not already connected, and return the client."""
        if self._client is not None and self._client.is_connected:
            return self._client

        async with self._connect_lock:
            if self._client is not None and self._client.is_connected:
                return self._client

            _LOGGER.debug("Connecting to Neewer light %s", self.name)
            self._client = await establish_connection(
                BleakClientWithServiceCache,
                self._ble_device,
                self.name,
                self._on_disconnect,
            )
            _LOGGER.debug("Connected to Neewer light %s", self.name)
            return self._client

    def _on_disconnect(self, _client: BleakClientWithServiceCache) -> None:
        """Handle an unexpected disconnect from the light."""
        _LOGGER.debug("Disconnected from Neewer light %s", self.name)

    async def _send(self, data: bytes) -> None:
        """Write a command to the control characteristic (no response)."""
        async with self._write_lock:
            client = await self._ensure_connected()
            _LOGGER.debug("Sending to %s: %s", self.name, data.hex(" "))
            await client.write_gatt_char(CONTROL_CHARACTERISTIC, data, response=False)

    async def disconnect(self) -> None:
        """Disconnect from the light (called when the entry is unloaded)."""
        async with self._connect_lock:
            if self._client is not None and self._client.is_connected:
                await self._client.disconnect()
            self._client = None
