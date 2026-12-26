"""Transport choice, validation, uniqueness, options and reconfiguration."""

from __future__ import annotations

from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant import config_entries
from homeassistant.const import CONF_DEVICE, CONF_HOST, CONF_PORT, CONF_SCAN_INTERVAL
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType, InvalidData
from homeassistant.exceptions import HomeAssistantError
from modbus_connection import (
    ModbusConnectionError,
    ModbusExceptionError,
    ModbusTimeoutError,
    ReadBlock,
)
from modbus_connection.mock import MockModbusUnit
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.qidian_modbus.config_flow import (
    NotQidianError,
    _async_validate,
    _coerce_seconds,
)
from custom_components.qidian_modbus.const import (
    CONF_BAUDRATE,
    CONF_PARITY,
    CONF_TYPE,
    CONF_UNIT_ID,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    TYPE_SERIAL,
    TYPE_TCP,
)
from custom_components.qidian_modbus.helpers import YAML_HUBS_STORE, create_unique_id

VALIDATE = "custom_components.qidian_modbus.config_flow._async_validate"


async def _start_user(hass: HomeAssistant) -> Any:
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )


async def test_menu_offers_serial_and_tcp(hass: HomeAssistant) -> None:
    """The first step asks how the sensor is reached."""
    result = await _start_user(hass)
    assert result["type"] is FlowResultType.MENU
    assert result["step_id"] == "user"
    assert result["menu_options"] == ["serial", "tcp"]


async def test_tcp_entry_is_created(
    hass: HomeAssistant,
    validating: AsyncMock,
    entry_data: dict[str, Any],
    tcp_form: dict[str, Any],
) -> None:
    """A reachable TCP-connected sensor creates one entry."""
    result = await _start_user(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "tcp"}
    )
    assert result["step_id"] == "tcp"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], tcp_form)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == entry_data
    assert result["title"] == "Pressure/Level Sensor (192.0.2.10:502 #1)"
    assert result["result"].unique_id == "tcp:192.0.2.10:502#1"
    validating.assert_awaited_once()


async def test_serial_entry_uses_fixed_8n1_defaults(
    hass: HomeAssistant,
    validating: AsyncMock,
) -> None:
    """The serial form submits the factory link without extra fields."""
    result = await _start_user(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "serial"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"device": "/dev/ttyUSB0", CONF_UNIT_ID: 3},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {
        CONF_TYPE: TYPE_SERIAL,
        CONF_DEVICE: "/dev/ttyUSB0",
        CONF_BAUDRATE: 9600,
        CONF_PARITY: "N",
        CONF_UNIT_ID: 3,
    }
    assert result["result"].unique_id == create_unique_id(result["data"])


@pytest.mark.parametrize("unit_id", [1, 248, 255])
async def test_documented_address_range_is_accepted(
    hass: HomeAssistant,
    validating: AsyncMock,
    tcp_form: dict[str, Any],
    unit_id: int,
) -> None:
    """Addresses up to the documented 255 are not rejected by the form."""
    result = await _start_user(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "tcp"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**tcp_form, CONF_UNIT_ID: unit_id}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_UNIT_ID] == unit_id


@pytest.mark.parametrize("unit_id", [0, 256])
async def test_address_outside_documented_range_is_rejected(
    hass: HomeAssistant,
    validating: AsyncMock,
    tcp_form: dict[str, Any],
    unit_id: int,
) -> None:
    """Zero and 256 never reach validation."""
    result = await _start_user(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "tcp"}
    )
    with pytest.raises(InvalidData):
        await hass.config_entries.flow.async_configure(
            result["flow_id"], {**tcp_form, CONF_UNIT_ID: unit_id}
        )
    validating.assert_not_awaited()
    assert not hass.config_entries.async_entries(DOMAIN)


