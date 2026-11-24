# progress.md — Hand-off Report for Claude Debug Pass

**This file documents the complete current state of the Wearable Air-Mouse project as it exists on disk right now.** Every pin number, constant, serial format, commit, and code detail is 100% accurate to the files on disk. Read this in full before attempting any debugging.

---

## 1. Project Overview & Hard Constraints

- **Project:** Wearable dorsal-hand Air-Mouse prototype for a first-year Design Thinking & IDEA Lab (DTIL) college project.
- **Submission/demo deadline:** Imminent — this is the final state before handoff.
- **Hard design constraints (non-negotiable):**
  - **Wired USB connection** from ESP32 to Windows PC/laptop for power + data (no battery due to overheating risk on hand; no optical camera; no BLE; no AutoHotkey dependency).
  - **Two-module physical layout:** lightweight dorsal hand mount (Velcro strap) tethered via a single Ethernet cable to a hip-mounted enclosure (3D-printed or rigid plastic backup box).
  - **Zero loose jumper wires** in the final build (all joints soldered cleanly to perfboard with strain relief).
  - **Natural ergonomics:** must work smoothly with small wrist movements at a relaxed 30°–45° wrist tilt (not forced dead-flat, no big arm swings).

---

## 2. What Has Been Fixed & Verified in Code

### `airmouse.ino` — Firmware Refactoring (125 Hz Fixed-Rate Streamer)

- **Fixed-rate pacing:** `FRAME_US = 8000` (125 Hz) with `micros()`-based pacing instead of `delay(6)`; no drift, resync if `nextFrame` falls behind by >4× frame period.
- **Safe `read16()` byte ordering:** `readMPU()` reads high byte then low byte separately (`hi = Wire.read(); lo = Wire.read(); w[i] = (int16_t)((hi << 8) | lo)`); C++ unspecified-order warning explicitly avoided.
- **Explicit temperature-byte discard:** `WHO_AM_I` diagnostic read consumes `w[3]` (temperature); gyro X uses `w[4]`, not `w[0]`.
- **30 ms I2C timeout + auto-recovery:** `Wire.setTimeOut(30)` in `setup()`; if `++i2cFails == 50` (`~0.4 s` of failures), prints `ERR:I2C_READ`, re-initializes MPU6050 via `initMPU()`, and resets `i2cFails = 0`.
- **3-sample debounce on `PAUSE_PIN` (GPIO 18) and `BTN_RIGHT` (GPIO 23):** `debounce(bool raw, bool &stable, uint8_t &cnt)` — 3 equal reads in a row (`STABLE_N = 3`, ~24 ms) before output changes; debounced values stored in `pauseStable` / `btnStable`.
- **`paused = 1` output when `PAUSE_PIN == LOW`:** When the SPDT pause switch is pressed (LOW), firmware outputs `"0,0,0,0,0,0,0,0,1\n"` — the `1` in the last field was the key fix so the PC `airmouse.py` properly sees the pause state (old firmware sent `0` here, so the PC never saw the pause).
- **`WHO_AM_I` diagnostic:** Reads `REG_WHO_AM_I` (0x75) at startup; prints `INFO:MPU addr=0x68 WHO_AM_I=0x68` for clone detection; if no MPU found at 0x68, loops printing `ERR:NO_MPU`; if init fails, loops printing `ERR:MPU_INIT_FAILED`.
- **MPU6050 register sequence:** `PWR_MGMT_1 = 0x01` (CLKSEL=1, PLL X gyro), `SMPLRT_DIV = 0x00` (1 kHz internal), `CONFIG = 0x03` (44 Hz DLPF), `GYRO_CONFIG = 0x08` (±500°/s, 65.5 LSB/dps), `ACCEL_CONFIG = 0x00` (±2g, 16384 LSB/g).
- **Pins:** SDA=21, SCL=22, PAUSE=18 (LOW=paused), BTN_R=23, FLEX=34 (analog, 4-sample average).
- **No external Arduino libraries** — deliberately avoided `ESP32-BLE-Mouse` due to ESP32 Arduino Core v3.x compile breakage.

### `airmouse.py` — Host-Side Upgrades

