"""Shared fixtures for the Qidian Modbus tests."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from unittest.mock import AsyncMock, patch

import pytest
from modbus_connection.mock import MockModbusConnection, MockModbusUnit
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.qidian_modbus.const import (
    CONF_TYPE,
    CONF_UNIT_ID,
    DOMAIN,
    TYPE_TCP,
)

if TYPE_CHECKING:
    from collections.abc import Generator

    from homeassistant.core import HomeAssistant

SETUP_UNIT = "custom_components.qidian_modbus.async_get_unit"
VALIDATE = "custom_components.qidian_modbus.config_flow._async_validate"
GATEWAY_HOST = "192.0.2.10"
GATEWAY_PORT = 502


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Let the Home Assistant harness load this custom component."""


@pytest.fixture
def mock_unit() -> MockModbusUnit:
    """An in-memory QDY30A at address 1, with one decimal place and cm."""
    unit = MockModbusConnection().for_unit(1)
    unit.holding.update(
        {
            0x0000: 1,
            0x0001: 3,
            0x0002: 17,
            0x0003: 1,
            0x0004: 17,
            0x0005: 0,
            0x0006: 5000,
            0x000C: 0,
            0x0016: [0x3FDC, 0x28F6],
            0x0025: 0,
        }
    )
    return unit


@pytest.fixture
def entry_data() -> dict[str, Any]:
    """Connection settings for a sensor reached through a TCP gateway."""
    return {
        CONF_TYPE: TYPE_TCP,
        "host": GATEWAY_HOST,
        "port": GATEWAY_PORT,
        CONF_UNIT_ID: 1,
    }


@pytest.fixture
def tcp_form(entry_data: dict[str, Any]) -> dict[str, Any]:
    """What the user submits on the TCP step."""
    return {key: value for key, value in entry_data.items() if key != CONF_TYPE}


@pytest.fixture
def mock_entry(entry_data: dict[str, Any]) -> MockConfigEntry:
    """An unloaded config entry for one Qidian sensor."""
    return MockConfigEntry(
        domain=DOMAIN,
        title=f"Pressure/Level Sensor ({GATEWAY_HOST}:{GATEWAY_PORT} #1)",
        data=entry_data,
        unique_id=f"tcp:{GATEWAY_HOST}:{GATEWAY_PORT}#1",
    )


@pytest.fixture
def validating() -> Generator[AsyncMock]:
    """Pretend the validation read passed, without touching a bus."""
    with patch(VALIDATE, new_callable=AsyncMock) as validate:
        yield validate


@pytest.fixture(autouse=True)
def patched_unit(mock_unit: MockModbusUnit) -> Generator[MockModbusUnit]:
    """Hand setup the seeded in-memory unit instead of opening a real link."""
    with patch(SETUP_UNIT, return_value=mock_unit):
        yield mock_unit


@pytest.fixture
async def loaded_entry(
    hass: HomeAssistant,
    mock_entry: MockConfigEntry,
) -> MockConfigEntry:
    """Add the entry, set it up and return it with runtime data."""
    mock_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_entry.entry_id)
    await hass.async_block_till_done()
    return mock_entry
