"""Light platform for the Neewer Lights integration (HTTP bridge)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_COLOR_TEMP_KELVIN,
    ATTR_HS_COLOR,
    ColorMode,
    LightEntity,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import NeewerConfigEntry
from .const import DOMAIN, MAX_KELVIN, MIN_KELVIN, MODE_HSI
from .coordinator import NeewerCoordinator


def _pct_to_brightness(pct: int) -> int:
    """Convert a bridge 0-100 percentage to a Home Assistant 0-255 brightness."""
    return max(0, min(255, round(pct / 100 * 255)))


def _brightness_to_pct(brightness: int) -> int:
    """Convert a Home Assistant 0-255 brightness to a bridge 0-100 percentage."""
    return max(0, min(100, round(brightness / 255 * 100)))


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NeewerConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the Neewer light from a config entry."""
    async_add_entities([NeewerLight(entry.runtime_data, entry)])


class NeewerLight(CoordinatorEntity[NeewerCoordinator], LightEntity):
    """Representation of a Neewer RGB light behind the Windows bridge."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_supported_color_modes = {ColorMode.COLOR_TEMP, ColorMode.HS}
    _attr_min_color_temp_kelvin = MIN_KELVIN
    _attr_max_color_temp_kelvin = MAX_KELVIN

    def __init__(self, coordinator: NeewerCoordinator, entry: NeewerConfigEntry) -> None:
        """Initialise the light entity."""
        super().__init__(coordinator)
        unique_id = entry.unique_id or entry.entry_id
        self._attr_unique_id = unique_id
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, unique_id)},
            manufacturer="Neewer",
            name=entry.title,
        )

    @property
    def _data(self) -> dict[str, Any]:
        return self.coordinator.data or {}

    @property
    def is_on(self) -> bool:
        """Return whether the light is on."""
        return bool(self._data.get("on"))

    @property
    def brightness(self) -> int:
        """Return the current brightness (0-255)."""
        return _pct_to_brightness(int(self._data.get("brightness", 0)))

    @property
    def color_mode(self) -> ColorMode:
        """Return the active colour mode."""
        if self._data.get("mode") == MODE_HSI:
            return ColorMode.HS
        return ColorMode.COLOR_TEMP

    @property
    def color_temp_kelvin(self) -> int:
        """Return the colour temperature in Kelvin."""
        return int(self._data.get("kelvin", MIN_KELVIN))

    @property
    def hs_color(self) -> tuple[float, float]:
        """Return the hue and saturation."""
        return (float(self._data.get("hue", 0)), float(self._data.get("saturation", 0)))

    @callback
    def _update_from_status(self, status: dict[str, Any]) -> None:
        """Push a fresh status returned by a command into the coordinator."""
        self.coordinator.async_set_updated_data(status)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the light on, optionally setting colour and brightness."""
        client = self.coordinator.client

        if ATTR_HS_COLOR in kwargs:
            hue, saturation = kwargs[ATTR_HS_COLOR]
            brightness = kwargs.get(ATTR_BRIGHTNESS)
            status = await client.async_set_hsi(
                round(hue),
                round(saturation),
                _brightness_to_pct(brightness) if brightness is not None else None,
            )
        elif ATTR_COLOR_TEMP_KELVIN in kwargs:
            brightness = kwargs.get(ATTR_BRIGHTNESS)
            status = await client.async_set_cct(
                kwargs[ATTR_COLOR_TEMP_KELVIN],
                _brightness_to_pct(brightness) if brightness is not None else None,
            )
        elif ATTR_BRIGHTNESS in kwargs:
            # Brightness only: re-apply the current mode at the new level.
            brightness_pct = _brightness_to_pct(kwargs[ATTR_BRIGHTNESS])
            if self._data.get("mode") == MODE_HSI:
                status = await client.async_set_hsi(
                    int(self._data.get("hue", 0)),
                    int(self._data.get("saturation", 0)),
                    brightness_pct,
                )
            else:
                status = await client.async_set_cct(
                    int(self._data.get("kelvin", MIN_KELVIN)), brightness_pct
                )
        else:
            status = await client.async_set_power(True)

        self._update_from_status(status)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the light off."""
        status = await self.coordinator.client.async_set_power(False)
        self._update_from_status(status)