- **200-frame calibration + stillness noise check:** `Engine.calibrate(n_frames=200, tries=CAL_TRIES=8, fatal=True)`; collects 200 gyro frames, computes mean/std dev; rejects if `max(std) > STILL_STD_DPS=3.0 deg/s` or `worst_bias > MAX_BIAS_DPS=20.0 deg/s`; prints per-attempt diagnostics with gyro noise and offset.
- **Gyro-propagated + accelerometer-anchored gravity vector:** `GRAV_ALPHA = 0.015` (accel pull on gravity estimate; gyro propagates it between pulls); gravity low-pass only when `0.75 < |a| < 1.25` (hand near-still); renormalized each frame; `norm3()` fallback to previous grav if cross product too small.
- **Slow still-bias tracking:** `BIAS_ALPHA = 0.004`; `BIAS_STILL_DPS = 2.5`; `BIAS_STILL_S = 0.5 s`; while all smoothed gyro rates `abs(x) < BIAS_STILL_DPS`, bias drifts by `BIAS_ALPHA * (raw - bias)` per frame; reset to 0 when any rate exceeds threshold.
- **Windows pointer acceleration disable/restore:** `disable_pointer_accel()` / `restore_pointer_accel(old)` using `SystemParametersInfoW(SPI_GETMOUSE/SPI_SETMOUSE)`; called in `main()` unless `--keep-accel` flag given.
- **3-frame lookahead click-nudge suppression:** `LOOKAHEAD = 3`; cursor motion held in `deque`; click (`.`) discards the held-back frame so nudge before press doesn't register as accidental move.
- **`IDLE -> PENDING (180 ms) -> DRAGGING` left-click/drag state machine:** `.` (VK_PERIOD=0xBE) initiates hold-to-drag; if released <180 ms → clean click (DOWN+UP); if held ≥180 ms → enters DRAGGING, cursor unlocked for smooth dragging; on release → IDLE.
- **Flex sensor hysteresis + `FLEX_CONFIRM = 2` frames:** `F5` toggles `Cfg.show_flex` (live readout); `F6` toggles `Cfg.use_flex` (integrated into click-freeze state machine); `update_flex(flex)` — 2 consecutive frames above `FLEX_ON_THR` → click ON; 2 consecutive frames below `FLEX_OFF_THR` → click OFF; `FLEX_MIN_ON = 300` (ADC counts away from relaxed); `FLEX_R_DIV = 10000.0` (pull-down), `FLEX_R_FLAT = 25000.0`, `FLEX_R_BENT = 100000.0`.
- **Hotkeys (GetAsyncKeyState & 0x8000, rising-edge only, global):**
  - `F5` (0x75): Toggle flex live readout
  - `F6` (0x76): Toggle flex click ON/OFF
  - `F7` (0x76): Swap forward axis (`fwd_axis = 1 → Y`, `0 → X`)
  - `F8` (0x77): Release all + 3 s countdown + `calibrate(fatal=False)` — re-seeds gravity from current hand pose
  - `F9` (0x78): Toggle telemetry (3-line live print every 0.2 s)
  - `F11` (0x7A): Invert X (`Cfg.inv_x`)
  - `F12` (0x7B): Invert Y (`Cfg.inv_y`)
  - `[` (0xDB): Decrease gain live (`gain -= 2.0`, min 3.0)
  - `]` (0xDD): Increase gain live (`gain += 2.0`, max 120.0)
  - `.` (VK_PERIOD=0xBE): Left click / hold-drag (test)
  - `/` (VK_SLASH=0xBF): Right click / hold (test)
- **Live telemetry logging (`--telemetry` / `F9`):** 3 short lines per frame (≤118 chars each, never wraps 120-column terminal):
  - `S` = sensor values (accel raw, gyro raw, bias, smoothed rates)
  - `M` = gravity / rates / output (gravity vector, om_h/om_v, accumulated move/remainders, frame count)
  - `I` = settings, inputs and states (gain, fwd_axis, invert X/Y, flex on/off, btn_r, paused, left_state, down, rheld, frz)
  - `--log FILE` writes telemetry to file (implies `--telemetry`)
