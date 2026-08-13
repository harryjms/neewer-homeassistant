"""HTTP client for the Neewer Windows bridge."""

from __future__ import annotations

import asyncio
from typing import Any

import aiohttp

REQUEST_TIMEOUT = 10


class NeewerApiError(Exception):
    """Raised when the bridge cannot be reached or returns an error."""


class NeewerApiClient:
    """Talk to the Neewer BLE-to-HTTP bridge running on the Windows PC."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        host: str,
        port: int,
        api_key: str | None = None,
    ) -> None:
        """Initialise the client."""
        self._session = session
        self._base_url = f"http://{host}:{port}/api"
        self._headers = {"X-Api-Key": api_key} if api_key else {}

    async def _request(self, method: str, path: str, json: dict | None = None) -> dict[str, Any]:
        url = f"{self._base_url}{path}"
        try:
            async with asyncio.timeout(REQUEST_TIMEOUT):
                async with self._session.request(
                    method, url, json=json, headers=self._headers
                ) as resp:
                    if resp.status == 401:
                        raise NeewerApiError("Bridge rejected the API key (401)")
                    if resp.status >= 400:
                        text = await resp.text()
                        raise NeewerApiError(f"Bridge returned HTTP {resp.status}: {text}")
                    return await resp.json()
        except NeewerApiError:
            raise
        except (aiohttp.ClientError, TimeoutError) as err:
            raise NeewerApiError(f"Could not reach bridge at {url}: {err}") from err

    async def async_get_status(self) -> dict[str, Any]:
        """Return the current light state."""
        return await self._request("GET", "/status")

    async def async_set_power(self, on: bool) -> dict[str, Any]:
        """Turn the light on or off."""
        return await self._request("POST", "/power", {"on": on})

    async def async_set_cct(self, kelvin: int, brightness: int | None = None) -> dict[str, Any]:
        """Set colour-temperature mode (Kelvin, brightness 0-100)."""
        body: dict[str, Any] = {"kelvin": kelvin}
        if brightness is not None:
            body["brightness"] = brightness
        return await self._request("POST", "/cct", body)

    async def async_set_hsi(
        self, hue: int, saturation: int, brightness: int | None = None
    ) -> dict[str, Any]:
        """Set HSI mode (hue 0-360, saturation 0-100, brightness 0-100)."""
        body: dict[str, Any] = {"hue": hue, "saturation": saturation}
        if brightness is not None:
            body["brightness"] = brightness
        return await self._request("POST", "/hsi", body)
