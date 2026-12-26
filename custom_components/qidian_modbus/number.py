"""The writable zero-point offset of a Qidian sensor."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import EntityCategory

from .entity import QidianEntity
from .units import display_for

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback
    from qidian_modbus_library import SettingSpec

    from . import QidianConfigEntry
    from .coordinator import QidianCoordinator

PARALLEL_UPDATES = 0


def _zero_offset_spec(coordinator: QidianCoordinator) -> SettingSpec:
    """Return the library's description of the zero-point offset."""
    for spec in coordinator.device.settings.setting_specs():
        if spec.name == "zero_offset":
            return spec
    raise KeyError("zero_offset")  # pragma: no cover - part of the library contract


async def async_setup_entry(
    _hass: HomeAssistant,
    entry: QidianConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add the zero-point offset number."""
    async_add_entities([QidianZeroOffsetNumber(entry.runtime_data)])


class QidianZeroOffsetNumber(QidianEntity, NumberEntity):
    """Edit the zero-point offset with bounds supplied by the library."""

    _attr_translation_key = "zero_offset"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator: QidianCoordinator) -> None:
        """Attach the number to the entry's device."""
        super().__init__(coordinator, "zero_offset")

    @property
    def available(self) -> bool:
        """Hide the control until the scale and its bounds are known."""
        if not super().available:
            return False
        spec = _zero_offset_spec(self.coordinator)
        return (
            spec.minimum is not None
            and spec.maximum is not None
            and spec.step is not None
            and self.coordinator.device.settings.zero_offset is not None
        )

    @property
    def native_value(self) -> float | None:
        """Return the value confirmed by the library."""
        return self.coordinator.device.settings.zero_offset

    @property
    def native_min_value(self) -> float:
        """Return the lower bound from the current SettingSpec."""
        minimum = _zero_offset_spec(self.coordinator).minimum
        return 0.0 if minimum is None else minimum

    @property
    def native_max_value(self) -> float:
        """Return the upper bound from the current SettingSpec."""
        maximum = _zero_offset_spec(self.coordinator).maximum
        return 0.0 if maximum is None else maximum

    @property
    def native_step(self) -> float:
        """Return the step from the current SettingSpec."""
        step = _zero_offset_spec(self.coordinator).step
        return 0.0 if step is None else step

    @property
    def native_unit_of_measurement(self) -> str | None:
        """Return the same display unit as the main measurement sensor."""
        return display_for(self.coordinator.device.settings.unit).unit

    async def async_set_native_value(self, value: float) -> None:
        """Ask the coordinator to write and verify the new offset."""
        await self.coordinator.async_set_zero_offset(value)
