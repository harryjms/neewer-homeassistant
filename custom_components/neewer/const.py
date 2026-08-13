"""Constants for the Neewer light integration (HTTP bridge client)."""

from __future__ import annotations

DOMAIN = "neewer"

# Config entry keys.
CONF_HOST = "host"
CONF_PORT = "port"
CONF_API_KEY = "api_key"

DEFAULT_PORT = 8787

# How often to poll the bridge for the light's state, in seconds.
UPDATE_INTERVAL = 30

# CCT (colour temperature) limits for the TL60 RGB, in Kelvin.
MIN_KELVIN = 2500
MAX_KELVIN = 10000

# The bridge reports/accepts brightness as a 0-100 percentage.
MAX_BRIGHTNESS_PCT = 100

# Colour mode strings used by the bridge's HTTP API.
MODE_CCT = "cct"
MODE_HSI = "hsi"