@pytest.mark.parametrize(
    ("error", "key"),
    [
        pytest.param(ModbusTimeoutError("timeout"), "cannot_connect", id="timeout"),
        pytest.param(
            HomeAssistantError("different settings"),
            "connection_conflict",
            id="link-conflict",
        ),
        pytest.param(NotQidianError(), "not_qidian", id="not-qidian"),
    ],
)
async def test_validation_errors_keep_the_form_without_an_entry(
    hass: HomeAssistant,
    tcp_form: dict[str, Any],
    error: Exception,
    key: str,
) -> None:
    """Each validation failure is reported in the form and creates no entry."""
    with patch(VALIDATE, new_callable=AsyncMock, side_effect=error):
        result = await _start_user(hass)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"next_step_id": "tcp"}
        )
        result = await hass.config_entries.flow.async_configure(result["flow_id"], tcp_form)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": key}
    assert result["description_placeholders"]["link"] == "192.0.2.10:502"
    assert result["description_placeholders"]["address"] == "1"
    assert not hass.config_entries.async_entries(DOMAIN)


async def test_refused_check_names_the_register(
    hass: HomeAssistant,
    tcp_form: dict[str, Any],
) -> None:
    """An illegal-register response is reported separately from silence."""
    error = ModbusExceptionError(
        2,
        "illegal data address",
        block=ReadBlock(space="holding", address=0x0020, count=1),
    )
    with patch(VALIDATE, new_callable=AsyncMock, side_effect=error):
        result = await _start_user(hass)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"next_step_id": "tcp"}
        )
        result = await hass.config_entries.flow.async_configure(result["flow_id"], tcp_form)
    assert result["errors"] == {"base": "device_rejected_check"}
    assert result["description_placeholders"]["register"] == "0x0020"


async def test_refused_check_without_block_says_unknown_register(
    hass: HomeAssistant,
    tcp_form: dict[str, Any],
) -> None:
    """An exception outside a decoded block names no invented address."""
    with patch(
        VALIDATE,
        new_callable=AsyncMock,
        side_effect=ModbusExceptionError(2, "illegal data address"),
    ):
        result = await _start_user(hass)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"next_step_id": "tcp"}
        )
        result = await hass.config_entries.flow.async_configure(result["flow_id"], tcp_form)
    assert result["description_placeholders"]["register"] == "unknown"


async def test_failed_check_keeps_what_the_user_typed(
    hass: HomeAssistant,
    tcp_form: dict[str, Any],
) -> None:
    """After a failure the form is pre-filled with the submitted values."""
    submitted = {**tcp_form, CONF_UNIT_ID: 9}
    with patch(VALIDATE, new_callable=AsyncMock, side_effect=ModbusTimeoutError()):
        result = await _start_user(hass)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"next_step_id": "tcp"}
        )
        result = await hass.config_entries.flow.async_configure(result["flow_id"], submitted)
    suggested = {
        marker.schema: marker.description["suggested_value"]
        for marker in result["data_schema"].schema
        if getattr(marker, "description", None)
    }
    assert suggested[CONF_UNIT_ID] == 9
    assert suggested[CONF_HOST] == submitted[CONF_HOST]


async def test_retry_after_failure_replaces_the_stale_flow(
    hass: HomeAssistant,
    tcp_form: dict[str, Any],
) -> None:
    """A retry after an answer with a bad value is not blocked by the old flow."""
    with patch(
        VALIDATE,
        new_callable=AsyncMock,
        side_effect=[NotQidianError(), None],
    ):
        first = await _start_user(hass)
        first = await hass.config_entries.flow.async_configure(
            first["flow_id"], {"next_step_id": "tcp"}
        )
        first = await hass.config_entries.flow.async_configure(first["flow_id"], tcp_form)
        assert first["type"] is FlowResultType.FORM

        retry = await _start_user(hass)
        retry = await hass.config_entries.flow.async_configure(
            retry["flow_id"], {"next_step_id": "tcp"}
        )
        retry = await hass.config_entries.flow.async_configure(retry["flow_id"], tcp_form)

    assert retry["type"] is FlowResultType.CREATE_ENTRY
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1
    progress = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert first["flow_id"] not in {flow["flow_id"] for flow in progress}


