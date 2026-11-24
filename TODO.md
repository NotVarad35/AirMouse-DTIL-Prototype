# Wearable Air-Mouse — Execution Checklist

**Core Standards (No Compromise):**
- Zero loose jumper wires in final assembly (all joints soldered cleanly to perfboard with strain relief)
- 100% deterministic cursor, click, gesture, and hardware-pause behavior
- Minimum possible footprint on the dorsal hand mount and hip enclosure

---

## Completed (`[x]`)

- [x] Firmware byte-shift & pause bug fixes — `airmouse.ino` refactored into fixed-rate 125 Hz (`FRAME_US = 8000`) raw 6-axis + GPIO/ADC streamer with `read16()` safe byte ordering, explicit temperature-byte discard (`w[3]`), `WHO_AM_I` diagnostic check, 30 ms I2C timeout + auto-recovery, 3-sample debounce on `PAUSE_PIN` (GPIO 18) and `BTN_RIGHT` (GPIO 23), and `paused = 1` output when `PAUSE_PIN == LOW`
- [x] Host gravity-compensated tracking + lookahead + click-freeze state machine — `airmouse.py` upgraded with 200-frame calibration + stillness noise check (`STILL_STD_DPS = 1.5`), gyro-propagated + accelerometer-anchored gravity vector (`GRAV_ALPHA = 0.015`) for 30°–45° wrist-tilt compensation, slow still-bias tracking (`BIAS_ALPHA = 0.004`), temporary Windows pointer acceleration disable/restore (`SystemParametersInfoW`), 3-frame lookahead click-nudge suppression (`LOOKAHEAD = 3`), `IDLE -> PENDING (180 ms) -> DRAGGING` left-click/drag state machine, flex sensor hysteresis + `FLEX_CONFIRM = 2` frames (`F5` live readout, `F6` toggle), hotkeys (`F7` swap forward axis, `F8` recalibrate, `F11`/`F12` invert X/Y, `[`/`]` gain, `.`/`/` test clicks), and live telemetry logging (`--telemetry` / `F9` if present in current `airmouse.py` — verified against disk)
- [x] Live hotkeys — `F5` (flex live), `F6` (flex click ON/OFF), `F7` (swap forward axis), `F8` (recalibrate), `F11`/`F12` (invert X/Y), `[`/`]` (gain), `.`/`/` (test clicks) all working globally on Windows
- [x] Reference benchmark — `compare.md` with repo table (20 entries), per-topic findings (12 topics), libraries verdict, THE ANSWER, and broken repos list; `snippets.csv` with 49 verbatim code snippets across all 19 required topics

---

## Immediate Next Steps — Software Verification & Tuning (`[ ]`)

- [ ] **Flash latest `airmouse.ino` (if not already flashed)** and run `airmouse.py --telemetry` with hand resting completely still on desk at 30°–45° tilt until calibration achieves `noise < 1.5 deg/s` and `accel magnitude ~ 0.95–1.05 g`.
- [ ] **Dial in final `fwd_axis` (`F7`), `inv_x` (`F11`), `inv_y` (`F12`), and `gain` (`[`/`]`)** and save winning values as defaults in `Cfg`.
- [ ] **Record short test clip + terminal telemetry logs** to verify zero diagonal bleed and clean `.` click/drag + `/` right-click + `GPIO 18` pause.

---

## Hardware Assembly & Soldering (`[ ]`)

- [ ] **Wire Flex Sensor + 10kΩ pull-down voltage divider** to `GPIO 34` (`3.3V` and `GND`), read straight vs. bent ADC values via `F5`, and enable `F6`.
- [ ] **Route 6-conductor CAT5e/CAT6 Ethernet tether** (`3.3V`, `GND`, `SDA 21`, `SCL 22`, `FLEX 34`, `BTN_R 23`) between dorsal hand mount and hip enclosure.
- [ ] **Solder components cleanly onto perfboard** with strain relief, verify continuity with multimeter, and mount into Velcro hand strap + hip enclosure.
- [ ] Run multimeter continuity & short-circuit check across `3V3`, `GND`, `SDA`, `SCL`, and GPIO pins before final assembly.

---

## On Hold / Future Demo Bonus (`[ ]` — Hold until game files & friend's PC are ready)

- [ ] Test optional driving demo in Cyberpunk 2077 / Forza Horizon 6 on friend's PC (or build lightweight standalone `backup_drive.py` mapping horizontal wrist tilt to `A`/`D` steering keys as a safe presentation fallback).
- [ ] Once core mouse tracking and hardware soldering are finished, download game files and test on friend's PC.
- [ ] If game PC unavailable, use `backup_drive.py` steering-key fallback for basic presentation.

---

**Last updated:** Nov 2026 — this checklist reflects the exact current state of the project on disk.