"""Setup, unload, runtime data and setup-failure behaviour."""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import ConfigEntryError, HomeAssistantError
from modbus_connection import ModbusTimeoutError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.qidian_modbus import async_setup, async_setup_entry

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from modbus_connection.mock import MockModbusUnit


async def test_setup_is_ui_only(hass: HomeAssistant) -> None:
    """The YAML setup entry point accepts nothing and always succeeds."""
    assert await async_setup(hass, {}) is True


async def test_first_refresh_sets_up_the_entry(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
) -> None:
    """The entry loads, stores a coordinator and has the verified State."""
    assert loaded_entry.state is ConfigEntryState.LOADED
    coordinator = loaded_entry.runtime_data
    assert coordinator.data is coordinator.device.state
    assert coordinator.data.value_int == 17
    assert coordinator.data.value == 1.7
    assert coordinator.last_update_success is True


async def test_unload_and_reload_keep_the_entry_id(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
) -> None:
    """Platforms unload, then the same entry can be set up again."""
    old_id = loaded_entry.entry_id
    assert await hass.config_entries.async_unload(old_id)
    await hass.async_block_till_done()
    assert loaded_entry.state is ConfigEntryState.NOT_LOADED
    assert await hass.config_entries.async_setup(old_id)
    await hass.async_block_till_done()
    assert loaded_entry.state is ConfigEntryState.LOADED
    assert loaded_entry.entry_id == old_id


async def test_setup_and_poll_send_no_writes(
    hass: HomeAssistant,
    mock_entry: MockConfigEntry,
    patched_unit: MockModbusUnit,
) -> None:
    """Startup and a coordinator refresh use only read requests."""
    writes: list[object] = []
    patched_unit.on_write(writes.append)
    mock_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_entry.entry_id)
    await hass.async_block_till_done()
    await mock_entry.runtime_data.async_refresh()
    assert writes == []


async def test_silent_unit_keeps_the_entry_in_retry(
    hass: HomeAssistant,
    mock_entry: MockConfigEntry,
    patched_unit: MockModbusUnit,
) -> None:
    """A unit that is off during startup produces ConfigEntryNotReady."""
    patched_unit.fail_requests(ModbusTimeoutError())
    mock_entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(mock_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_entry.state is ConfigEntryState.SETUP_RETRY


async def test_link_conflict_is_an_entry_error(
    hass: HomeAssistant,
    mock_entry: MockConfigEntry,
) -> None:
    """A shared-link conflict is a non-retryable ConfigEntryError."""
    with (
        patch(
            "custom_components.qidian_modbus.async_get_unit",
            side_effect=HomeAssistantError("different settings"),
        ),
        pytest.raises(ConfigEntryError) as error,
    ):
        await async_setup_entry(hass, mock_entry)
    assert error.value.translation_key == "connection_conflict"
    assert error.value.translation_placeholders == {"link": "192.0.2.10:502"}


async def test_two_addresses_on_one_gateway_are_two_entries(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
) -> None:
    """Different bus addresses create independent entries over one link."""
    second = MockConfigEntry(
        domain="qidian_modbus",
        title="Pressure/Level Sensor (192.0.2.10:502 #2)",
        data={**loaded_entry.data, "unit_id": 2},
        unique_id="tcp:192.0.2.10:502#2",
    )
    second.add_to_hass(hass)
    assert await hass.config_entries.async_setup(second.entry_id)
    await hass.async_block_till_done()
    assert len(hass.config_entries.async_entries("qidian_modbus")) == 2