async def test_other_link_flow_is_not_aborted(
    hass: HomeAssistant,
    tcp_form: dict[str, Any],
) -> None:
    """An unfinished flow for another link stays alive."""
    with patch(
        VALIDATE,
        new_callable=AsyncMock,
        side_effect=[ModbusTimeoutError(), None],
    ):
        first = await _start_user(hass)
        first = await hass.config_entries.flow.async_configure(
            first["flow_id"], {"next_step_id": "tcp"}
        )
        first = await hass.config_entries.flow.async_configure(
            first["flow_id"], {**tcp_form, CONF_PORT: 503}
        )
        assert first["type"] is FlowResultType.FORM

        second = await _start_user(hass)
        second = await hass.config_entries.flow.async_configure(
            second["flow_id"], {"next_step_id": "tcp"}
        )
        second = await hass.config_entries.flow.async_configure(second["flow_id"], tcp_form)

    assert second["type"] is FlowResultType.CREATE_ENTRY
    progress = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert first["flow_id"] in {flow["flow_id"] for flow in progress}


async def test_a_reconfigure_flow_is_not_aborted_by_an_add(
    hass: HomeAssistant,
    validating: AsyncMock,
    mock_entry: MockConfigEntry,
    tcp_form: dict[str, Any],
) -> None:
    """A separate reconfigure flow is not a stale add flow."""
    mock_entry.add_to_hass(hass)
    reconfigure = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_RECONFIGURE, "entry_id": mock_entry.entry_id},
    )
    assert reconfigure["type"] is FlowResultType.MENU

    user = await _start_user(hass)
    user = await hass.config_entries.flow.async_configure(user["flow_id"], {"next_step_id": "tcp"})
    user = await hass.config_entries.flow.async_configure(user["flow_id"], tcp_form)
    assert user["type"] is FlowResultType.ABORT
    assert user["reason"] == "already_configured"
    progress = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert reconfigure["flow_id"] in {flow["flow_id"] for flow in progress}


async def test_a_port_that_cannot_open_says_so(
    hass: HomeAssistant,
    tcp_form: dict[str, Any],
) -> None:
    """A TCP link that cannot be opened is not reported as silence."""
    with patch(
        VALIDATE,
        new_callable=AsyncMock,
        side_effect=ModbusConnectionError("could not open link"),
    ):
        result = await _start_user(hass)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"next_step_id": "tcp"}
        )
        result = await hass.config_entries.flow.async_configure(result["flow_id"], tcp_form)
    assert result["errors"] == {"base": "cannot_open_link"}


async def test_a_missing_serial_device_is_named(
    hass: HomeAssistant,
    validating: AsyncMock,
) -> None:
    """A path that does not exist is different from a port that is busy."""
    missing = "/dev/ttyAMA99"
    with patch(
        VALIDATE,
        new_callable=AsyncMock,
        side_effect=ModbusConnectionError("could not open serial port"),
    ):
        result = await _start_user(hass)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"next_step_id": "serial"}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"device": missing, CONF_UNIT_ID: 1}
        )
    assert result["errors"] == {"base": "port_missing"}
    assert result["description_placeholders"]["link"] == missing


async def test_port_held_under_another_spelling_is_named(
    hass: HomeAssistant,
    validating: AsyncMock,
) -> None:
    """The shared port under another path is a separate error."""
    with (
        patch(
            VALIDATE,
            new_callable=AsyncMock,
            side_effect=ModbusConnectionError("could not open serial port"),
        ),
        patch(
            "custom_components.qidian_modbus.config_flow.same_device_under_another_path",
            return_value="/dev/serial/by-id/usb-ftdi-1",
        ),
    ):
        result = await _start_user(hass)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"next_step_id": "serial"}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"device": "/dev/ttyUSB0", CONF_UNIT_ID: 1}
        )
    assert result["errors"] == {"base": "port_held_elsewhere"}
    assert result["description_placeholders"]["held"] == "/dev/serial/by-id/usb-ftdi-1"


