# progress.md — Hand-off Report (state as of Dec 1, 2026)

This file documents the current state of the Wearable Air-Mouse project on disk: hardware build, PC environment, firmware, host code, and what remains for the Dec 1–2 demo. Pin numbers, constants, and serial format below match the current files.

---

## 1. Project Overview & Hard Constraints

- **Project:** Wearable dorsal-hand Air-Mouse prototype for a first-year Design Thinking & IDEA Lab (DTIL) college project.
- **Demo deadline:** Wed, Dec 2, 2026 (final touches Tue, Dec 1).
- **Hard design constraints (non-negotiable):**
  - **Wired USB connection** from ESP32 to Windows PC/laptop for power + data — **no battery**, no optical camera, no BLE, no AutoHotkey dependency.
  - **Two-module physical layout:** lightweight dorsal hand mount (Velcro strap) tethered via a single Ethernet cable to a hip-mounted enclosure.
  - **Zero loose jumper wires** — all joints soldered cleanly to perfboard with strain relief.
  - **Removable ESP32** seated in female headers (no direct soldering to ESP32 pins).
  - **Natural ergonomics:** smooth at a relaxed 30°–45° wrist tilt (not forced dead-flat, no big arm swings).

---

## 2. Hardware Build — COMPLETE (all soldered, continuity-checked)

- **ESP32:** 30-pin ESP32 DevKit in female headers on the perfboard (removable).
- **MPU-6050:** mounted flat on the dorsal hand mount over the Ethernet tether at the relaxed 30°–45° wrist posture.
- **Flex sensor:** on the index finger with a `10 kΩ` pull-down on `GPIO 34` (ADC1, input-only).
- **Pause switch:** SPDT slide switch on `GPIO 18` (`INPUT_PULLUP`, `LOW` = paused).
- **Right-click button:** tactile button on `GPIO 23` (`INPUT_PULLUP`, `LOW` = pressed).
- **Ethernet tether:** 6 conductors (`3.3V`, `GND`, `SDA 21`, `SCL 22`, `FLEX 34`, `BTN_R 23`) soldered and strain-relieved (zip ties + light hot glue).
- **Continuity / short check:** passed — no `3.3V`↔`GND` short, full end-to-end continuity.
- **Resolved:** the old breadboard `GPIO 19` left-click button short and all "not yet wired" flex/tether notes are **obsolete** — final build uses flex (`GPIO 34`) for left click.

### Pin map (firmware + host agree)

| Signal | ESP32 pin | Notes |
| --- | --- | --- |
| SDA | `GPIO 21` | I2C data (MPU-6050) |
| SCL | `GPIO 22` | I2C clock (MPU-6050) |
| FLEX | `GPIO 34` | ADC1, 4-sample average, 10 kΩ pull-down |
| PAUSE | `GPIO 18` | `INPUT_PULLUP`, `LOW` = paused |
| BTN_R | `GPIO 23` | `INPUT_PULLUP`, right-click button |
| MPU AD0 | `GND` | Locks I2C address to `0x68` |

---

## 3. PC Environment (Dec 1, 2026)

- **USB-serial driver:** Silicon Labs **CP210x Universal Windows Driver v11.6.0**.
  - Package saved/extracted in `drivers/cp210x/` (`silabser.inf`, `silabser.cat`, `x64/silabser.sys`, plus x86/arm/arm64).
  - Installed with `pnputil /add-driver "drivers\cp210x\silabser.inf" /install` (published as `oem64.inf`) — **ExitCode 0**.
  - ESP32 CP2102 (`USB\VID_10C4&PID_EA60`) now enumerates as **`COM5`** — *Silicon Labs CP210x USB to UART Bridge (COM5)*, Status OK. `COM3`/`COM4` are unrelated Bluetooth links.
- **Python venv:** `.venv` recreated at `C:\Games\nv\airmouse\.venv` on **Python 3.14.10** with **pyserial 3.5**. The old cross-machine `...\Python312` interpreter path is gone.
- **Run command:** `python airmouse.py --port COM5` (run from the activated `.venv`).

---

## 4. Firmware — `airmouse.ino` (125 Hz fixed-rate streamer)

- **Fixed-rate pacing:** `FRAME_US = 8000` (125 Hz) via `micros()`, resync if more than 4× behind.
- **Safe `read16()`:** high byte then low byte; gyro X uses `w[4]` after discarding temperature `w[3]`.
- **I2C recovery:** `Wire.setTimeOut(30)`; after 50 consecutive failures prints `ERR:I2C_READ`, re-inits the MPU, resets the counter.
- **Debounce:** 3 equal samples (~24 ms) on `PAUSE_PIN` (GPIO 18) and `BTN_RIGHT` (GPIO 23).
- **Pause semantics:** `paused = 1` in the last field when `PAUSE_PIN == LOW`.
- **Diagnostics:** `INFO:MPU addr=0x68 WHO_AM_I=0x68` on success; `ERR:NO_MPU` if absent; `ERR:MPU_INIT_FAILED` if init fails.
- **Register config:** `PWR_MGMT_1=0x01`, `SMPLRT_DIV=0x00`, `CONFIG=0x03` (44 Hz DLPF), `GYRO_CONFIG=0x08` (±500 °/s, 65.5 LSB/dps), `ACCEL_CONFIG=0x00` (±2 g, 16384 LSB/g).
- **No external Arduino libraries.**

