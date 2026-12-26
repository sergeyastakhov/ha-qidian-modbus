"""Polling order, the Settings minute window and availability."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import TYPE_CHECKING

import pytest
from homeassistant.const import CONF_SCAN_INTERVAL
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from modbus_connection import ModbusTimeoutError

from custom_components.qidian_modbus.const import (
    DOMAIN,
    MAX_CONSECUTIVE_FAILURES,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from modbus_connection.mock import MockModbusUnit
    from pytest_homeassistant_custom_component.common import MockConfigEntry


def _entity_id(hass: HomeAssistant, entry: MockConfigEntry, key: str) -> str:
    """Look up a sensor entity id through the entity registry."""
    found = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_{key}")
    assert found is not None
    return found


def _read_addresses(unit: MockModbusUnit, start: int) -> list[int]:
    """Addresses of the read events since ``start``."""
    return [event.address for event in unit.read_events[start:]]


async def test_first_update_reads_settings_before_state(
    hass: HomeAssistant,
    mock_entry: MockConfigEntry,
    patched_unit: MockModbusUnit,
) -> None:
    """The first State value needs the scale from Settings first."""
    start = len(patched_unit.read_events)
    mock_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_entry.entry_id)
    await hass.async_block_till_done()

    addresses = _read_addresses(patched_unit, start)
    assert addresses[:4] == [0x0000, 0x0005, 0x000C, 0x0025]
    assert addresses[4:] == [0x0004, 0x0016]


async def test_settings_are_read_only_with_a_state_poll_and_once_a_minute(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
    patched_unit: MockModbusUnit,
) -> None:
    """Settings never outpace State and wait for a full minute after a success."""
    coordinator = loaded_entry.runtime_data
    now = dt_util.utcnow()
    coordinator._last_settings_read = now - timedelta(seconds=30)
    start = len(patched_unit.read_events)

    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert _read_addresses(patched_unit, start) == [0x0004, 0x0016]

    coordinator._last_settings_read = now - timedelta(seconds=61)
    start = len(patched_unit.read_events)
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert _read_addresses(patched_unit, start) == [
        0x0000,
        0x0005,
        0x000C,
        0x0025,
        0x0004,
        0x0016,
    ]


@pytest.mark.parametrize("seconds", [15, 45, 300])
async def test_configured_state_interval_comes_from_entry_options(
    hass: HomeAssistant,
    mock_entry: MockConfigEntry,
    seconds: int,
) -> None:
    """The coordinator uses the period saved in options."""
    mock_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(mock_entry, options={CONF_SCAN_INTERVAL: seconds})
    assert await hass.config_entries.async_setup(mock_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_entry.runtime_data.update_interval == timedelta(seconds=seconds)


async def test_a_failed_settings_read_does_not_fail_the_state_poll(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
    patched_unit: MockModbusUnit,
) -> None:
    """State still arrives; the failed Settings read is retried next time."""
    coordinator = loaded_entry.runtime_data
    old = dt_util.utcnow() - timedelta(seconds=61)
    coordinator._last_settings_read = old
    patched_unit.fail_read(0x0000, ModbusTimeoutError("settings timeout"))

    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert coordinator.last_update_success is True
    assert coordinator.last_error == "ModbusTimeoutError"
    assert coordinator._last_settings_read == old

    patched_unit.fail_read(0x0000, None)
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert coordinator.last_error is None
    assert coordinator._last_settings_read is not None
    assert coordinator._last_settings_read > old


async def test_three_failures_make_entities_unavailable_and_recover(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
    patched_unit: MockModbusUnit,
    caplog: logging.LogRecord,
) -> None:
    """Short frame loss is tolerated; the third miss hides entities until recovery."""
    coordinator = loaded_entry.runtime_data
    entity_id = _entity_id(hass, loaded_entry, "measurement")
    assert hass.states.get(entity_id).state == "1.7"  # type: ignore[union-attr]

    patched_unit.fail_requests(ModbusTimeoutError())
    with caplog.at_level(logging.WARNING, logger="custom_components.qidian_modbus.coordinator"):
        for _ in range(MAX_CONSECUTIVE_FAILURES - 1):
            await coordinator.async_refresh()
            await hass.async_block_till_done()
            assert coordinator.last_update_success is True
            assert hass.states.get(entity_id).state == "1.7"  # type: ignore[union-attr]

        await coordinator.async_refresh()
        await hass.async_block_till_done()
        assert coordinator.last_update_success is False
        assert hass.states.get(entity_id).state == "unavailable"  # type: ignore[union-attr]
        assert coordinator.last_error is not None
        assert "ModbusTimeoutError" in coordinator.last_error
        warnings = [r for r in caplog.records if "marking unavailable" in r.message]
        assert len(warnings) == 1

        # Another failed poll does not log the warning again.
        await coordinator.async_refresh()
        await hass.async_block_till_done()
        warnings = [r for r in caplog.records if "marking unavailable" in r.message]
        assert len(warnings) == 1

    patched_unit.fail_requests(None)
    with caplog.at_level(logging.INFO, logger="custom_components.qidian_modbus.coordinator"):
        await coordinator.async_refresh()
        await hass.async_block_till_done()
        assert coordinator.last_update_success is True
        assert hass.states.get(entity_id).state == "1.7"  # type: ignore[union-attr]
        assert sum("answering again" in record.message for record in caplog.records) == 1


async def test_state_value_none_is_unknown_while_link_is_up(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
    patched_unit: MockModbusUnit,
) -> None:
    """A missing scale is an unknown value, not an unavailable link."""
    patched_unit.holding[0x0003] = 5
    coordinator = loaded_entry.runtime_data
    coordinator._last_settings_read = dt_util.utcnow() - timedelta(seconds=61)
    await coordinator.async_refresh()
    await hass.async_block_till_done()

    entity_id = _entity_id(hass, loaded_entry, "measurement")
    assert coordinator.last_update_success is True
    assert hass.states.get(entity_id).state == "unknown"  # type: ignore[union-attr]