async def test_yaml_hub_holding_the_port_is_named(
    hass: HomeAssistant,
    validating: AsyncMock,
) -> None:
    """A legacy YAML hub gets its own error with its name."""
    hass.data[YAML_HUBS_STORE] = {"default": SimpleNamespace(endpoint=("serial", "/dev/ttyAMA0"))}
    with patch(
        VALIDATE,
        new_callable=AsyncMock,
        side_effect=ModbusConnectionError("could not open serial port"),
    ):
        result = await _start_user(hass)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"next_step_id": "serial"}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"device": "/dev/ttyAMA0", CONF_UNIT_ID: 1}
        )
    assert result["errors"] == {"base": "port_used_by_yaml_hub"}
    assert result["description_placeholders"]["hub"] == "default"


async def test_adding_the_same_sensor_twice_aborts(
    hass: HomeAssistant,
    validating: AsyncMock,
    mock_entry: MockConfigEntry,
    tcp_form: dict[str, Any],
) -> None:
    """One link and address is one config entry."""
    mock_entry.add_to_hass(hass)
    result = await _start_user(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "tcp"}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], tcp_form)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reconfigure_flow_reaches_both_transports(
    hass: HomeAssistant,
    validating: AsyncMock,
    mock_entry: MockConfigEntry,
) -> None:
    """The reconfigure menu can switch a TCP entry to a serial link."""
    mock_entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_RECONFIGURE, "entry_id": mock_entry.entry_id},
    )
    assert result["type"] is FlowResultType.MENU
    assert result["menu_options"] == ["reconfigure_serial", "reconfigure_tcp"]

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "reconfigure_serial"}
    )
    assert result["step_id"] == "reconfigure_serial"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"device": "/dev/ttyUSB0", CONF_UNIT_ID: 5},
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert mock_entry.data == {
        CONF_TYPE: TYPE_SERIAL,
        CONF_DEVICE: "/dev/ttyUSB0",
        CONF_BAUDRATE: 9600,
        CONF_PARITY: "N",
        CONF_UNIT_ID: 5,
    }
    assert mock_entry.unique_id == create_unique_id(mock_entry.data)


async def test_reconfigure_tcp_address_and_duplicate_refusal(
    hass: HomeAssistant,
    validating: AsyncMock,
    mock_entry: MockConfigEntry,
    tcp_form: dict[str, Any],
) -> None:
    """A working TCP reconfigure updates the entry; another owner blocks it."""
    mock_entry.add_to_hass(hass)
    other = MockConfigEntry(
        domain=DOMAIN,
        title="other",
        data={**mock_entry.data, CONF_UNIT_ID: 2},
        unique_id="tcp:192.0.2.10:502#2",
    )
    other.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_RECONFIGURE, "entry_id": mock_entry.entry_id},
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "reconfigure_tcp"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**tcp_form, CONF_UNIT_ID: 2}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert mock_entry.data[CONF_UNIT_ID] == 1

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_RECONFIGURE, "entry_id": mock_entry.entry_id},
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "reconfigure_tcp"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**tcp_form, CONF_UNIT_ID: 5}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert mock_entry.data[CONF_UNIT_ID] == 5


async def test_failed_reconfigure_keeps_typed_address(
    hass: HomeAssistant,
    validating: AsyncMock,
    mock_entry: MockConfigEntry,
    tcp_form: dict[str, Any],
) -> None:
    """A failed reconfigure shows the newly submitted address."""
    mock_entry.add_to_hass(hass)
    with patch(VALIDATE, new_callable=AsyncMock, side_effect=ModbusTimeoutError()):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_RECONFIGURE, "entry_id": mock_entry.entry_id},
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"next_step_id": "reconfigure_tcp"}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {**tcp_form, CONF_UNIT_ID: 9}
        )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}
    suggested = {
        marker.schema: marker.description["suggested_value"]
        for marker in result["data_schema"].schema
        if getattr(marker, "description", None)
    }
    assert suggested[CONF_UNIT_ID] == 9


