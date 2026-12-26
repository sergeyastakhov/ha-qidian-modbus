"""Link helpers and translation lookup."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from homeassistant.const import CONF_DEVICE, CONF_HOST, CONF_PORT

from custom_components.qidian_modbus.const import (
    CONF_BAUDRATE,
    CONF_PARITY,
    CONF_TYPE,
    CONF_UNIT_ID,
    TYPE_SERIAL,
    TYPE_TCP,
)
from custom_components.qidian_modbus.helpers import (
    CONNECTIONS_STORE,
    YAML_HUBS_STORE,
    async_translated_message,
    create_link_label,
    create_modbus_params,
    create_title,
    create_unique_id,
    held_serial_links,
    present_serial_ports,
    same_device_under_another_path,
    serial_port_exists,
    yaml_hub_for,
    yaml_hubs_using,
)


def serial(device: str) -> dict[str, Any]:
    """Form-like data for a serial link."""
    return {
        CONF_TYPE: TYPE_SERIAL,
        CONF_DEVICE: device,
        CONF_BAUDRATE: 9600,
        CONF_PARITY: "N",
        CONF_UNIT_ID: 1,
    }


def test_create_modbus_params_for_serial_and_tcp() -> None:
    """Both transports produce the link objects expected by Home Assistant."""
    par = create_modbus_params(serial("/dev/ttyUSB0"))
    assert par.device == "/dev/ttyUSB0"
    assert par.baudrate == 9600
    assert par.parity == "N"
    assert par.bytesize == 8
    assert par.stopbits == 1

    tcp = create_modbus_params({CONF_TYPE: TYPE_TCP, CONF_HOST: "192.0.2.10", CONF_PORT: 502})
    assert tcp.host == "192.0.2.10"
    assert tcp.port == 502


def test_identity_title_and_label_use_the_link_and_address() -> None:
    """The readable labels and the unique id describe one bus instance."""
    data = serial("/dev/ttyUSB0")
    assert create_link_label(data) == "/dev/ttyUSB0"
    assert create_title(data) == "Pressure/Level Sensor (/dev/ttyUSB0 #1)"
    assert create_unique_id(data) == (f"serial:{Path('/dev/ttyUSB0').resolve()}:9600:N#1")

    tcp = {CONF_TYPE: TYPE_TCP, CONF_HOST: "192.0.2.10", CONF_PORT: 502, CONF_UNIT_ID: 2}
    assert create_link_label(tcp) == "192.0.2.10:502"
    assert create_title(tcp) == "Pressure/Level Sensor (192.0.2.10:502 #2)"
    assert create_unique_id(tcp) == "tcp:192.0.2.10:502#2"


def test_serial_path_falls_back_to_its_text_if_resolution_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An unresolvable path is still usable for identity and display."""

    def _raise(self: Path) -> Path:
        raise OSError("cannot resolve")

    monkeypatch.setattr(Path, "resolve", _raise)
    assert create_unique_id(serial("relative-port")) == "serial:relative-port:9600:N#1"


def test_serial_port_exists_only_checks_serial_paths(tmp_path: Path) -> None:
    """TCP is always present; a missing serial path is not."""
    existing = tmp_path / "ttyUSB0"
    existing.write_text("", encoding="utf-8")
    assert serial_port_exists(serial(str(existing))) is True
    assert serial_port_exists(serial(str(tmp_path / "missing"))) is False
    assert serial_port_exists({CONF_TYPE: TYPE_TCP}) is True


