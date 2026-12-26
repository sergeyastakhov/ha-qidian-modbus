"""Diagnostics must be useful, private and available after failed polls."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from homeassistant.const import CONF_DEVICE, CONF_HOST, CONF_PORT, CONF_SCAN_INTERVAL
from modbus_connection import ModbusTimeoutError
from pytest_homeassistant_custom_component.common import MockConfigEntry
from qidian_modbus_library import __version__ as library_version

from custom_components.qidian_modbus.const import (
    CONF_BAUDRATE,
    CONF_PARITY,
    CONF_TYPE,
    CONF_UNIT_ID,
    DOMAIN,
    INTEGRATION_VERSION,
    TYPE_SERIAL,
)
from custom_components.qidian_modbus.diagnostics import (
    async_get_config_entry_diagnostics,
    async_get_device_diagnostics,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from modbus_connection.mock import MockModbusUnit


async def test_diagnostics_redact_network_and_expose_qidian_state(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
) -> None:
    """The report has versions, scan interval, typed data and raw registers."""
    diagnostics = await async_get_config_entry_diagnostics(hass, loaded_entry)
    assert diagnostics["versions"] == {
        "integration": INTEGRATION_VERSION,
        "library": library_version,
    }
    assert diagnostics["entry"][CONF_HOST] == "**REDACTED**"
    assert diagnostics["entry"][CONF_PORT] == 502
    assert diagnostics["entry"][CONF_SCAN_INTERVAL] == 15
    assert diagnostics["last_update"]["success"] is True
    assert diagnostics["state"]["value"] == pytest.approx(1.7)
    assert diagnostics["state"]["value_int"] == 17
    assert diagnostics["state"]["value_float"] == pytest.approx(1.72)
    assert diagnostics["settings"]["unit"] == 17
    assert diagnostics["settings"]["decimal_places"] == 1
    assert diagnostics["settings"]["zero_offset"] == 0.0
    assert diagnostics["raw_registers"]["holding"][0x0004] == 17
    assert diagnostics["errors"] == {
        "settings_error": None,
        "raw_registers_error": None,
    }


async def test_diagnostics_survive_unavailable_device(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
    patched_unit: MockModbusUnit,
) -> None:
    """After failures the report keeps cached data and names the errors."""
    coordinator = loaded_entry.runtime_data
    patched_unit.fail_requests(ModbusTimeoutError())
    for _ in range(3):
        await coordinator.async_refresh()
        await hass.async_block_till_done()
    assert coordinator.last_update_success is False

    diagnostics = await async_get_config_entry_diagnostics(hass, loaded_entry)
    assert diagnostics["last_update"]["success"] is False
    assert diagnostics["last_update"]["last_error_type"] == "ModbusTimeoutError"
    assert diagnostics["last_update"]["last_success"] is not None
    assert diagnostics["state"]["value_int"] == 17
    assert diagnostics["raw_registers"] is None
    assert diagnostics["errors"] == {
        "settings_error": "ModbusTimeoutError",
        "raw_registers_error": "ModbusTimeoutError",
    }


async def test_device_diagnostics_is_the_same_report(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
) -> None:
    """The device-level handler returns the entry report."""
    entry_report = await async_get_config_entry_diagnostics(hass, loaded_entry)
    device_report = await async_get_device_diagnostics(hass, loaded_entry, None)  # type: ignore[arg-type]
    assert device_report == entry_report


async def test_serial_port_is_redacted(hass: HomeAssistant) -> None:
    """A serial path is hidden while the line settings stay readable."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Pressure/Level Sensor (/dev/ttyUSB0 #1)",
        data={
            CONF_TYPE: TYPE_SERIAL,
            CONF_DEVICE: "/dev/ttyUSB0",
            CONF_BAUDRATE: 9600,
            CONF_PARITY: "N",
            CONF_UNIT_ID: 1,
        },
        unique_id="serial:/dev/ttyUSB0:9600:N#1",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostics["entry"][CONF_DEVICE] == "**REDACTED**"
    assert diagnostics["entry"][CONF_BAUDRATE] == 9600
    assert diagnostics["entry"][CONF_PARITY] == "N"
    assert diagnostics["entry"][CONF_UNIT_ID] == 1
