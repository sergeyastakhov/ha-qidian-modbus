"""Measurement and optional diagnostic sensors for a Qidian QDY30A."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory

from .entity import QidianEntity
from .units import display_for

if TYPE_CHECKING:
    from collections.abc import Callable

    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback
    from homeassistant.helpers.typing import StateType
    from qidian_modbus_library import State

    from . import QidianConfigEntry
    from .coordinator import QidianCoordinator

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class QidianSensorDescription(SensorEntityDescription):
    """A sensor description whose value function reads the library model."""

    value_fn: Callable[[State], StateType]
    uses_measurement_unit: bool = False


SENSORS: tuple[QidianSensorDescription, ...] = (
    QidianSensorDescription(
        key="measurement",
        translation_key="measurement",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda state: state.value,
        uses_measurement_unit=True,
    ),
    QidianSensorDescription(
        key="value_int",
        translation_key="value_int",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda state: state.value_int,
    ),
    QidianSensorDescription(
        key="value_float",
        translation_key="value_float",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda state: state.value_float,
        uses_measurement_unit=True,
    ),
)


async def async_setup_entry(
    _hass: HomeAssistant,
    entry: QidianConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add all sensors of the entry."""
    coordinator = entry.runtime_data
    async_add_entities(QidianSensor(coordinator, description) for description in SENSORS)


class QidianSensor(QidianEntity, SensorEntity):
    """One value of the current Qidian State."""

    entity_description: QidianSensorDescription

    def __init__(
        self,
        coordinator: QidianCoordinator,
        description: QidianSensorDescription,
    ) -> None:
        """Bind the sensor to its description."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def device_class(self) -> SensorDeviceClass | None:
        """Follow the currently configured measurement unit."""
        if not self.entity_description.uses_measurement_unit:
            return None
        return display_for(self.coordinator.device.settings.unit).device_class

    @property
    def native_unit_of_measurement(self) -> str | None:
        """Follow the currently configured measurement unit."""
        if not self.entity_description.uses_measurement_unit:
            return None
        return display_for(self.coordinator.device.settings.unit).unit

    @property
    def native_value(self) -> StateType:
        """Read the value from the coordinator's State snapshot."""
        return self.entity_description.value_fn(self.coordinator.data)
