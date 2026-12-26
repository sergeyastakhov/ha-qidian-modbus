"""Map the sensor's configured units to Home Assistant sensor metadata."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.const import UnitOfLength, UnitOfMass, UnitOfPressure, UnitOfTemperature
from qidian_modbus_library import MeasurementUnit


@dataclass(frozen=True, slots=True)
class MeasurementDisplay:
    """The unit and device class exposed for one measurement unit code."""

    unit: str | None
    device_class: SensorDeviceClass | None


NO_DISPLAY: Final = MeasurementDisplay(None, None)

_DISPLAYS: Final[dict[MeasurementUnit, MeasurementDisplay]] = {
    MeasurementUnit.MPA: MeasurementDisplay("MPa", None),
    MeasurementUnit.KPA: MeasurementDisplay(UnitOfPressure.KPA, SensorDeviceClass.PRESSURE),
    MeasurementUnit.PA: MeasurementDisplay(UnitOfPressure.PA, SensorDeviceClass.PRESSURE),
    MeasurementUnit.BAR: MeasurementDisplay(UnitOfPressure.BAR, SensorDeviceClass.PRESSURE),
    MeasurementUnit.MBAR: MeasurementDisplay(UnitOfPressure.MBAR, SensorDeviceClass.PRESSURE),
    MeasurementUnit.KGCM2: MeasurementDisplay("kgf/cm²", None),
    MeasurementUnit.PSI: MeasurementDisplay(UnitOfPressure.PSI, SensorDeviceClass.PRESSURE),
    MeasurementUnit.MH2O: MeasurementDisplay("mH₂O", None),
    MeasurementUnit.MMH2O: MeasurementDisplay("mmH₂O", None),
    MeasurementUnit.INH2O: MeasurementDisplay(UnitOfPressure.INH2O, SensorDeviceClass.PRESSURE),
    MeasurementUnit.H2O_UNSPECIFIED: NO_DISPLAY,
    MeasurementUnit.MHG: MeasurementDisplay("mHg", None),
    MeasurementUnit.MMHG: MeasurementDisplay(UnitOfPressure.MMHG, SensorDeviceClass.PRESSURE),
    MeasurementUnit.INHG: MeasurementDisplay(UnitOfPressure.INHG, SensorDeviceClass.PRESSURE),
    MeasurementUnit.ATM: MeasurementDisplay(UnitOfPressure.ATM, SensorDeviceClass.PRESSURE),
    MeasurementUnit.TORR: MeasurementDisplay("Torr", None),
    MeasurementUnit.M: MeasurementDisplay(UnitOfLength.METERS, SensorDeviceClass.DISTANCE),
    MeasurementUnit.CM: MeasurementDisplay(UnitOfLength.CENTIMETERS, SensorDeviceClass.DISTANCE),
    MeasurementUnit.MM: MeasurementDisplay(UnitOfLength.MILLIMETERS, SensorDeviceClass.DISTANCE),
    MeasurementUnit.KG: MeasurementDisplay(UnitOfMass.KILOGRAMS, SensorDeviceClass.WEIGHT),
    MeasurementUnit.CELSIUS: MeasurementDisplay(
        UnitOfTemperature.CELSIUS, SensorDeviceClass.TEMPERATURE
    ),
    MeasurementUnit.PH: MeasurementDisplay(None, SensorDeviceClass.PH),
    MeasurementUnit.FAHRENHEIT: MeasurementDisplay(
        UnitOfTemperature.FAHRENHEIT, SensorDeviceClass.TEMPERATURE
    ),
    MeasurementUnit.EMPTY: NO_DISPLAY,
}


def display_for(unit: MeasurementUnit | None) -> MeasurementDisplay:
    """Return metadata for a configured unit, or an unclassified value for unknown codes."""
    return _DISPLAYS.get(unit, NO_DISPLAY) if unit is not None else NO_DISPLAY
