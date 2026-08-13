"""The Neewer Lights integration (HTTP bridge client)."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import NeewerApiClient
from .const import CONF_API_KEY, CONF_HOST, CONF_PORT
from .coordinator import NeewerCoordinator

PLATFORMS: list[Platform] = [Platform.LIGHT]

type NeewerConfigEntry = ConfigEntry[NeewerCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: NeewerConfigEntry) -> bool:
    """Set up Neewer Lights from a config entry."""
    session = async_get_clientsession(hass)
    client = NeewerApiClient(
        session,
        entry.data[CONF_HOST],
        entry.data[CONF_PORT],
        entry.data.get(CONF_API_KEY) or None,
    )

    coordinator = NeewerCoordinator(hass, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: NeewerConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
