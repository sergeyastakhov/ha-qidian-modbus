# Qidian Modbus: live check

This checklist covers the Home Assistant layer. Protocol checks on HF-1 are recorded in the
[Qidian Modbus library](https://github.com/sergeyastakhov/qidian-modbus-library/blob/main/docs/qdy30a/RESEARCH-LOG.md).
The Home Assistant integration itself has not yet been checked live.

## Before starting

- The adapter is reachable from the Home Assistant host and wired to the sensor.
- The unit is running at the recorded address (factory 1) with the recorded line settings.
- Record Home Assistant version, integration version, library version, sensor model and
  adapter or gateway.

## Checklist

1. Add **Qidian Modbus** from Settings → Devices & services. Check the serial and TCP forms,
   including defaults 9600 8N1, address 1 and TCP port 502. Try addresses 248 and 255 if the
   unit is configured there; 0 and 256 must be rejected before the bus.
2. Confirm the wizard reads Settings and State and creates one entry only after a plausible
   Qidian response. A silent address, wrong line settings and a non-Qidian response must show
   distinct form errors and keep the entered values.
3. Check **Configure**: the default State period is 15 s; save 60 s and confirm the entry and
   entity IDs remain. Confirm Settings are read on the first update and then with State at
   most once a minute (for a 300 s State period, Settings must not be read between State
   polls).
4. Confirm the measurement sensor shows the value and unit for the unit code in Settings.
   Try a supported pressure unit (for example kPa); for `MPa`, `kgf/cm²`, `mH₂O`, `mmH₂O`,
   `mHg` and `Torr` confirm that no value conversion happens and `device_class` is absent.
5. Enable `value_int` and `value_float` and compare them with `state.value`, `value_int` and
   the last Settings read. Confirm `value_int` has no unit.
6. Set **Zero offset** to a safe small value in the current unit. Confirm one FC06 to `0x000C`,
   one Settings read back and the main sensor updating after the following State refresh.
   Try an out-of-range value (it must be rejected without a write) and, if possible, a
   deliberate readback mismatch. Check that the number shows the confirmed/stored value.
7. Press **Save settings**. Confirm exactly one `0x000F = 0` write, no readback, and a
   persistent notification saying the save command was accepted. Check that changing the
   offset without pressing Save does not send `0x000F`. Confirm that no Reset button, Reset
   form or Reset command exists.
8. Pull or silence the unit. The first two failed State polls keep the last value; the third
   makes entities unavailable. Restore it and confirm values return without reloading.
9. Open **Reconfigure**, switch between TCP and serial if possible, change the address and
   confirm a failed check keeps the old entry. A successful change keeps entry and entity IDs.
10. Download diagnostics while available and while silent. Check versions, scan interval,
    typed values, last error and raw words; the serial path and network host must be
    `**REDACTED**`; no password/token may be present.
11. Save the report under `docs/live-checks/` with date, HA/library versions, model and
    deviations. Do not mark release 0.1.0 released before this report exists.

Known limits for the first check: QDY30A-B and QDW90A are not expected to be available;
their Modbus interfaces have not been tested here. The protocol has no model or firmware
register. QDY30A is one example of a sensor using the protocol, not the only possible one.
