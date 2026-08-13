"""Light platform for the Neewer Lights integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_COLOR_TEMP_KELVIN,
    ATTR_HS_COLOR,
    ColorMode,
    LightEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import NeewerConfigEntry
from .const import DOMAIN, MAX_KELVIN, MIN_KELVIN
from .neewer import MODE_HSI, NeewerInstance


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NeewerConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the Neewer light from a config entry."""
    async_add_entities([NeewerLight(entry.runtime_data, entry)])


class NeewerLight(LightEntity):
    """Representation of a Neewer RGB light (e.g. the TL60 RGB)."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_supported_color_modes = {ColorMode.COLOR_TEMP, ColorMode.HS}
    _attr_min_color_temp_kelvin = MIN_KELVIN
    _attr_max_color_temp_kelvin = MAX_KELVIN

    def __init__(self, instance: NeewerInstance, entry: NeewerConfigEntry) -> None:
        """Initialise the light entity."""
        self._instance = instance
        self._attr_unique_id = entry.unique_id or instance.address
        self._attr_device_info = DeviceInfo(
            connections={(CONNECTION_BLUETOOTH, instance.address)},
            identifiers={(DOMAIN, instance.address)},
            manufacturer="Neewer",
            name=entry.title,
        )

    @property
    def is_on(self) -> bool:
        """Return whether the light is on."""
        return self._instance.is_on

    @property
    def brightness(self) -> int:
        """Return the current brightness (0-255)."""
        return self._instance.brightness

    @property
    def color_mode(self) -> ColorMode:
        """Return the active colour mode."""
        if self._instance.color_mode == MODE_HSI:
            return ColorMode.HS
        return ColorMode.COLOR_TEMP

    @property
    def color_temp_kelvin(self) -> int:
        """Return the colour temperature in Kelvin."""
        return self._instance.color_temp_kelvin

    @property
    def hs_color(self) -> tuple[float, float]:
        """Return the hue and saturation."""
        return self._instance.hs_color

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the light on, optionally setting colour and brightness."""
        if ATTR_HS_COLOR in kwargs:
            brightness = kwargs.get(ATTR_BRIGHTNESS, self._instance.brightness)
            await self._instance.set_hsi(kwargs[ATTR_HS_COLOR], brightness)
        elif ATTR_COLOR_TEMP_KELVIN in kwargs:
            brightness = kwargs.get(ATTR_BRIGHTNESS, self._instance.brightness)
            await self._instance.set_cct(kwargs[ATTR_COLOR_TEMP_KELVIN], brightness)
        elif ATTR_BRIGHTNESS in kwargs:
            await self._instance.set_brightness(kwargs[ATTR_BRIGHTNESS])
        else:
            await self._instance.turn_on()
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the light off."""
        await self._instance.turn_off()
        self.async_write_ha_state()
