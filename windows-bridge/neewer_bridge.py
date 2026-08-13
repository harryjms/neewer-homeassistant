"""Neewer BLE-to-HTTP bridge.

Runs on a Windows machine that is physically close to a Neewer "Infinity"
light (e.g. the TL60 RGB), keeps a Bluetooth LE connection to it, and exposes a
small HTTP API so that Home Assistant (or anything else on the LAN) can control
the light over the network.

The Bluetooth command protocol is derived from the NeewerLite-Python project
(https://github.com/taburineagle/NeewerLite-Python).

Usage
-----
Scan for nearby Neewer lights to find the MAC address to configure::

    python neewer_bridge.py --scan

Run the bridge (reads config.ini next to this file unless --config is given)::

    python neewer_bridge.py

HTTP API
--------
    GET  /api/status                      -> current state as JSON
    POST /api/power  {"on": true|false}   -> turn on/off
    POST /api/cct    {"kelvin": 5600, "brightness": 100}
    POST /api/hsi    {"hue": 240, "saturation": 100, "brightness": 100}

``brightness`` (0-100), ``saturation`` (0-100), ``hue`` (0-360) and ``kelvin``
are all in the light's native units. Every endpoint returns the full status
JSON. If an ``api_key`` is configured, requests must send it in the
``X-Api-Key`` header.
"""

from __future__ import annotations

import argparse
import asyncio
import configparser
import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from aiohttp import web
from bleak import BleakClient, BleakScanner
from bleak.backends.device import BLEDevice

_LOGGER = logging.getLogger("neewer_bridge")

# GATT characteristic used to send control commands to the light.
CONTROL_CHARACTERISTIC = "69400002-b5a3-f393-e0a9-e50e24dcca99"

# Advertised Bluetooth name prefixes used by Neewer lights.
NEEWER_NAME_PREFIXES = ("NEEWER", "NW-", "NWR")

MIN_KELVIN = 2500
MAX_KELVIN = 10000
GM_NEUTRAL = 50

MODE_CCT = "cct"
MODE_HSI = "hsi"


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))


# ---------------------------------------------------------------------------
# Protocol (pure command building)
# ---------------------------------------------------------------------------
def _mac_bytes(address: str) -> bytes:
    """Return the 6 MAC-address bytes embedded in every Infinity command."""
    parts = address.split(":")
    if len(parts) != 6:
        raise ValueError(
            f"Address {address!r} is not a colon-separated MAC address; "
            "the Neewer Infinity protocol requires the hardware MAC."
        )
    return bytes(int(part, 16) for part in parts)


def _with_checksum(payload: bytes) -> bytes:
    """Append the single-byte checksum (sum of bytes, low 8 bits)."""
    return payload + bytes([sum(payload) & 0xFF])


def power_command(address: str, turn_on: bool) -> bytes:
    # 0x01 = on, 0x02 = off (0x00 does not reliably turn Infinity lights off).
    return _with_checksum(
        bytes([0x78, 0x8D, 0x08]) + _mac_bytes(address) + bytes([0x81, 0x01 if turn_on else 0x02])
    )


