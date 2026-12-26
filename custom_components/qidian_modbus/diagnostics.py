"""Download a Qidian diagnostic report with the identifying endpoints redacted."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_DEVICE, CONF_HOST, CONF_SCAN_INTERVAL
from modbus_connection import ModbusError
from qidian_modbus_library import __version__ as library_version

from .const import DEFAULT_SCAN_INTERVAL, INTEGRATION_VERSION

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from qidian_modbus_library import Settings, State

    from . import QidianConfigEntry
    from .coordinator import QidianCoordinator

TO_REDACT = {CONF_DEVICE, CONF_HOST}


def _settings_snapshot(settings: Settings) -> dict[str, Any]:
    """Return all typed Settings, including raw and scaled register values."""
    unit = settings.unit
    return {
        "address": settings.address,
        "baud_code": None if settings.baud_code is None else int(settings.baud_code),
        "baudrate": settings.baudrate,
        "unit": None if unit is None else int(unit),
        "decimal_places": settings.decimal_places,
        "range_zero_raw": settings.range_zero_raw,
        "range_zero": settings.range_zero,
        "range_full_raw": settings.range_full_raw,
        "range_full": settings.range_full,
        "zero_offset_raw": settings.zero_offset_raw,
        "zero_offset": settings.zero_offset,
        "parity": None if settings.parity is None else int(settings.parity),
    }


def _state_snapshot(state: State) -> dict[str, Any]:
    """Return the typed State currently known to the coordinator."""
    return {
        "value": state.value,
        "value_int": state.value_int,
        "value_float": state.value_float,
    }


async def _async_collect(coordinator: QidianCoordinator) -> dict[str, Any]:
    """Shape one report, degrading to cached data when the device is silent."""
    device = coordinator.device
    entry = coordinator.config_entry
    state = coordinator.data if coordinator.data is not None else device.state

    settings_error: str | None = None
    try:
        await device.async_update_settings()
    except ModbusError as err:
        settings_error = type(err).__name__

    raw: dict[str, Any] | None = None
    raw_error: str | None = None
    try:
        raw = await device.async_read_raw(("state", "settings"))
    except ModbusError as err:
        raw_error = type(err).__name__

    entry_data = async_redact_data(dict(entry.data), TO_REDACT)
    entry_data[CONF_SCAN_INTERVAL] = int(
        entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
    )
    last_success = (
        None if coordinator.last_success is None else coordinator.last_success.isoformat()
    )
    return {
        "versions": {
            "integration": INTEGRATION_VERSION,
            "library": library_version,
        },
        "entry": entry_data,
        "last_update": {
            "success": coordinator.last_update_success,
            "last_success": last_success,
            "last_error_type": coordinator.last_error,
        },
        "state": _state_snapshot(state),
        "settings": _settings_snapshot(device.settings),
        "raw_registers": raw,
        "errors": {
            "settings_error": settings_error,
            "raw_registers_error": raw_error,
        },
    }


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,  # noqa: ARG001
    entry: QidianConfigEntry,
) -> dict[str, Any]:
    """Diagnostics for the whole entry."""
    return await _async_collect(entry.runtime_data)


async def async_get_device_diagnostics(
    hass: HomeAssistant,  # noqa: ARG001
    entry: QidianConfigEntry,
    device: object,  # noqa: ARG001
) -> dict[str, Any]:
    """Diagnostics for the one device the entry owns."""
    return await _async_collect(entry.runtime_data)
