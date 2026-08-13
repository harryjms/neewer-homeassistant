"""Constants for the Neewer light integration."""

from __future__ import annotations

DOMAIN = "neewer"

# GATT characteristic used to send control commands to the light.
CONTROL_CHARACTERISTIC = "69400002-b5a3-f393-e0a9-e50e24dcca99"
# GATT characteristic the light uses to notify status back to us.
NOTIFY_CHARACTERISTIC = "69400003-b5a3-f393-e0a9-e50e24dcca99"

# Bluetooth advertised name prefixes used by Neewer lights.
NEEWER_NAME_PREFIXES: tuple[str, ...] = ("NEEWER", "NW-", "NWR", "NEEWER-")

# CCT (colour temperature) limits for the TL60 RGB, in Kelvin.
MIN_KELVIN = 2500
MAX_KELVIN = 10000

# Neutral green/magenta compensation value (0-100 maps to -50..+50).
GM_NEUTRAL = 50