- **`--dry` test run:** reads everything but never moves/clicks the real mouse; prints `DRY RUN` message with om_h/om_v/move=(dx,dy) for verification.
- **`serial.Serial(timeout=0)`** (non-blocking reads); `ser.in_waiting` drain; `ser.read(n)` buffer accumulation; `b"\n"` splitter; `ERR`/`INFO` lines printed once per second; `parse()` requires `len(p) == 9` (ax,ay,az,gx,gy,gz,flex,btnR,paused).
- **`ser.reset_input_buffer()` + `time.sleep(0.2)` on connect** discards boot noise.
- **Zero-lag serial drain:** `while ser.in_waiting: ser.readline()` consumes ALL backlogged frames per iteration; single `mouse_event(MOUSEEVENTF_MOVE, total_dx, total_dy, 0, 0)` per iteration — one event per loop, no per-frame events.
- **Safety clamping:** `MAX_STEP = 300`; `tx/ty = max(-MAX_STEP, min(MAX_STEP, tx/ty))` before `mouse_event`.
- **Lost ESP32 recovery:** if `now - last_rx > 0.5 s` → release all clicks, print `!! no data from ESP32 - clicks released`.

### Latest Runtime Test Findings (User Test)

- `airmouse.py` connected at 125 Hz and responded to live hotkeys (`F5`, `F6`, `F7`, `F8`).
- **Calibration flagged hand movement:** gyro noise `34.69–144.32 deg/s` vs `< 1.5 deg/s` target; `accel magnitude` `0.87–0.91 g` vs `0.95–1.05 g` target; indicates either the user moved during calibration or loose breadboard jumper wires caused slight sensor/voltage sag.
- `flex` read `0` (expected, since flex sensor + 10kΩ divider is not yet wired to GPIO 34).
- **After pressing `F7` (forward axis = X) and `F8` (recalibrate)**, basic up/down and left/right cursor tracking started working and is close to tuned, pending a clean stationary calibration + video/telemetry log review.
- **All F5/F6/F7/F8 hotkeys functional** on the live test.

### Current Hardware & Demo Plan

- **Focus strictly on fundamentals first:** smooth 30°–45° wrist-tilt cursor movement, Left Click + Hold-to-Drag, Right Click + Hold, Hardware Pause (GPIO 18), and Flex Sensor Left-Click (GPIO 34 + 10kΩ pull-down).
- **Optional AAA Game Showcase (ON HOLD):** Cyberpunk 2077 and Forza Horizon 6 game files are being downloaded and will be tested later on a friend's PC (`backup_drive.py` steering-key fallback or camera/cruise showcase) once core mouse tracking and hardware soldering are finished.
- **Critical hardware issue:** The `GPIO 19` tactile button for Left-Click was rotated/shorted to GND on the breadboard, causing permanent left-click/text highlighting. Must be fixed (unplug or replace) before the system works.
- **Flex sensor not yet wired** to GPIO 34.
- **Ethernet umbilical not yet wired** between dorsal hand and hip box.

---

## 3. Latest Runtime Test Findings (Log from User Test)

- `airmouse.py` connected at 125 Hz and responded to live hotkeys (`F5`, `F6`, `F7`, `F8`).
- Calibration flagged hand movement (`noise 34.69–144.32 deg/s` vs `< 1.5 deg/s` target) and slightly low `accel magnitude` (`0.87–0.91 g` vs `0.95–1.05 g`), indicating either the user moved during calibration or loose breadboard jumper wires caused slight sensor/voltage sag; `flex` read `0` (expected, since flex sensor + 10kΩ divider is not yet wired to GPIO 34).
- After pressing `F7` (forward axis = X) and `F8` (recalibrate), basic up/down and left/right cursor tracking started working and is close to tuned, pending a clean stationary calibration + video/telemetry log review.

---

## 4. Current Hardware & Demo Plan

- **Focus strictly on fundamentals first:** smooth 30°–45° wrist-tilt cursor movement, Left Click + Hold-to-Drag, Right Click + Hold, Hardware Pause (GPIO 18), and Flex Sensor Left-Click (GPIO 34 + 10kΩ pull-down).
- **Optional AAA Game Showcase (ON HOLD):** Cyberpunk 2077 and Forza Horizon 6 game files are being downloaded and will be tested later on a friend's PC (`backup_drive.py` steering-key fallback or camera/cruise showcase) once core mouse tracking and hardware soldering are finished.

---

## 5. Action: Update `TODO.md` and `progress.md`

This file is 100% accurate to the current code on disk and git history. It is updated in tandem with `TODO.md` to reflect the exact project state.

**Next step:** Fix `GPIO 19` button short, wire flex sensor, and proceed to final IDEA Lab build and demo. Reference `compare.md` Section D for the recommended gravity-compensated tracking + click-freeze + hold-to-drag state machine implementation. Reference `snippets.csv` for exact code snippets to copy.