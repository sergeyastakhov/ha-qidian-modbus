"""Measurement sensors, their unit mapping and the zero-offset number."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING

import pytest
from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.const import UnitOfLength, UnitOfPressure
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from modbus_connection import ModbusExceptionError, ModbusTimeoutError
from modbus_connection.mock import WriteEvent
from pytest_homeassistant_custom_component.syrupy import HomeAssistantSnapshotExtension
from qidian_modbus_library import MeasurementUnit
from syrupy.assertion import SnapshotAssertion

from custom_components.qidian_modbus.const import (
    DOMAIN,
    MANUFACTURER,
    MODEL,
)
from custom_components.qidian_modbus.units import NO_DISPLAY, display_for

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from modbus_connection.mock import MockModbusUnit
    from pytest_homeassistant_custom_component.common import MockConfigEntry


EXPECTED_DISPLAY = {
    MeasurementUnit.MPA: ("MPa", None),
    MeasurementUnit.KPA: (UnitOfPressure.KPA, SensorDeviceClass.PRESSURE),
    MeasurementUnit.PA: (UnitOfPressure.PA, SensorDeviceClass.PRESSURE),
    MeasurementUnit.BAR: (UnitOfPressure.BAR, SensorDeviceClass.PRESSURE),
    MeasurementUnit.MBAR: (UnitOfPressure.MBAR, SensorDeviceClass.PRESSURE),
    MeasurementUnit.KGCM2: ("kgf/cm²", None),
    MeasurementUnit.PSI: (UnitOfPressure.PSI, SensorDeviceClass.PRESSURE),
    MeasurementUnit.MH2O: ("mH₂O", None),
    MeasurementUnit.MMH2O: ("mmH₂O", None),
    MeasurementUnit.INH2O: (UnitOfPressure.INH2O, SensorDeviceClass.PRESSURE),
    MeasurementUnit.H2O_UNSPECIFIED: (None, None),
    MeasurementUnit.MHG: ("mHg", None),
    MeasurementUnit.MMHG: (UnitOfPressure.MMHG, SensorDeviceClass.PRESSURE),
    MeasurementUnit.INHG: (UnitOfPressure.INHG, SensorDeviceClass.PRESSURE),
    MeasurementUnit.ATM: (UnitOfPressure.ATM, SensorDeviceClass.PRESSURE),
    MeasurementUnit.TORR: ("Torr", None),
    MeasurementUnit.M: (UnitOfLength.METERS, SensorDeviceClass.DISTANCE),
    MeasurementUnit.CM: (UnitOfLength.CENTIMETERS, SensorDeviceClass.DISTANCE),
    MeasurementUnit.MM: (UnitOfLength.MILLIMETERS, SensorDeviceClass.DISTANCE),
    MeasurementUnit.KG: ("kg", SensorDeviceClass.WEIGHT),
    MeasurementUnit.CELSIUS: ("°C", SensorDeviceClass.TEMPERATURE),
    MeasurementUnit.PH: (None, SensorDeviceClass.PH),
    MeasurementUnit.FAHRENHEIT: ("°F", SensorDeviceClass.TEMPERATURE),
    MeasurementUnit.EMPTY: (None, None),
}


@pytest.mark.parametrize(("unit", "expected"), list(EXPECTED_DISPLAY.items()))
def test_every_measurement_unit_is_mapped(
    unit: MeasurementUnit,
    expected: tuple[str | None, SensorDeviceClass | None],
) -> None:
    """Every documented unit has the intended unit and device class."""
    display = display_for(unit)
    assert (display.unit, display.device_class) == expected


def test_unknown_measurement_unit_has_no_display_metadata() -> None:
    """A missing enum value is shown as a plain numeric sensor."""
    assert display_for(None) == NO_DISPLAY


def _entity_id(hass: HomeAssistant, entry: MockConfigEntry, platform: str, key: str) -> str:
    """Look up one entity by its stable unique id."""
    found = er.async_get(hass).async_get_entity_id(platform, DOMAIN, f"{entry.entry_id}_{key}")
    assert found is not None
    return found


async def test_measurement_sensor_and_disabled_diagnostics(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
) -> None:
    """The measurement is available; raw sensors are diagnostic and disabled."""
    measurement_id = _entity_id(hass, loaded_entry, "sensor", "measurement")
    state = hass.states.get(measurement_id)
    assert state is not None
    assert state.state == "1.7"
    assert state.attributes["unit_of_measurement"] == "cm"
    assert state.attributes["device_class"] == "distance"
    assert state.attributes["state_class"] == "measurement"

    registry = er.async_get(hass)
    for key in ("value_int", "value_float"):
        entity_id = _entity_id(hass, loaded_entry, "sensor", key)
        assert hass.states.get(entity_id) is None
        record = registry.async_get(entity_id)
        assert record is not None
        assert record.disabled_by is not None
        assert record.entity_category == "diagnostic"


async def test_enabled_diagnostic_sensors_expose_library_values(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
) -> None:
    """Enabling a raw sensor shows the unmodified value from the library."""
    registry = er.async_get(hass)
    for key in ("value_int", "value_float"):
        registry.async_update_entity(
            _entity_id(hass, loaded_entry, "sensor", key),
            disabled_by=None,
        )
    await hass.config_entries.async_reload(loaded_entry.entry_id)
    await hass.async_block_till_done()

    int_state = hass.states.get(_entity_id(hass, loaded_entry, "sensor", "value_int"))
    float_state = hass.states.get(_entity_id(hass, loaded_entry, "sensor", "value_float"))
    assert int_state is not None
    assert int_state.state == "17"
    assert "unit_of_measurement" not in int_state.attributes
    assert float_state is not None
    assert float(float_state.state) == pytest.approx(1.72)
    assert float_state.attributes["unit_of_measurement"] == "cm"


async def test_device_card_uses_full_manufacturer_and_generic_model(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
) -> None:
    """The device card does not guess a concrete sensor model."""
    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, loaded_entry.entry_id), loaded_entry.entry_id
    )
    assert device is not None
    assert device.manufacturer == MANUFACTURER
    assert device.model == MODEL
    assert device.sw_version is None
    assert device.serial_number is None


async def test_settings_change_replaces_unit_and_scale_without_reload(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
    patched_unit: MockModbusUnit,
) -> None:
    """A new unit and scale from Settings reach the same entities."""
    entity_id = _entity_id(hass, loaded_entry, "sensor", "measurement")
    patched_unit.holding[0x0002] = int(MeasurementUnit.KPA)
    patched_unit.holding[0x0003] = 2
    patched_unit.holding[0x0004] = 1234
    coordinator = loaded_entry.runtime_data
    coordinator._last_settings_read = dt_util.utcnow() - timedelta(seconds=61)

    await coordinator.async_refresh()
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state is not None
    assert state.state == "12.34"
    assert state.attributes["unit_of_measurement"] == "kPa"
    assert state.attributes["device_class"] == "pressure"
    assert hass.states.get(_entity_id(hass, loaded_entry, "number", "zero_offset")) is not None


async def test_zero_value_stays_available(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
    patched_unit: MockModbusUnit,
) -> None:
    """A real zero is not confused with missing data."""
    patched_unit.holding[0x0004] = 0
    await loaded_entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    state = hass.states.get(_entity_id(hass, loaded_entry, "sensor", "measurement"))
    assert state is not None
    assert state.state == "0.0"


async def test_zero_offset_number_shows_library_metadata(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
) -> None:
    """The number takes value, bounds, step and unit from the library Settings."""
    entity_id = _entity_id(hass, loaded_entry, "number", "zero_offset")
    state = hass.states.get(entity_id)
    assert state is not None
    assert state.state == "0.0"
    assert state.attributes["min"] == -3276.8
    assert state.attributes["max"] == 3276.7
    assert state.attributes["step"] == 0.1
    assert state.attributes["unit_of_measurement"] == "cm"
    record = er.async_get(hass).async_get(entity_id)
    assert record is not None
    assert record.entity_category == "config"


async def test_zero_offset_number_follows_decimal_places(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
    patched_unit: MockModbusUnit,
) -> None:
    """Changing decimal places updates the number bounds and current value."""
    patched_unit.holding[0x0003] = 2
    patched_unit.holding[0x000C] = 1234
    coordinator = loaded_entry.runtime_data
    coordinator._last_settings_read = dt_util.utcnow() - timedelta(seconds=61)
    await coordinator.async_refresh()
    await hass.async_block_till_done()

    state = hass.states.get(_entity_id(hass, loaded_entry, "number", "zero_offset"))
    assert state is not None
    assert state.state == "12.34"
    assert state.attributes["min"] == -327.68
    assert state.attributes["max"] == 327.67
    assert state.attributes["step"] == 0.01


async def test_zero_offset_number_is_unavailable_for_invalid_scale(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
    patched_unit: MockModbusUnit,
) -> None:
    """Invalid decimal places leave the number without usable bounds."""
    patched_unit.holding[0x0003] = 5
    coordinator = loaded_entry.runtime_data
    coordinator._last_settings_read = dt_util.utcnow() - timedelta(seconds=61)
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    state = hass.states.get(_entity_id(hass, loaded_entry, "number", "zero_offset"))
    assert state is not None
    assert state.state == "unavailable"


async def test_zero_offset_service_writes_and_refreshes_state(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
    patched_unit: MockModbusUnit,
) -> None:
    """A number set sends one FC06 and the next State read shows the result."""
    writes: list[WriteEvent] = []

    def _update_value(event: WriteEvent) -> None:
        writes.append(event)
        patched_unit.holding[0x0004] = 25

    patched_unit.on_write(_update_value)
    await hass.services.async_call(
        "number",
        "set_value",
        {
            "entity_id": _entity_id(hass, loaded_entry, "number", "zero_offset"),
            "value": 2.5,
        },
        blocking=True,
    )
    await hass.async_block_till_done()

    assert writes == [WriteEvent("holding", 0x000C, [25], 0x06)]
    assert loaded_entry.runtime_data.device.settings.zero_offset == 2.5
    number_state = hass.states.get(_entity_id(hass, loaded_entry, "number", "zero_offset"))
    assert number_state is not None
    assert number_state.state == "2.5"
    measurement = hass.states.get(_entity_id(hass, loaded_entry, "sensor", "measurement"))
    assert measurement is not None
    assert measurement.state == "2.5"


async def test_zero_offset_rejects_out_of_range_before_bus(
    loaded_entry: MockConfigEntry,
    patched_unit: MockModbusUnit,
) -> None:
    """The library ValueError becomes a translated service validation error."""
    writes: list[WriteEvent] = []
    patched_unit.on_write(writes.append)
    with pytest.raises(ServiceValidationError) as caught:
        await loaded_entry.runtime_data.async_set_zero_offset(4000.0)
    assert caught.value.translation_key == "invalid_zero_offset"
    assert writes == []


async def test_zero_offset_mismatch_updates_to_stored_value(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
    patched_unit: MockModbusUnit,
) -> None:
    """A readback mismatch is translated and the number shows what was stored."""
    patched_unit.on_write(lambda event: patched_unit.holding.__setitem__(0x000C, 24))
    with pytest.raises(HomeAssistantError) as caught:
        await loaded_entry.runtime_data.async_set_zero_offset(2.5)
    await hass.async_block_till_done()
    assert caught.value.translation_key == "zero_offset_not_stored"
    assert loaded_entry.runtime_data.device.settings.zero_offset == 2.4
    state = hass.states.get(_entity_id(hass, loaded_entry, "number", "zero_offset"))
    assert state is not None
    assert state.state == "2.4"


@pytest.mark.parametrize(
    ("error", "expected_key"),
    [
        pytest.param(
            ModbusTimeoutError("no answer"),
            "no_answer",
            id="timeout",
        ),
        pytest.param(
            ModbusExceptionError(2, "illegal data address"),
            "device_rejected",
            id="modbus-exception",
        ),
    ],
)
async def test_zero_offset_modbus_errors_are_translated(
    loaded_entry: MockConfigEntry,
    patched_unit: MockModbusUnit,
    error: Exception,
    expected_key: str,
) -> None:
    """Exchange failures become translated HomeAssistantError instances."""
    patched_unit.fail_write(0x000C, error)
    with pytest.raises(HomeAssistantError) as caught:
        await loaded_entry.runtime_data.async_set_zero_offset(2.5)
    assert caught.value.translation_key == expected_key


async def test_entity_states_snapshot(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
    snapshot: SnapshotAssertion,
) -> None:
    """The visible sensor, number and button stay stable across refactors."""
    registry = er.async_get(hass)
    summary: dict[str, object] = {}
    for platform, key in (
        ("sensor", "measurement"),
        ("sensor", "value_int"),
        ("sensor", "value_float"),
        ("number", "zero_offset"),
        ("button", "save_settings"),
    ):
        entity_id = _entity_id(hass, loaded_entry, platform, key)
        state = hass.states.get(entity_id)
        record = registry.async_get(entity_id)
        assert record is not None
        summary[key] = {
            "state": None if state is None else state.state,
            "attributes": {} if state is None else dict(state.attributes),
            "disabled": record.disabled_by is not None,
            "category": record.entity_category,
        }
    assert snapshot.use_extension(HomeAssistantSnapshotExtension) == summary
