"""Common base for entities of one Qidian sensor."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER, MODEL
from .coordinator import QidianCoordinator


class QidianEntity(CoordinatorEntity[QidianCoordinator]):
    """An entity attached to the config entry's single device."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: QidianCoordinator, key: str) -> None:
        """Attach the entity to the entry's device with a stable unique id."""
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            manufacturer=MANUFACTURER,
            model=MODEL,
            name=entry.title,
        )
