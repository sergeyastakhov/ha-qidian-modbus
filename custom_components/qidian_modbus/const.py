"""Constants for the Qidian QDY30A integration."""

from __future__ import annotations

from typing import Final

from homeassistant.const import Platform

DOMAIN: Final = "qidian_modbus"
MANUFACTURER: Final = "Anhui Qidian Automation Technology Co., Ltd."
MODEL: Final = "Pressure/Level Sensor"
INTEGRATION_VERSION: Final = "0.1.0"

PLATFORMS: Final[list[Platform]] = [
    Platform.SENSOR,
    Platform.NUMBER,
    Platform.BUTTON,
]

CONF_TYPE: Final = "type"
CONF_UNIT_ID: Final = "unit_id"
CONF_BAUDRATE: Final = "baudrate"
CONF_PARITY: Final = "parity"

TYPE_SERIAL: Final = "serial"
TYPE_TCP: Final = "tcp"

DEFAULT_BAUDRATE: Final = 9600
DEFAULT_PARITY: Final = "N"
DEFAULT_PORT: Final = 502
DEFAULT_UNIT_ID: Final = 1

MIN_UNIT_ID: Final = 1
MAX_UNIT_ID: Final = 255

BAUDRATE_OPTIONS: Final = (
    1200,
    2400,
    4800,
    9600,
    19200,
    38400,
    57600,
    115200,
)
PARITY_OPTIONS: Final = ("N", "E", "O")

DEFAULT_SCAN_INTERVAL: Final = 15
MIN_SCAN_INTERVAL: Final = 5
MAX_SCAN_INTERVAL: Final = 300

# Settings are read on the first State update and then, at most, once a minute.
SETTINGS_MIN_INTERVAL: Final = 60

MAX_CONSECUTIVE_FAILURES: Final = 3

READ_ONLY_KEYS: Final = (
    "address",
    "baud_code",
    "unit",
    "decimal_places",
    "range_zero",
    "range_full",
    "parity",
)
