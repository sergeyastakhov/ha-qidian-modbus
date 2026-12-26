"""Poll the Qidian sensor and publish its State to Home Assistant entities."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from homeassistant.const import CONF_SCAN_INTERVAL
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util
from modbus_connection import ModbusError, ModbusExceptionError
from qidian_modbus_library import QidianSensorDevice, State, WriteVerificationError

from .const import (
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_CONSECUTIVE_FAILURES,
    SETTINGS_MIN_INTERVAL,
)

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)


class QidianCoordinator(DataUpdateCoordinator[State]):
    """Read State on the configured schedule; read Settings at most once a minute."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        device: QidianSensorDevice,
    ) -> None:
        """Create the coordinator for one sensor without touching the bus."""
        interval = int(entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL))
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=entry.title,
            update_interval=timedelta(seconds=interval),
        )
        self.device = device
        self._lock = asyncio.Lock()
        self._last_settings_read: datetime | None = None
        self._failures = 0
        self._unavailable_logged = False
        self.last_error: str | None = None
        self.last_success: datetime | None = None

    async def _async_update_data(self) -> State:
        """Read Settings when due, then read State under the shared lock."""
        async with self._lock:
            settings_error = await self._async_read_settings_if_due()
            try:
                await self.device.async_update_state()
            except ModbusError as err:
                self._failures += 1
                self.last_error = type(err).__name__
                if self._failures < MAX_CONSECUTIVE_FAILURES and self.data is not None:
                    _LOGGER.debug(
                        "%s: poll %s failed, retrying: %s",
                        self.name,
                        self._failures,
                        err,
                    )
                    return self.data
                self._log_unavailable()
                message = f"cannot read {self.name}"
                raise UpdateFailed(message) from err
            self._failures = 0
            if self._unavailable_logged:
                _LOGGER.info("%s: sensor is answering again", self.name)
                self._unavailable_logged = False
            if settings_error is None:
                self.last_error = None
            self.last_success = dt_util.utcnow()
            return self.device.state

    async def _async_read_settings_if_due(self) -> str | None:
        """Read Settings if the first read failed or a minute has elapsed."""
        now = dt_util.utcnow()
        if self._last_settings_read is not None and (
            now - self._last_settings_read < timedelta(seconds=SETTINGS_MIN_INTERVAL)
        ):
            return None
        try:
            await self.device.async_update_settings()
        except ModbusError as err:
            self.last_error = type(err).__name__
            if self._last_settings_read is None:
                message = f"cannot read Settings of {self.name}"
                raise UpdateFailed(message) from err
            _LOGGER.debug("%s: could not read Settings: %s", self.name, err)
            return type(err).__name__
        self._last_settings_read = dt_util.utcnow()
        if self.data is not None:
            self.async_update_listeners()
        return None

    def _log_unavailable(self) -> None:
        """Say the sensor is gone once, not on every failed poll."""
        if not self._unavailable_logged:
            _LOGGER.warning(
                "%s: no answer after %s polls, marking unavailable",
                self.name,
                self._failures,
            )
            self._unavailable_logged = True

    async def async_save(self) -> None:
        """Send one explicit user-area save command under the shared lock."""
        async with self._lock:
            try:
                await self.device.async_save()
            except ModbusError as err:
                self.last_error = type(err).__name__
                raise

    async def async_set_zero_offset(self, value: float) -> None:
        """Write the converted zero offset, then refresh the measured State."""
        async with self._lock:
            try:
                await self.device.settings.async_write_zero_offset(value)
            except ValueError as err:
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="invalid_zero_offset",
                ) from err
            except WriteVerificationError as err:
                self._last_settings_read = dt_util.utcnow()
                self.async_update_listeners()
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="zero_offset_not_stored",
                    translation_placeholders={
                        "requested": str(err.requested),
                        "stored": str(err.stored),
                    },
                ) from err
            except ModbusExceptionError as err:
                self.last_error = type(err).__name__
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="device_rejected",
                ) from err
            except ModbusError as err:
                self.last_error = type(err).__name__
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="no_answer",
                ) from err
            self._last_settings_read = dt_util.utcnow()
            self.async_update_listeners()
        await self.async_refresh()
