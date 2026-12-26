"""Configure one Qidian QDY30A sensor over Modbus RTU or TCP."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

import probatio
from homeassistant.components.modbus import async_get_temporary_unit
from homeassistant.config_entries import (
    SOURCE_USER,
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import (
    CONF_DEVICE,
    CONF_HOST,
    CONF_PORT,
    CONF_SCAN_INTERVAL,
)
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    SerialPortSelector,
    TextSelector,
)
from modbus_connection import ModbusConnectionError, ModbusError, ModbusExceptionError
from probatio import Schema
from qidian_modbus_library import QidianSensorDevice

from .const import (
    BAUDRATE_OPTIONS,
    CONF_BAUDRATE,
    CONF_PARITY,
    CONF_TYPE,
    CONF_UNIT_ID,
    DEFAULT_BAUDRATE,
    DEFAULT_PARITY,
    DEFAULT_PORT,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_UNIT_ID,
    DOMAIN,
    MAX_SCAN_INTERVAL,
    MAX_UNIT_ID,
    MIN_SCAN_INTERVAL,
    MIN_UNIT_ID,
    PARITY_OPTIONS,
    TYPE_SERIAL,
    TYPE_TCP,
)
from .helpers import (
    create_link_label,
    create_modbus_params,
    create_title,
    create_unique_id,
    held_serial_links,
    same_device_under_another_path,
    serial_port_exists,
    yaml_hub_for,
    yaml_hubs_using,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

    from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)


class NotQidianError(Exception):
    """The device answered but its documented registers are not consistent."""


def _number(minimum: int, maximum: int) -> probatio.All[int]:
    """A boxed number field with hard bounds, handed back as an int."""
    return probatio.All(
        NumberSelector(NumberSelectorConfig(mode=NumberSelectorMode.BOX, min=minimum, max=maximum)),
        probatio.Coerce(int),
    )


def _select(options: list[str]) -> SelectSelector:
    """A dropdown of the given options."""
    return SelectSelector(SelectSelectorConfig(options=options, mode=SelectSelectorMode.DROPDOWN))


def _coerce_seconds(value: Any) -> int:
    """Accept a whole number of seconds from either a browser or a test."""
    if isinstance(value, bool):
        raise TypeError("seconds must be a number")
    try:
        number = float(value)
    except (TypeError, ValueError) as err:
        raise ValueError("seconds must be a number") from err
    if not number.is_integer():
        raise ValueError("seconds must be a whole number")
    seconds = int(number)
    if not MIN_SCAN_INTERVAL <= seconds <= MAX_SCAN_INTERVAL:
        raise ValueError("seconds outside the allowed range")
    return seconds


def _scan_interval_field() -> probatio.All[int]:
    """The numeric selector and whole-second validation for the poll period."""
    return probatio.All(
        NumberSelector(
            NumberSelectorConfig(
                mode=NumberSelectorMode.BOX,
                min=MIN_SCAN_INTERVAL,
                max=MAX_SCAN_INTERVAL,
                step=1,
                unit_of_measurement="s",
            )
        ),
        _coerce_seconds,
    )


STEP_SERIAL_SCHEMA = Schema(
    {
        probatio.Required(CONF_DEVICE): SerialPortSelector(),
        probatio.Required(CONF_BAUDRATE, default=str(DEFAULT_BAUDRATE)): probatio.All(
            probatio.Coerce(str),
            _select([str(rate) for rate in BAUDRATE_OPTIONS]),
            probatio.Coerce(int),
        ),
        probatio.Required(CONF_PARITY, default=DEFAULT_PARITY): _select(list(PARITY_OPTIONS)),
        probatio.Required(CONF_UNIT_ID, default=DEFAULT_UNIT_ID): _number(MIN_UNIT_ID, MAX_UNIT_ID),
    }
)

STEP_TCP_SCHEMA = Schema(
    {
        probatio.Required(CONF_HOST): TextSelector(),
        probatio.Required(CONF_PORT, default=DEFAULT_PORT): _number(1, 65535),
        probatio.Required(CONF_UNIT_ID, default=DEFAULT_UNIT_ID): _number(MIN_UNIT_ID, MAX_UNIT_ID),
    }
)

SCHEMAS: dict[str, Schema] = {
    TYPE_SERIAL: STEP_SERIAL_SCHEMA,
    TYPE_TCP: STEP_TCP_SCHEMA,
}


async def _async_validate(hass: HomeAssistant, data: Mapping[str, Any]) -> None:
    """Read Settings and State once through a temporary unit and check the response."""
    async with async_get_temporary_unit(
        hass,
        create_modbus_params(data),
        int(data[CONF_UNIT_ID]),
    ) as unit:
        device = QidianSensorDevice(unit)
        await device.async_update_settings()
        await device.async_update_state()
        settings = device.settings
        if (
            settings.address != int(data[CONF_UNIT_ID])
            or settings.unit is None
            or settings.decimal_places is None
            or not 0 <= settings.decimal_places <= 4
            or device.state.value_int is None
        ):
            raise NotQidianError


class QidianConfigFlow(ConfigFlow, domain=DOMAIN):
    """Collect the link parameters and bus address for one sensor."""

    VERSION = 1

    async def async_step_user(
        self,
        user_input: dict[str, Any] | None = None,  # noqa: ARG002
    ) -> ConfigFlowResult:
        """Offer the two ways to reach a Modbus device."""
        return self.async_show_menu(step_id="user", menu_options=[TYPE_SERIAL, TYPE_TCP])

    async def async_step_serial(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Collect serial port settings."""
        return await self._async_step_connection(TYPE_SERIAL, user_input)

    async def async_step_tcp(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Collect network settings."""
        return await self._async_step_connection(TYPE_TCP, user_input)

    def _build_data(self, transport: str, user_input: Mapping[str, Any]) -> dict[str, Any]:
        """Normalise form values into JSON-serialisable entry data."""
        data: dict[str, Any] = {
            CONF_TYPE: transport,
            CONF_UNIT_ID: int(user_input[CONF_UNIT_ID]),
        }
        if transport == TYPE_SERIAL:
            data.update(
                {
                    CONF_DEVICE: str(user_input[CONF_DEVICE]),
                    CONF_BAUDRATE: int(user_input[CONF_BAUDRATE]),
                    CONF_PARITY: str(user_input[CONF_PARITY]).upper(),
                }
            )
        else:
            data.update(
                {
                    CONF_HOST: str(user_input[CONF_HOST]),
                    CONF_PORT: int(user_input[CONF_PORT]),
                }
            )
        return data

    async def _async_step_connection(
        self,
        transport: str,
        user_input: dict[str, Any] | None,
    ) -> ConfigFlowResult:
        """Validate the link with a real read, then create the entry."""
        errors: dict[str, str] = {}
        placeholders: dict[str, str] = {}
        if user_input is not None:
            data = self._build_data(transport, user_input)
            unique_id = create_unique_id(data)
            self._abort_stale_flows(unique_id)
            await self.async_set_unique_id(unique_id)
            errors, placeholders = await self._async_check(data)
            if not errors:
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=create_title(data), data=data)
        return self.async_show_form(
            step_id=transport,
            data_schema=self._form(transport, user_input),
            errors=errors,
            description_placeholders=placeholders or None,
        )

    def _abort_stale_flows(self, unique_id: str) -> None:
        """Drop an unfinished add-flow for the same device left in the manager."""
        for progress in self.hass.config_entries.flow.async_progress_by_handler(
            self.handler, include_uninitialized=True
        ):
            if progress["flow_id"] == self.flow_id:
                continue
            if progress["context"].get("source") != SOURCE_USER:
                continue
            if progress["context"].get("unique_id") == unique_id:
                self.hass.config_entries.flow.async_abort(progress["flow_id"])

    def _form(self, transport: str, user_input: dict[str, Any] | None) -> Schema:
        """Return the form, prefilled with what the user typed after a failure."""
        schema = SCHEMAS[transport]
        if user_input is None:
            return schema
        return self.add_suggested_values_to_schema(schema, user_input)

    async def _async_check(  # noqa: PLR0911
        self, data: Mapping[str, Any]
    ) -> tuple[dict[str, str], dict[str, str]]:
        """Report why the device could not be confirmed, if it could not."""
        placeholders = {
            "link": create_link_label(data),
            "address": str(int(data[CONF_UNIT_ID])),
        }
        try:
            await _async_validate(self.hass, data)
        except ModbusConnectionError as err:
            _LOGGER.debug("cannot open the link %s: %s", create_unique_id(data), err)
            _LOGGER.debug(
                "serial links the modbus component holds: %s",
                ", ".join(held_serial_links(self.hass)) or "none",
            )
            _LOGGER.debug(
                "serial ports used by a YAML modbus setup: %s",
                ", ".join(f"{port} ({name})" for name, port in yaml_hubs_using(self.hass))
                or "none",
            )
            hub = yaml_hub_for(self.hass, data)
            if hub is not None:
                return {"base": "port_used_by_yaml_hub"}, {**placeholders, "hub": hub}
            held = same_device_under_another_path(self.hass, data)
            if held is not None:
                _LOGGER.debug("the same device is already open as %s", held)
                return {"base": "port_held_elsewhere"}, {**placeholders, "held": held}
            if not serial_port_exists(data):
                _LOGGER.debug("serial device %s does not exist", placeholders["link"])
                return {"base": "port_missing"}, placeholders
            return {"base": "cannot_open_link"}, placeholders
        except ModbusExceptionError as err:
            _LOGGER.debug("the device at %s refused the check: %s", create_unique_id(data), err)
            block = err.block
            register = "unknown" if block is None else f"0x{block.address:04X}"
            return {"base": "device_rejected_check"}, {**placeholders, "register": register}
        except NotQidianError:
            _LOGGER.debug("the device at %s did not answer like a Qidian", create_unique_id(data))
            return {"base": "not_qidian"}, placeholders
        except ModbusError as err:
            _LOGGER.debug("no answer from %s: %s", create_unique_id(data), err)
            return {"base": "cannot_connect"}, placeholders
        except HomeAssistantError as err:
            _LOGGER.debug("the link %s is taken: %s", create_unique_id(data), err)
            return {"base": "connection_conflict"}, placeholders
        return {}, placeholders

    async def async_step_reconfigure(
        self,
        user_input: dict[str, Any] | None = None,  # noqa: ARG002
    ) -> ConfigFlowResult:
        """Let the user pick the transport before editing its link parameters."""
        return self.async_show_menu(
            step_id="reconfigure",
            menu_options=["reconfigure_serial", "reconfigure_tcp"],
        )

    async def async_step_reconfigure_serial(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Edit an existing entry as a serial link."""
        return await self._async_step_reconfigure(TYPE_SERIAL, user_input)

    async def async_step_reconfigure_tcp(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Edit an existing entry as a TCP gateway."""
        return await self._async_step_reconfigure(TYPE_TCP, user_input)

    async def _async_step_reconfigure(
        self,
        transport: str,
        user_input: dict[str, Any] | None,
    ) -> ConfigFlowResult:
        """Validate the new link, then reload the same config entry."""
        entry: ConfigEntry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        placeholders: dict[str, str] = {}
        if user_input is not None:
            data = self._build_data(transport, user_input)
            errors, placeholders = await self._async_check(data)
            if not errors:
                unique_id = create_unique_id(data)
                if self._another_entry_owns(unique_id, entry):
                    return self.async_abort(reason="already_configured")
                await self.async_set_unique_id(unique_id)
                return self.async_update_reload_and_abort(
                    entry,
                    unique_id=unique_id,
                    data=data,
                    title=create_title(data),
                )
        suggested = (
            user_input
            if user_input is not None
            else entry.data
            if entry.data[CONF_TYPE] == transport
            else None
        )
        schema = SCHEMAS[transport]
        data_schema = (
            schema if suggested is None else self.add_suggested_values_to_schema(schema, suggested)
        )
        return self.async_show_form(
            step_id=f"reconfigure_{transport}",
            data_schema=data_schema,
            errors=errors,
            description_placeholders=placeholders or None,
        )

    def _another_entry_owns(self, unique_id: str, entry: ConfigEntry) -> bool:
        """Whether a different entry already claims this link and bus address."""
        return any(
            other.unique_id == unique_id and other.entry_id != entry.entry_id
            for other in self._async_current_entries()
        )

    @staticmethod
    def async_get_options_flow(_config_entry: ConfigEntry) -> QidianOptionsFlow:
        """Return the options flow for the State poll period."""
        return QidianOptionsFlow()


class QidianOptionsFlow(OptionsFlowWithReload):
    """Change how often Home Assistant reads State from this device."""

    async def async_step_init(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Show the poll-period form or save its integer number of seconds."""
        current = int(self.config_entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL))
        if user_input is not None:
            seconds = _coerce_seconds(user_input[CONF_SCAN_INTERVAL])
            return self.async_create_entry(
                title="",
                data={CONF_SCAN_INTERVAL: seconds},
            )
        schema = Schema(
            {
                probatio.Required(CONF_SCAN_INTERVAL, default=current): _scan_interval_field(),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
