"""The explicit Save button and its result notifications."""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from modbus_connection import ModbusExceptionError, ModbusTimeoutError
from modbus_connection.mock import WriteEvent
from qidian_modbus_library import QidianSensorDevice

from custom_components.qidian_modbus.const import DOMAIN

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from modbus_connection.mock import MockModbusUnit
    from pytest_homeassistant_custom_component.common import MockConfigEntry

NOTIFICATIONS = "persistent_notification"


def _entity_id(hass: HomeAssistant, entry: MockConfigEntry, platform: str, key: str) -> str:
    """Find one entity by its stable unique id."""
    found = er.async_get(hass).async_get_entity_id(platform, DOMAIN, f"{entry.entry_id}_{key}")
    assert found is not None
    return found


def _notification(hass: HomeAssistant, entry: MockConfigEntry) -> dict[str, object] | None:
    """Return this entry's Save result notification, if one was created."""
    return hass.data.get(NOTIFICATIONS, {}).get(f"{DOMAIN}_{entry.entry_id}_save")


async def test_save_button_sends_one_write_and_shows_success(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
    patched_unit: MockModbusUnit,
) -> None:
    """Pressing Save writes 0x000F=0 once and confirms acceptance in a notification."""
    writes: list[WriteEvent] = []
    reads_before = len(patched_unit.read_events)
    patched_unit.on_write(writes.append)
    await hass.services.async_call(
        "button",
        "press",
        {"entity_id": _entity_id(hass, loaded_entry, "button", "save_settings")},
        blocking=True,
    )
    await hass.async_block_till_done()

    assert writes == [WriteEvent("holding", 0x000F, [0], 0x06)]
    assert len(patched_unit.read_events) == reads_before
    notification = _notification(hass, loaded_entry)
    assert notification is not None
    assert notification["title"] == "Qidian Modbus"
    assert "accepted" in str(notification["message"])
    assert "did not answer" not in str(notification["message"])


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        pytest.param(ModbusTimeoutError("timeout"), "did not answer", id="timeout"),
        pytest.param(
            ModbusExceptionError(2, "illegal data address"),
            "refused",
            id="device-rejected",
        ),
    ],
)
async def test_save_failure_notifies_and_raises(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
    patched_unit: MockModbusUnit,
    error: Exception,
    expected: str,
) -> None:
    """A refused or silent save calls the service error and labels it as failure."""
    patched_unit.fail_write(0x000F, error)
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            "button",
            "press",
            {"entity_id": _entity_id(hass, loaded_entry, "button", "save_settings")},
            blocking=True,
        )
    await hass.async_block_till_done()
    notification = _notification(hass, loaded_entry)
    assert notification is not None
    assert expected in str(notification["message"])
    assert "accepted the save" not in str(notification["message"])


async def test_no_reset_control_or_call_exists(
    hass: HomeAssistant,
    mock_entry: MockConfigEntry,
    patched_unit: MockModbusUnit,
) -> None:
    """The integration has no Reset button and never calls the library reset."""
    with patch.object(QidianSensorDevice, "async_reset", new_callable=AsyncMock) as reset:
        mock_entry.add_to_hass(hass)
        assert await hass.config_entries.async_setup(mock_entry.entry_id)
        await hass.async_block_till_done()

        registry = er.async_get(hass)
        platform_entities = [
            entity
            for entity in registry.entities.values()
            if entity.config_entry_id == mock_entry.entry_id
        ]
        assert {entity.entity_id.split(".")[0] for entity in platform_entities} == {
            "sensor",
            "number",
            "button",
        }
        assert all("reset" not in (entity.unique_id or "") for entity in platform_entities)
        reset.assert_not_awaited()

    writes: list[WriteEvent] = []
    patched_unit.on_write(writes.append)
    await hass.services.async_call(
        "button",
        "press",
        {"entity_id": _entity_id(hass, mock_entry, "button", "save_settings")},
        blocking=True,
    )
    assert writes == [WriteEvent("holding", 0x000F, [0], 0x06)]