---

## 5. Host Bridge — `airmouse.py`

### Tracking / cursor
- 200-frame calibration (`CAL_TRIES = 8`); rejects if gyro noise `max(std) > STILL_STD_DPS=3.0 °/s` or `worst_bias > MAX_BIAS_DPS=20.0 °/s`.
- Adaptive still-hand deadzone: `max(DEADZONE_DPS=2.0, min(6.0, 2.5 * max(std)))`.
- Gyro-propagated + accel-anchored gravity: `GRAV_ALPHA = 0.025`; low-pass only when `0.94 < |a| < 1.06` and `w_mag < 25.0`.
- Slow bias tracking: `BIAS_ALPHA = 0.004`, `BIAS_STILL_DPS = 2.5`, `BIAS_STILL_S = 0.5`.
- Smoothing `EMA_ALPHA = 0.45`; `LOOKAHEAD = 2` frames; `MAX_STEP = 300` px/batch; `RESUME_HOLD_S = 0.3` after pause release.
- `sum_dx/sum_dy` are reset each telemetry record.

### Inputs / clicks
- Left click / hold-drag state machine: `IDLE -> PENDING (HOLD_S = 0.18 s) -> DRAGGING`; short press = clean click.
- Left input = `.` test key **or** flex click (`Cfg.use_flex`).
- Right click = `GPIO 23` (`btnR`) **or** `/` test key, with hold.
- Flex: `FLEX_CONFIRM = 2`, `FLEX_MIN_ON = 300` counts (`off = on/2`), estimator `FLEX_R_DIV = 10000`, `FLEX_R_FLAT = 25000`, `FLEX_R_BENT = 100000`.
- On USB loss (>0.5 s without frames) all clicks are released.

### Defaults (`Cfg`)
`gain = 8.0`, `fwd_axis = 1` (Y), `inv_x = False`, `inv_y = False`, `use_flex = False`, `show_flex = False`, `telemetry = False`.

### Hotkeys (global, rising-edge)
- `F5` flex live readout · `F6` flex click on/off · `F7` swap forward axis · `F8` release + 3 s countdown + recalibrate
- `F9` telemetry · `F1`/`F11` invert X · `F2`/`F12` invert Y · `[` / `]` gain · `.` left click/drag (test) · `/` right click/hold (test)

### First-connect hardware checkup (`CHECKUP_S = 5.0`)
- Runs **by default on every launch**, before calibration; `--skip-checkup` bypasses it.
- Listens to the raw serial port for 5 s and reports:
  - count/rate of valid 9-field frames and the last frame,
  - `ERR:NO_MPU` / `ERR:I2C_READ` / `ERR:MPU_INIT_FAILED` / other `ERR`/`INFO` counts,
  - **flex ADC min/max/delta** on `GPIO 34` (zero/all-flat hints if no activity),
  - **right-click (`GPIO 23`)** and **pause (`GPIO 18`)** toggle counts.
- On `ERR:NO_MPU` it prints wiring hints (3V3/GND, SDA=21/SCL=22, AD0→GND, tether continuity, re-flash) and **continues to calibration** instead of exiting; calibration then reports the exact failure and `F8` retries later.

### Formatted hardware/sensor logging (`log_hardware`)
- Immediate lines on state change: `[SWITCH GPIO18]`, `[BTN_R GPIO23]`, `[FLEX GPIO34]`.
- Periodic `[HW]` block every 0.25 s while `--debug` or `-t/--telemetry` is active: switch, right button, flex ADC/resistance/bend/click, raw accel, bias-corrected gyro in °/s, and `om_h/om_v`.
- `--log FILE` mirrors telemetry and `[HW]` lines to file; stdout is forced to UTF-8 so the `Ω`/`°` symbols never crash a piped console.

### Other behavior
- `serial.Serial(timeout=0)`, non-blocking drain, `b"\n"` split, `parse()` requires exactly 9 integers.
- 2.5 s boot wait on connect, then checkup, then calibration (which resets the input buffer).
- Windows pointer acceleration disabled during run unless `--keep-accel`; restored on exit.
- `--dry` uses `DryUser32` to read everything without moving the real cursor.
- On exit prints the tuned settings command line.

---

## 6. Current Demo Status & Next Steps

- **Core deliverable done:** soldered wearable, ESP32 on COM5, working cursor/click/drag, hardware pause, flex click, right-click, and hardware logging/checkup.
- **Remaining (Dec 1):** record backup demo video, rehearse the 2-minute presentation, optionally build the 10-second `backup_drive.py` game showcase.
- **Optional (last):** one hotkey-gated gesture, disabled by default during precision pointing.
- **Demo flow (Dec 2):** desktop pointing → click/drag → `GPIO 18` hardware pause → optional 10 s driving clip.