def test_present_serial_ports_lists_dev_names(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Both stable symlinks and kernel serial names are reported."""
    by_pattern = {
        "serial/by-id/*": [Path("/dev/serial/by-id/usb-adapter")],
        "ttyUSB*": [Path("/dev/ttyUSB0")],
        "ttyACM*": [],
        "ttyAMA*": [Path("/dev/ttyAMA0")],
    }

    def _glob(self: Path, pattern: str) -> list[Path]:
        return by_pattern[pattern]

    monkeypatch.setattr(Path, "glob", _glob)
    result = present_serial_ports()
    assert len(result) == 3
    assert any(item.endswith("usb-adapter") for item in result)
    assert "/dev/ttyAMA0" in result
    assert "/dev/ttyUSB0" in result


def test_only_serial_links_are_listed(hass: Any) -> None:
    """Network connections say nothing about a serial port."""
    hass.data[CONNECTIONS_STORE] = {
        ("serial", "/dev/ttyUSB0"): object(),
        ("tcp", "192.0.2.10:502"): object(),
    }
    assert held_serial_links(hass) == ["/dev/ttyUSB0"]


def test_nothing_is_held_without_a_store(hass: Any) -> None:
    """A fresh Home Assistant has no connections."""
    assert held_serial_links(hass) == []
    assert same_device_under_another_path(hass, serial("/dev/ttyUSB0")) is None


def test_the_same_path_is_not_another_path(hass: Any) -> None:
    """The submitted path itself is not a conflicting alias."""
    hass.data[CONNECTIONS_STORE] = {("serial", "/dev/ttyUSB0"): object()}
    assert same_device_under_another_path(hass, serial("/dev/ttyUSB0")) is None


def test_a_symbolic_link_to_the_same_device_is_found(
    hass: Any,
    tmp_path: Path,
) -> None:
    """Two names for one device resolve to the same path."""
    device = tmp_path / "ttyUSB0"
    device.write_text("", encoding="utf-8")
    alias = tmp_path / "usb-adapter-port0"
    try:
        alias.symlink_to(device)
    except OSError, NotImplementedError:
        pytest.skip("this platform does not allow creating symbolic links")
    hass.data[CONNECTIONS_STORE] = {("serial", str(alias)): object()}
    assert same_device_under_another_path(hass, serial(str(device))) == str(alias)


def test_a_network_link_has_no_held_port(hass: Any) -> None:
    """A TCP link cannot collide with a serial one."""
    hass.data[CONNECTIONS_STORE] = {("serial", "/dev/ttyUSB0"): object()}
    assert same_device_under_another_path(hass, {CONF_TYPE: TYPE_TCP}) is None


class FakeHub:
    """Enough of a legacy ModbusHub for the checks."""

    def __init__(self, endpoint: Any) -> None:
        """Remember the endpoint the hub was given."""
        self.endpoint = endpoint


def test_yaml_hubs_are_listed_with_their_names(hass: Any) -> None:
    """A YAML setup holds its port outside the shared registry."""
    hass.data[YAML_HUBS_STORE] = {
        "default": FakeHub(("serial", "/dev/ttyAMA0")),
        "tcp": FakeHub(("tcp", "host", 502)),
        "none": FakeHub(None),
    }
    assert yaml_hubs_using(hass) == [("default", "/dev/ttyAMA0")]


def test_the_hub_holding_the_same_port_is_named(hass: Any) -> None:
    """Exactly the device submitted, held by a hub, is the clearest case."""
    hass.data[YAML_HUBS_STORE] = {"default": FakeHub(("serial", "/dev/ttyAMA0"))}
    assert yaml_hub_for(hass, serial("/dev/ttyAMA0")) == "default"
    assert yaml_hub_for(hass, serial("/dev/ttyAMA4")) is None
    assert yaml_hub_for(hass, {CONF_TYPE: TYPE_TCP}) is None


def test_a_hub_using_a_link_to_the_same_port_is_found(
    hass: Any,
    tmp_path: Path,
) -> None:
    """A link and its target are the same port for the YAML-hub check."""
    device = tmp_path / "ttyAMA0"
    device.write_text("", encoding="utf-8")
    alias = tmp_path / "serial0"
    try:
        alias.symlink_to(device)
    except OSError, NotImplementedError:
        pytest.skip("this platform does not allow creating symbolic links")
    hass.data[YAML_HUBS_STORE] = {"modbus_hub_0": FakeHub(("serial", str(alias)))}
    assert yaml_hub_for(hass, serial(str(device))) == "modbus_hub_0"


async def test_translated_message_formats_placeholders(hass: Any) -> None:
    """Notification text uses the HA language and its stated placeholders."""
    message = await async_translated_message(
        hass,
        "zero_offset_not_stored",
        {"requested": "2.5", "stored": "2.4"},
    )
    assert "2.4" in message
    assert "2.5" in message
