"""Data update coordinator for the Neewer bridge integration."""

from __future__ import annotations

from datetime import timedelta
import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import NeewerApiClient, NeewerApiError
from .const import DOMAIN, UPDATE_INTERVAL

_LOGGER = logging.getLogger(__name__)


class NeewerCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Poll the Windows bridge for the current light state."""

    def __init__(self, hass: HomeAssistant, client: NeewerApiClient) -> None:
        """Initialise the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=UPDATE_INTERVAL),
        )
        self.client = client

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            return await self.client.async_get_status()
        except NeewerApiError as err:
            raise UpdateFailed(str(err)) from err
