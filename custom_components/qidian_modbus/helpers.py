"""Link parameters, identity and error classification for the Qidian integration."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, cast

from homeassistant.const import CONF_DEVICE, CONF_HOST, CONF_PORT
from homeassistant.helpers.translation import async_get_translations
from modbus_connection import ModbusSerialParams, ModbusTcpParams

from .const import (
    CONF_BAUDRATE,
    CONF_PARITY,
    CONF_TYPE,
    CONF_UNIT_ID,
    DOMAIN,
    MODEL,
    TYPE_SERIAL,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

    from homeassistant.core import HomeAssistant

# Where the modbus component keeps the connections it shares. Its config flow
# would report a clash only when the path string matches exactly.
CONNECTIONS_STORE = "modbus_connections"

# A `modbus:` setup in configuration.yaml is served by the legacy hub, which
# opens the port through its own client and is not in the shared registry.
YAML_HUBS_STORE = "modbus"


def create_modbus_params(data: Mapping[str, Any]) -> ModbusTcpParams | ModbusSerialParams:
    """Build the link parameters shared by Home Assistant's Modbus integration."""
    if data[CONF_TYPE] == TYPE_SERIAL:
        parity = str(data[CONF_PARITY])
        return ModbusSerialParams(
            device=str(data[CONF_DEVICE]),
            baudrate=int(data[CONF_BAUDRATE]),
            bytesize=8,
            parity=cast("Literal['N', 'E', 'O']", parity),
            stopbits=1,
        )
    return ModbusTcpParams(host=str(data[CONF_HOST]), port=int(data[CONF_PORT]))


def _normalized_serial_path(path: object) -> str:
    """Resolve aliases such as /dev/serial/by-id and /dev/ttyUSB0 to one path."""
    raw = str(path)
    try:
        return str(Path(raw).resolve())
    except OSError:
        return raw


def create_unique_id(data: Mapping[str, Any]) -> str:
    """Identify one bus instance by its normalized link and bus address."""
    if data[CONF_TYPE] == TYPE_SERIAL:
        link = (
            f"serial:{_normalized_serial_path(data[CONF_DEVICE])}:"
            f"{int(data[CONF_BAUDRATE])}:{data[CONF_PARITY]}"
        )
    else:
        link = f"tcp:{data[CONF_HOST]}:{int(data[CONF_PORT])}"
    return f"{link}#{int(data[CONF_UNIT_ID])}"


def create_link_label(data: Mapping[str, Any]) -> str:
    """Return the link in the words the user entered, for forms and errors."""
    if data[CONF_TYPE] == TYPE_SERIAL:
        return str(data[CONF_DEVICE])
    return f"{data[CONF_HOST]}:{data[CONF_PORT]}"


def create_title(data: Mapping[str, Any]) -> str:
    """Name an entry after the measured device family and its link and address."""
    return f"{MODEL} ({create_link_label(data)} #{int(data[CONF_UNIT_ID])})"


def serial_port_exists(data: Mapping[str, Any]) -> bool:
    """Whether the serial device the user picked is present."""
    if data[CONF_TYPE] != TYPE_SERIAL:
        return True
    return Path(str(data[CONF_DEVICE])).exists()


def present_serial_ports() -> list[str]:
    """Serial devices worth naming when a port will not open."""
    patterns = ("serial/by-id/*", "ttyUSB*", "ttyACM*", "ttyAMA*")
    found: set[str] = set()
    for pattern in patterns:
        found.update(
            f"/dev/{path.name}" if "by-id" not in pattern else str(path)
            for path in Path("/dev").glob(pattern)
        )
    return sorted(found)


def held_serial_links(hass: HomeAssistant) -> list[str]:
    """Serial devices the modbus component already has a connection for."""
    connections = hass.data.get(CONNECTIONS_STORE) or {}
    found = [
        str(key[1])
        for key in connections
        if isinstance(key, tuple) and len(key) == 2 and key[0] == "serial"
    ]
    return sorted(found)


def same_device_under_another_path(hass: HomeAssistant, data: Mapping[str, Any]) -> str | None:
    """A path the modbus component holds for the same device as the one submitted."""
    if data[CONF_TYPE] != TYPE_SERIAL:
        return None
    wanted = Path(str(data[CONF_DEVICE]))
    try:
        wanted_device = wanted.resolve()
    except OSError:
        return None
    for held in held_serial_links(hass):
        if held == str(data[CONF_DEVICE]):
            continue
        try:
            if Path(held).resolve() == wanted_device:
                return held
        except OSError:
            continue
    return None


def yaml_hubs_using(hass: HomeAssistant) -> list[tuple[str, str]]:
    """Serial ports a YAML `modbus:` setup holds, with the hub name."""
    hubs = hass.data.get(YAML_HUBS_STORE) or {}
    found: list[tuple[str, str]] = []
    for name, hub in hubs.items():
        endpoint = getattr(hub, "endpoint", None)
        if isinstance(endpoint, tuple) and len(endpoint) == 2 and endpoint[0] == "serial":
            found.append((str(name), str(endpoint[1])))
    return sorted(found)


def yaml_hub_for(hass: HomeAssistant, data: Mapping[str, Any]) -> str | None:
    """The legacy hub name that already holds this device, under any of its names."""
    if data[CONF_TYPE] != TYPE_SERIAL:
        return None
    device = Path(str(data[CONF_DEVICE]))
    try:
        wanted = device.resolve()
    except OSError:
        wanted = device
    for name, port in yaml_hubs_using(hass):
        if port == str(data[CONF_DEVICE]):
            return name
        try:
            if Path(port).resolve() == wanted:
                return name
        except OSError:
            continue
    return None


async def async_translated_message(
    hass: HomeAssistant,
    key: str,
    placeholders: dict[str, str] | None = None,
) -> str:
    """Resolve one of this integration's exception messages in the HA language."""
    translations = await async_get_translations(
        hass,
        hass.config.language,
        "exceptions",
        [DOMAIN],
    )
    text = translations.get(
        f"component.{DOMAIN}.exceptions.{key}.message",
        key,
    )
    if placeholders:
        return text.format(**placeholders)
    return text
