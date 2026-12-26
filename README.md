**English** | [Русский](README.ru.md)

# Qidian Modbus for Home Assistant

Home Assistant integration for Modbus RTU and Modbus TCP **pressure and level sensors** from
the Chinese manufacturer **Anhui Qidian Automation Technology Co., Ltd.**
([qidiansensor.com](https://www.qidiansensor.com)). It uses the published
`qidian-modbus-library` protocol package and Home Assistant's shared `modbus` integration; it
never opens a port or socket itself.

The integration does not detect a model or firmware version; it talks through the documented
Qidian protocol family.

Examples of Qidian sensors reported to use this protocol:

- **QDY30A-HF** — level sensor; the only model used in the live library checks so far.
- **QDY30A-B** — level sensor variant; documented, not live-tested here.
- **QDW90A** — pressure sensor; the same protocol is reported online, not live-tested here.

| QDY30A-HF | QDY30A-B | QDW90A |
|---|---|---|
| <img src="docs/images/qdy30a-hf.png" width="180" alt="Qidian QDY30A-HF level sensor"> | <img src="docs/images/qdy30a-b.png" width="180" alt="Qidian QDY30A-B level sensor"> | <img src="docs/images/qdw90a.png" width="180" alt="Qidian QDW90A pressure sensor"> |

*Example photographs. Only QDY30A-HF has been live-tested at the protocol-library bench;
QDY30A-B and QDW90A have not been connected here.*

## Requirements

- Home Assistant 2026.10.4 or newer
- `qidian-modbus-library==0.1.0`
- A serial adapter on the Home Assistant host or a Modbus TCP gateway
- A Qidian pressure or level sensor; QDY30A-HF is the live-tested example, QDY30A-B and
  QDW90A are not live-tested

The integration uses Home Assistant's shared Modbus connection. Do not configure the same
serial port separately in both this integration and a YAML `modbus:` hub.

## Installation

Install the repository through HACS as a custom repository, or copy
`custom_components/qidian_modbus` into the Home Assistant configuration directory and
restart Home Assistant.

## Configuration

Open **Settings → Devices & services → Add integration → Qidian Modbus**.

Choose **Serial port** or **Modbus TCP**. The serial defaults are **9600 8N1**, address **1**;
the TCP default port is **502**. Addresses **1–255** are accepted as documented by Qidian.
The wizard reads Settings and State before creating an entry and verifies that the address,
unit code and decimal scale look like a Qidian sensor using this protocol. The device has no model or firmware register,
so the check cannot identify the exact model; the device card uses the generic model
`Pressure/Level Sensor`.

After adding the entry, open **Configure** to set the **State poll interval**: a whole number
from **5 to 300 seconds**, default **15**. Settings are read on the first update and then only
during a State update after at least **60 seconds** since the last successful Settings read.
Settings are never polled more often than State; if State is slower than a minute, Settings
follow State. A normal poll interval of 5–60 seconds therefore gives approximately one
Settings read per minute.

The entry can be reconfigured to change the transport or link settings. A successful change
keeps the same config entry and entity IDs. Addresses 248–255 are valid for Qidian here even
though the generic project convention uses 1–247.

## Entities

The main sensor is **Measured value**, based on `device.state.value`. It uses the unit and
`device_class` from the current `settings.unit`, and its `state_class` is `measurement`.
`value_float` is an optional diagnostic sensor with the same unit and class.

The raw diagnostic sensors **Integer value** (`state.value_int`) and **Floating-point value**
(`state.value_float`) are disabled by default. Enable them in the entity registry if you
need the raw register interpretations. Integer value has no unit or device class.

State is polled at the configured interval. A short run of failed polls keeps the last
value; after **three consecutive failures** the entities become unavailable. A successful poll
restores them without reloading the entry, and the shared Modbus connection is never closed
by this integration.

### Units

The primary sensor follows `settings.unit`. No value conversion is done.

| Codes | Meaning | Unit shown | `device_class` |
|---:|---|---|---|
| 1, 2, 3, 4, 6, 9, 12, 13, 14 | pressure | `kPa`, `Pa`, `bar`, `mbar`, `psi`, `inH₂O`, `mmHg`, `inHg`, `atm` | `pressure` |
| 0, 5, 7, 8, 11, 15 | pressure units not accepted by HA `device_class=pressure` | `MPa`, `kgf/cm²`, `mH₂O`, `mmH₂O`, `mHg`, `Torr` | none |
| 16, 17, 18 | length | `m`, `cm`, `mm` | `distance` |
| 19 | mass | `kg` | `weight` |
| 20, 22 | temperature | `°C`, `°F` | `temperature` |
| 21 | pH | none | `ph` |
| 10, 23 | unspecified / empty | none | none |

All codes 0–15 except `H2O_UNSPECIFIED` are physically pressure units, but Home Assistant
does not accept `MPa`, `kgf/cm²`, `mH₂O`, `mmH₂O`, `mHg` or `Torr` in `UnitOfPressure`.
For those six the device keeps its original unit label and `device_class` stays `None`;
the integration does **not** convert the value automatically. Convert or interpret those
values yourself. `H2O_UNSPECIFIED` and `EMPTY` also have no unit and no class.

## Writing settings

The number **Zero offset** writes `settings.async_write_zero_offset()` through the library.
Its value, lower/upper bounds, step and unit come from the current `SettingSpec` and
`settings.unit`, so a changed decimal scale updates the control without a reload. The value
written is the current measurement unit's value: the library rounds it to the configured
step, sends one FC06 to `0x000C`, reads Settings back once and reports a verification error
instead of silently accepting a different value. After a confirmed write the integration
requests an ordinary State refresh so the main sensor reflects the new measurement.

Errors are shown in Home Assistant translations. An invalid value is rejected before the bus;
a write timeout, a Modbus exception and a readback mismatch have distinct messages.

The **Save settings** button sends one explicit `0x000F = 0` save command. It creates a
Home Assistant persistent notification with the translated result (or shows an error and
raises a translated service error). It does not read back, reload the entry or save
implicitly after editing the offset. **Save is never automatic:** without pressing this
button the offset may be lost after the sensor is power-cycled.

There is **no reset command or reset button/form** in version 0.1.0. The integration cannot
write address, baud code, parity, measurement range, unit or decimal places; those settings
can only be changed with another tool. Do not expect changing these registers through a
third-party tool to update the Home Assistant entry automatically.

## Diagnostics and privacy

**Download diagnostics** returns the integration and library versions, connection type and
bus address, State poll interval, last successful update time, last error type, typed State
and Settings (raw and scaled), and raw register words for State and Settings. The serial port
path and network host are replaced with `**REDACTED**`; the bus address, baud rate, parity and
TCP port remain. The report also works when the device is offline, using cached values and
recording the read errors. Typed diagnostic values stay in the device's configured unit.

## Limitations

- **Writing is limited** to the zero offset, Save and the offset's ordinary State refresh.
  Address, baud rate, parity, measurement range, unit and decimal places are read-only.
- **Reset is not implemented** in this version.
- **Only QDY30A-HF was live-verified.** QDY30A-B and QDW90A have not been connected here;
  QDW90A compatibility is based on published reports of the same protocol. The generic
  `Pressure/Level Sensor` model is intentional because the protocol has no model or firmware
  identification register.
- **No automatic unit conversion** is performed for pressure units unsupported by HA's
  `device_class=pressure`. Their `device_class` is `None` and the original label is shown.
- The integration reads State and Settings only through the pinned library.

Device facts and protocol research are kept in the
[Qidian Modbus library repository](https://github.com/sergeyastakhov/qidian-modbus-library):

- [Device facts](https://github.com/sergeyastakhov/qidian-modbus-library/blob/main/docs/qdy30a/DEVICE-FACTS.md)
- [Research log](https://github.com/sergeyastakhov/qidian-modbus-library/blob/main/docs/qdy30a/RESEARCH-LOG.md)
- [Library project](https://github.com/sergeyastakhov/qidian-modbus-library)

The live-check checklist is in [docs/live-check.md](docs/live-check.md). No live Home
Assistant report is committed yet.

## Troubleshooting

- **Connection failed:** verify the bus address, wiring and serial/TCP settings. A serial
  port already held by a YAML `modbus:` hub gets its own error message.
- **Duplicate entry:** a device with the same normalised link and bus address is already
  configured; use that entry or choose another address.
- **Entities unavailable:** check that the sensor answers on the bus and inspect diagnostics'
  `last_update.last_error_type`.
- **A translation key is displayed in a form:** the browser kept an old translation cache
  after an integration update. Hard-refresh the page (not just Home Assistant restart).
- **Unsupported pressure unit:** HA has no `device_class=pressure` for that unit; the value
  remains in the original unit without a class. Convert it yourself.

## Removal

Open **Settings → Devices & services → Qidian Modbus**, open the entry menu and choose
**Delete**. This removes the entry and its entities but does not close the shared Modbus
connection used by other entries.

## Development

On Linux:

```bash
python -m pip install -r requirements_test.txt
ruff format --check .
ruff check .
mypy
python scripts/check_translations.py
python scripts/check_text.py
pytest --cov=custom_components/qidian_modbus --cov-report=term-missing --cov-fail-under=95
```

On Windows the Home Assistant harness needs the workspace shim:

```powershell
$env:PYTHONPATH = "D:\AI\HomeAssistantDev\tools\winshim"
python -m pytest -q -p ha_socket_off
```

Tests use the in-memory backend of `modbus-connection`; no hardware or Home Assistant is
required. CI also runs hassfest and the HACS action.

## Author

Sergey Astakhov — [sergeyastakhov@mail.ru](mailto:sergeyastakhov@mail.ru),
[github.com/sergeyastakhov](https://github.com/sergeyastakhov).

Source and issues: <https://github.com/sergeyastakhov/ha-qidian-modbus>. MIT licensed.