def cct_command(address: str, brightness_pct: int, kelvin: int, gm: int = GM_NEUTRAL) -> bytes:
    kelvin = _clamp(kelvin, MIN_KELVIN, MAX_KELVIN)
    temp_byte = _clamp(round(kelvin / 100), MIN_KELVIN // 100, MAX_KELVIN // 100)
    brightness_pct = _clamp(brightness_pct, 0, 100)
    return _with_checksum(
        bytes([0x78, 0x90, 0x0B])
        + _mac_bytes(address)
        + bytes([0x87, brightness_pct, temp_byte, gm, 0x04])
    )


def hsi_command(address: str, hue: int, saturation_pct: int, brightness_pct: int) -> bytes:
    hue = _clamp(hue, 0, 360)
    saturation_pct = _clamp(saturation_pct, 0, 100)
    brightness_pct = _clamp(brightness_pct, 0, 100)
    return _with_checksum(
        bytes([0x78, 0x8F, 0x0B])
        + _mac_bytes(address)
        + bytes([0x86, hue & 0xFF, (hue >> 8) & 0xFF, saturation_pct, brightness_pct])
    )


# ---------------------------------------------------------------------------
# Light connection + state
# ---------------------------------------------------------------------------
class NeewerLight:
    """Maintain a BLE connection to a single Neewer light and send commands."""

    def __init__(self, address: str) -> None:
        self._address = address.upper()
        self._client: BleakClient | None = None
        self._connect_lock = asyncio.Lock()
        self._write_lock = asyncio.Lock()

        # Optimistic state (the lights do not reliably report their own state).
        self.is_on = False
        self.brightness = 100  # percent
        self.mode = MODE_CCT
        self.kelvin = 5600
        self.hue = 0
        self.saturation = 0

    @property
    def address(self) -> str:
        return self._address

    @property
    def connected(self) -> bool:
        return self._client is not None and self._client.is_connected

    def status(self) -> dict:
        return {
            "address": self._address,
            "connected": self.connected,
            "on": self.is_on,
            "mode": self.mode,
            "brightness": self.brightness,
            "kelvin": self.kelvin,
            "hue": self.hue,
            "saturation": self.saturation,
        }

    # -- connection -----------------------------------------------------
    def _on_disconnect(self, _client: BleakClient) -> None:
        _LOGGER.warning("Disconnected from light %s", self._address)

    async def ensure_connected(self) -> None:
        if self.connected:
            return
        async with self._connect_lock:
            if self.connected:
                return
            _LOGGER.info("Connecting to light %s ...", self._address)
            # Prefer resolving the device via a scan; connecting by bare address
            # is unreliable on the Windows Bluetooth stack.
            device: BLEDevice | str = (
                await BleakScanner.find_device_by_address(self._address, timeout=15.0)
                or self._address
            )
            client = BleakClient(device, disconnected_callback=self._on_disconnect)
            await client.connect()
            self._client = client
            _LOGGER.info("Connected to light %s", self._address)

    async def _send(self, data: bytes) -> None:
        async with self._write_lock:
            await self.ensure_connected()
            assert self._client is not None
            _LOGGER.debug("-> %s", data.hex(" "))
            try:
                await self._client.write_gatt_char(CONTROL_CHARACTERISTIC, data, response=False)
            except Exception:
                # Drop the client so the next attempt reconnects from scratch.
                self._client = None
                raise

    async def disconnect(self) -> None:
        async with self._connect_lock:
            if self._client is not None and self._client.is_connected:
                await self._client.disconnect()
            self._client = None

    # -- high level operations -----------------------------------------
    async def set_power(self, turn_on: bool) -> None:
        await self._send(power_command(self._address, turn_on))
        self.is_on = turn_on
        # Re-apply the last colour when turning on so the light matches state.
        if turn_on:
            if self.mode == MODE_HSI:
                await self.set_hsi(self.hue, self.saturation, self.brightness)
            else:
                await self.set_cct(self.kelvin, self.brightness)

    async def _wake_if_off(self) -> None:
        """Power the light on if it is in standby.

        The light ignores colour/brightness commands while it is off, so a
        colour or brightness change made while off must be preceded by a
        power-on command (otherwise nothing happens).
        """
        if not self.is_on:
            await self._send(power_command(self._address, True))
            await asyncio.sleep(0.05)
            self.is_on = True

    async def set_cct(self, kelvin: int, brightness: int | None = None) -> None:
        if brightness is None:
            brightness = self.brightness
        brightness = _clamp(int(brightness), 0, 100)
        kelvin = _clamp(int(kelvin), MIN_KELVIN, MAX_KELVIN)
        await self._wake_if_off()
        await self._send(cct_command(self._address, brightness, kelvin))
        self.mode = MODE_CCT
        self.kelvin = kelvin
        self.brightness = brightness
        self.is_on = True

    async def set_hsi(self, hue: int, saturation: int, brightness: int | None = None) -> None:
        if brightness is None:
            brightness = self.brightness
        hue = _clamp(int(hue), 0, 360)
        saturation = _clamp(int(saturation), 0, 100)
        brightness = _clamp(int(brightness), 0, 100)
        await self._wake_if_off()
        await self._send(hsi_command(self._address, hue, saturation, brightness))
        self.mode = MODE_HSI
        self.hue = hue
        self.saturation = saturation
        self.brightness = brightness
        self.is_on = True

    async def keepalive_loop(self) -> None:
        """Background task: keep the BLE connection established."""
        while True:
            try:
                if not self.connected:
                    await self.ensure_connected()
            except Exception as err:  # noqa: BLE001 - log and retry forever
                _LOGGER.debug("Keepalive connect failed: %s", err)
            await asyncio.sleep(10)


# ---------------------------------------------------------------------------
# HTTP server
# ---------------------------------------------------------------------------
def build_app(light: NeewerLight, api_key: str | None) -> web.Application:
    routes = web.RouteTableDef()

    def _check_auth(request: web.Request) -> None:
        if api_key and request.headers.get("X-Api-Key") != api_key:
            raise web.HTTPUnauthorized(text="Invalid or missing X-Api-Key")

    async def _json_body(request: web.Request) -> dict:
        if not request.can_read_body:
            return {}
        try:
            return await request.json()
        except Exception as err:  # noqa: BLE001
            raise web.HTTPBadRequest(text=f"Invalid JSON body: {err}") from err

    async def _run(coro) -> web.Response:
        try:
            await coro
        except web.HTTPException:
            raise
        except Exception as err:  # noqa: BLE001
            _LOGGER.exception("Command failed")
            raise web.HTTPBadGateway(text=f"Could not reach the light: {err}") from err
        return web.json_response(light.status())

    @routes.get("/api/status")
    async def status(request: web.Request) -> web.Response:
        _check_auth(request)
        return web.json_response(light.status())

    @routes.post("/api/power")
    async def power(request: web.Request) -> web.Response:
        _check_auth(request)
        body = await _json_body(request)
        if "on" not in body:
            raise web.HTTPBadRequest(text='Body must include "on": true|false')
        return await _run(light.set_power(bool(body["on"])))

    @routes.post("/api/cct")
    async def cct(request: web.Request) -> web.Response:
        _check_auth(request)
        body = await _json_body(request)
        if "kelvin" not in body:
            raise web.HTTPBadRequest(text='Body must include "kelvin"')
        return await _run(light.set_cct(int(body["kelvin"]), body.get("brightness")))

    @routes.post("/api/hsi")
    async def hsi(request: web.Request) -> web.Response:
        _check_auth(request)
        body = await _json_body(request)
        if "hue" not in body or "saturation" not in body:
            raise web.HTTPBadRequest(text='Body must include "hue" and "saturation"')
        return await _run(
            light.set_hsi(int(body["hue"]), int(body["saturation"]), body.get("brightness"))
        )

    app = web.Application()
    app.add_routes(routes)

    async def _on_startup(_app: web.Application) -> None:
        _app["keepalive"] = asyncio.create_task(light.keepalive_loop())

    async def _on_cleanup(_app: web.Application) -> None:
        _app["keepalive"].cancel()
        await light.disconnect()

    app.on_startup.append(_on_startup)
    app.on_cleanup.append(_on_cleanup)
    return app


# ---------------------------------------------------------------------------
# Scan helper
# ---------------------------------------------------------------------------
async def scan() -> None:
    print("Scanning for Neewer lights (10s)...\n")
    devices = await BleakScanner.discover(timeout=10.0, return_adv=True)
    found = False
    for device, adv in devices.values():
        name = device.name or adv.local_name or ""
        if name and name.upper().startswith(NEEWER_NAME_PREFIXES):
            found = True
            print(f"  {device.address}   {name}   (rssi {adv.rssi} dBm)")
    if not found:
        print("  No Neewer lights found. Make sure the light is on and in range.")
    else:
        print("\nCopy the address into config.ini under [light] address = ...")


# ---------------------------------------------------------------------------
# Config + entry point
# ---------------------------------------------------------------------------
def load_config(path: Path) -> configparser.ConfigParser:
    config = configparser.ConfigParser()
    config["light"] = {"address": ""}
    config["server"] = {"host": "0.0.0.0", "port": "8787", "api_key": ""}
    config["logging"] = {"level": "INFO", "file": ""}
    if path.exists():
        config.read(path)
    return config


def setup_logging(level_name: str, log_file: str, app_dir: Path) -> None:
    """Configure logging to the console and, optionally, a rotating file.

    Task Scheduler (unlike NSSM) does not capture the app's console output, so a
    log file is the only way to see what the bridge is doing when it runs
    hidden in the background. Set ``[logging] file`` in config.ini to enable it.
    """
    level = getattr(logging, level_name.upper(), logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")

    root = logging.getLogger()
    root.setLevel(level)

    console = logging.StreamHandler()
    console.setFormatter(fmt)
    root.addHandler(console)

    if log_file.strip():
        path = Path(log_file)
        if not path.is_absolute():
            path = app_dir / path
        path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            path, maxBytes=1_048_576, backupCount=3, encoding="utf-8"
        )
        file_handler.setFormatter(fmt)
        root.addHandler(file_handler)


def _app_dir() -> Path:
    """Return the folder the app lives in.

    When frozen by PyInstaller, ``__file__`` points inside a temporary extract
    directory, so use the directory of the .exe instead so that config.ini and
    logs sit next to the executable.
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).parent


def main() -> None:
    parser = argparse.ArgumentParser(description="Neewer BLE-to-HTTP bridge")
    parser.add_argument("--scan", action="store_true", help="scan for Neewer lights and exit")
    parser.add_argument(
        "--config",
        type=Path,
        default=_app_dir() / "config.ini",
        help="path to config.ini (default: next to the app)",
    )
    parser.add_argument("--address", help="override the light MAC address")
    args = parser.parse_args()

    if args.scan:
        logging.basicConfig(level=logging.WARNING)
        asyncio.run(scan())
        return

    config = load_config(args.config)
    setup_logging(
        config["logging"]["level"],
        config["logging"].get("file", ""),
        args.config.parent,
    )

    address = args.address or config["light"]["address"].strip()
    if not address:
        _LOGGER.error(
            "No light address configured. Run 'python neewer_bridge.py --scan' to find it, "
            "then set it in %s under [light] address = ...",
            args.config,
        )
        sys.exit(1)

    api_key = config["server"]["api_key"].strip() or None
    host = config["server"]["host"].strip()
    port = int(config["server"]["port"])

    light = NeewerLight(address)
    app = build_app(light, api_key)

    _LOGGER.info("Starting Neewer bridge for %s on http://%s:%s", address, host, port)
    web.run_app(app, host=host, port=port, print=None)


if __name__ == "__main__":
    main()