async def test_validation_uses_a_temporary_unit(
    hass: HomeAssistant,
    tcp_form: dict[str, Any],
    patched_unit: MockModbusUnit,
) -> None:
    """The UI check reads through the temporary unit context manager."""
    seen: dict[str, Any] = {}
    patched_unit.holding[0x0000] = 7

    @asynccontextmanager
    async def temporary_unit(
        hass: HomeAssistant,
        params: Mapping[str, Any],
        unit_id: int,
    ) -> AsyncIterator[MockModbusUnit]:
        seen["unit_id"] = unit_id
        seen["params"] = params
        yield patched_unit

    data = {CONF_TYPE: TYPE_TCP, **tcp_form, CONF_UNIT_ID: 7}
    with patch(
        "custom_components.qidian_modbus.config_flow.async_get_temporary_unit",
        temporary_unit,
    ):
        await _async_validate(hass, data)
    assert seen["unit_id"] == 7
    assert seen["params"].host == "192.0.2.10"


async def test_validation_rejects_inconsistent_qidian_registers(
    hass: HomeAssistant,
    tcp_form: dict[str, Any],
    patched_unit: MockModbusUnit,
) -> None:
    """A Qidian-looking answer must also pass the value checks."""
    patched_unit.holding[0x0003] = 7

    @asynccontextmanager
    async def temporary_unit(
        hass: HomeAssistant,
        params: Mapping[str, Any],
        unit_id: int,
    ) -> AsyncIterator[MockModbusUnit]:
        yield patched_unit

    with patch(
        "custom_components.qidian_modbus.config_flow.async_get_temporary_unit",
        temporary_unit,
    ):
        with pytest.raises(NotQidianError):
            await _async_validate(hass, {CONF_TYPE: TYPE_TCP, **tcp_form, CONF_UNIT_ID: 1})


async def test_options_flow_reads_and_writes_interval(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
) -> None:
    """The options form uses the current period and saves whole seconds."""
    result = await hass.config_entries.options.async_init(loaded_entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"
    fields = {marker.schema for marker in result["data_schema"].schema}
    assert CONF_SCAN_INTERVAL in fields
    assert loaded_entry.options.get(CONF_SCAN_INTERVAL) is None

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_SCAN_INTERVAL: "60"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert loaded_entry.options[CONF_SCAN_INTERVAL] == 60
    assert loaded_entry.runtime_data.update_interval.total_seconds() == 60
    assert loaded_entry.entry_id


async def test_options_flow_default_is_fifteen(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
) -> None:
    """An entry without options has the documented default period."""
    assert loaded_entry.runtime_data.update_interval.total_seconds() == DEFAULT_SCAN_INTERVAL


@pytest.mark.parametrize("value", [4, 301, 5.5, "not-a-number"])
async def test_options_flow_rejects_invalid_value_without_change(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
    value: Any,
) -> None:
    """The form keeps the old options when its value fails validation."""
    result = await hass.config_entries.options.async_init(loaded_entry.entry_id)
    with pytest.raises(InvalidData):
        await hass.config_entries.options.async_configure(
            result["flow_id"], {CONF_SCAN_INTERVAL: value}
        )
    assert CONF_SCAN_INTERVAL not in loaded_entry.options


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (5, 5),
        ("60", 60),
        ("120", 120),
        (300.0, 300),
    ],
)
def test_seconds_validator_accepts_numbers_and_numeric_strings(
    value: Any,
    expected: int,
) -> None:
    """Frontend and script values are both normalised to a whole number of seconds."""
    assert _coerce_seconds(value) == expected


@pytest.mark.parametrize("value", [True, None, "not-a-number", 5.5, 4, 301])
def test_seconds_validator_rejects_invalid_values(value: Any) -> None:
    """Booleans, fractions and out-of-range values are rejected."""
    with pytest.raises((TypeError, ValueError)):
        _coerce_seconds(value)
