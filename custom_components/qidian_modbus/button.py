"""The explicit Save command of a Qidian sensor."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components import persistent_notification
from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.exceptions import HomeAssistantError
from modbus_connection import ModbusError, ModbusExceptionError

from .const import DOMAIN
from .entity import QidianEntity
from .helpers import async_translated_message

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from . import QidianConfigEntry
    from .coordinator import QidianCoordinator

PARALLEL_UPDATES = 0
NOTIFICATION_TITLE = "Qidian Modbus"


async def async_setup_entry(
    _hass: HomeAssistant,
    entry: QidianConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add the Save button."""
    async_add_entities([QidianSaveButton(entry.runtime_data)])


class QidianSaveButton(QidianEntity, ButtonEntity):
    """Save the sensor's user area only when the user presses it."""

    _attr_translation_key = "save_settings"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: QidianCoordinator) -> None:
        """Attach the button to the entry's device."""
        super().__init__(coordinator, "save_settings")

    async def async_press(self) -> None:
        """Send the save command and tell the user what the device answered."""
        try:
            await self.coordinator.async_save()
        except ModbusExceptionError as err:
            await self._notify("device_rejected")
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="device_rejected",
            ) from err
        except ModbusError as err:
            await self._notify("no_answer")
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="no_answer",
            ) from err
        await self._notify("save_accepted")

    async def _notify(self, key: str) -> None:
        """Show one translated result notification for this entry."""
        entry = self.coordinator.config_entry
        persistent_notification.async_create(
            self.hass,
            await async_translated_message(self.hass, key),
            title=NOTIFICATION_TITLE,
            notification_id=f"{DOMAIN}_{entry.entry_id}_save",
        )
