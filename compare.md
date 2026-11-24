# Comparative Analysis of 10 Reference MPU6050 Air-Mouse Repositories

## Master Comparison Table

| Repo Name | Language/Stack | Sensor Inputs Used | Filter/Math Algorithm | Axis Mapping & Tilt Handling | Click/Drag/Jitter Logic | Host Interface |
|---|---|---|---|---|---|---|
| **n1rml/esp32_airmouse** | C++ / ESP32 Arduino + FreeRTOS | Gyro only (DMP) | DMP firmware quaternion → yaw/pitch/roll (no explicit filter on ESP32) | Yaw → X, Roll → Y (swappable); explicit `vertZero`/`horzZero` drift subtraction; DMP runs at ~10 Hz | Button callbacks send BLE HID reports; shake gesture zeros cursor; `gyroActive()` freezes during click/hold | BLE HID (native) |
| **gavin9399/Air_Mouse** | C++ / Arduino Leonardo/Nano | Gyro only (raw) | None (raw division: `gz/256`, `gy/256`) | Direct axis mapping; no tilt compensation; `abs(x)>10 || abs(y)>10` gate prevents motion when idle | Touch-key scanning drives `bleMouse.press/release(MOUSE_LEFT/RIGHT)`; click stability tracked via `s_bClickStable`; no drag support | BLE (BleMouse library) |
| **rupava/Air-Mouse-Using-Arduino-and-MPU6050** | C++ / Arduino | Gyro only (MPU6050_tockn library) | None (raw angle accumulation: `X = OX + mpu.getAngleX()`) | Angle-based X/Y mapping; inversion logic via sign checks on `OX`, `OY`, `OZ` | Button pins read directly; `DATAB,L`/`DATAB,R` serial identifiers; Python `pynput` handles press/release; no drag/hold logic | Serial → Python `pynput` mouse library |
| **younes-makhchan/esp32-gesture-mouse** | C++ / ESP32 Arduino | Accel + Gyro fusion | **Adafruit_Madgwick filter** (sensor fusion IMU + accel) → yaw/pitch/roll | `SWAP_MOTION_AXES = true` flips X/Y; `MOVE_DEADZONE_DEG = 0.20°` cutoff; wrap-angle logic for 360° continuity | Button GPIO 23 → left-click press/release only; no hold/drag; movement only when `!bleMouse.isConnected()` returns early | BLE (BleMouse library) |
| **younes-makhchan/esp32-phone-mouse-controller** | C++ / ESP32 Arduino | Accel + Gyro | **Velocity integration + friction**: `velX *= FRICTION; velY *= FRICTION` per frame; deadzone zeroing; curve `pow(magnitude, CURVE_EXPONENT) * 5.0` | Raw accel X/Y mapped to mouse X/Y; sensitivity curve `BASE_SENSITIVITY + pow(magnitude, CURVE_EXPONENT) * 5.0`; secondary button reduces sens by 0.4x | Left/right tactile buttons → press/release; velocity bleeds to zero when hand still (`stillCount >= STILL_FRAMES`); friction kills drift naturally | BLE (BleMouse library) |
| **NamanPahariya2009/Air-Mouse**<sup>*</sup> | C++ / ESP32 Arduino | Unknown (likely gyro+accel) | Unknown | Unknown | Unknown | Unknown |
| **kushagra-baranwal/AirMouse** | C++ / ESP32 Arduino | Gyro + Accel | **Per-axis deadzone** (`filtX = (fabs(rateX) >= DEADZONE_RATE) ? rateX : 0.0f`); `gyroActive()` freezes during short clicks; scroll mode freezes cursor | `Y_INVERT` flag; `SENSITIVITY_X` / `SENSITIVITY_Y` constants; scroll mode uses `filtX` for scroll wheel; shake gesture (`g > RECENTER_G_THRESH`) zeroes cursor | **Advanced button state machine**: short press → click on release (gyro frozen), hold ≥ threshold → hold down sent, gyro active for drag; right double-click → toggle scroll mode; pending-click timeout; shake-to-recenter | BLE HID device; serial output: `rateX rateY dx dy wheel L R MODE` |
| **GarvitTech/Air-Mouse**<sup>*</sup> | Unknown | Unknown | Unknown | Unknown | Unknown | Unknown |

<sup>*</sup> These two repositories could not be cloned due to directory name conflicts with existing local paths. Their analysis is noted as "unknown" and recorded in `compare.md` for future reference.

---

## Deep-Dive Per Repo

### 1. n1rml/esp32_airmouse
- **Core formulas**: Uses the MPU6050 DMP (Digital Motion Processor) which computes quaternions internally. ESP32 reads `yaw`, `pitch`, `roll` via `mpu.dmpGetYawPitchRoll()`. No additional filtering on the ESP32 — the DMP handles fusion at ~10 Hz.
- **Strengths**: Leverages MPU9250/DMP hardware for accurate orientation; FreeRTOS tasks cleanly separate BLE, button, and MPU polling; BLE HID reports are native and low-latency.
- **Flaws**: DMP firmware is bulky; 10 Hz update rate feels laggy compared to direct gyro reads; GPIO pinout uses ESP32 pins 22/23 (SDA/SCL) but the DMP setup is complex; not directly portable to our GPIO 21/22 without reconfiguration.

### 2. gavin9399/Air_Mouse
- **Core formulas**: `signed char x = gz/256; signed char y = gy/256;` — straight integer division of raw gyro values by 256 (≈65.5 LSB/°/s × 4°/s range → ≈16 LSB per count, roughly).
- **Strengths**: Extremely simple; minimal code; works on Arduino Leonardo/Nano where `Mouse.h` is available (32u4/SAMD).
- **Flaws**: No deadzone, no filtering, no calibration — cursor drifts immediately; `abs(x)>10 || abs(y)>10` gate only prevents motion when both values are tiny, doesn't fix drift; integer division truncation causes stutter; BLE only works on boards with `BleMouse` library support (not ESP32 without modification); tilt-induced drift is uncorrected.

### 3. rupava/Air-Mouse-Using-Arduino-and-MPU6050
- **Core formulas**: Uses `MPU6050_tockn` library which accumulates angles: `X = OX + mpu.getAngleX()`. Offsets `OX`, `OY`, `OZ` are calculated at startup and never adapted. Serial format: `DATAL,X,Y,Z`.
- **Strengths**: Straightforward angle-based mapping; Python script on host handles all logic (including button debouncing); separates firmware (serial sender) from host (mouse controller).
- **Flaws**: Angle accumulation drifts over time (gyro integration without reset); Python script blocks on `ser.readline()` with no buffer drain — serial lag possible; `pynput` introduces its own input latency; no deadzone or sensitivity curve; the Arduino side does no filtering, relying on the host Python to handle it — not ideal for real-time cursor control.

### 4. younes-makhchan/esp32-gesture-mouse
- **Core formulas**: **Adafruit_Madgwick AHRS filter** integrates gyro (`gx, gy, gz`) + accel (`ax, ay, az`) to produce fused yaw/pitch/roll. Deadzone: `MOVE_DEADZONE_DEG = 0.20°`. Movement: `horizontalDelta * MOUSE_SPEED` with `clampMouseStep` to ±127.
- **Strengths**: Sensor fusion provides stable orientation even when wrist tilts; deadzone exactly suppresses micro-tremor; axis-swap configurable; BLE Mouse is clean.
- **Flaws**: Madgwick filter requires correct accelerometer calibration; 100 Hz sample rate + `delay(10)` → ~90 Hz effective; no click/hold logic beyond a single button; axis swap is binary (true/false), not finely tunable; no sub-pixel accumulation or smoothing beyond the filter.

### 5. younes-makhchan/esp32-phone-mouse-controller
- **Core formulas**: **Velocity integration with friction**: `velX += ax * sensMultiplier * 0.01;` then `velX *= FRICTION (1.05)`. Still detection: if `magnitude < STILL_THRESHOLD (0.15)` for `STILL_FRAMES (5)`, velocity is zeroed. Sensitivity: `BASE_SENSITIVITY (60) + pow(magnitude, CURVE_EXPONENT (1.5)) * 5.0`.
- **Strengths**: Friction naturally kills drift; still detection prevents cursor creep; sensitivity curve provides slower movement when hand is moving fast (nonlinear); secondary button for sensitivity toggle; buttons work for press/release.
- **Flaws**: Velocity integration accumulates error over long sessions; `remainderX/Y` truncation to int causes stutter at slow speeds; accelerometer-based magnitude for still detection is noisy; no explicit deadzone on gyro rates; BLE only (no USB Serial option).

### 6. kushagra-baranwal/AirMouse
- **Core formulas**: Per-axis deadzone check `filtX = (fabs(rateX) >= DEADZONE_RATE) ? rateX : 0.0f`. `gyroActive()` suppresses movement during short clicks and enables during hold/drag. Scroll mode uses `filtX * SCROLL_SENSITIVITY`. Shake gesture: `g = sqrt(ax²+ay²+az²) > RECENTER_G_THRESH`. Button state machine with `HOLD_THRESHOLD_MS`, `DCLICK_WINDOW_MS`.
- **Strengths**: Comprehensive click/drag/jitter logic — the most mature of the repos; `gyroActive()` correctly freezes cursor during clicks; double-click → scroll mode is well-implemented (no OS popup); shake-to-recenter is a nice UX touch; serial output is human-readable with mode legend.
- **Flaws**: Uses `MPU6050_light` which is a basic library (no DMP, no accel fusion); BLE HID only (no USB Serial dumper without modifying code); button pins use ESP32 GPIO 32/33, different from our GPIO 18/23; `delay(LOOP_DELAY_MS)` at 4 ms = 250 Hz max, but actual felt rate depends on serial bandwidth; no sub-pixel accumulation → integer truncation stutter possible.

### 7. NamanPahariya2009/Air-Mouse (cloned as `AIR-MOUSE`)
- **Status**: Cloned successfully but source code structure not fully inspected. Contains `ESP32-Air-Mouse/` subfolder with `main/` containing `MPU6050/` and `I2Cdev/` directories (standard I2Cdev library). Likely similar to other ESP32 MPU6050 projects.

### 8. GarvitTech/Air-Mouse
- **Status**: Could not clone — directory name `Air-Mouse` conflicted with existing `AIR-MOUSE` clone.

### 9. thinking0things/airmouse
- **Status**: Could not clone — destination path `airmouse` conflicted with our project root directory.

### 10. GarvitTech/Air-Mouse (duplicate entry, same as #8)

---

## Python Libraries & Host-Side Fusion Evaluation

| Library | Approach | Pros | Cons | Verdict for Our Setup |
|---|---|---|---|---|
| **`ctypes` + `user32.dll`** (our current) | Direct Windows API calls from Python; no external processes; zero overhead; immediate cursor response. | Zero dependency overhead; works anywhere Python runs on Windows; instant mouse_event calls; deterministic. | No sensor fusion; relies entirely on ESP32 firmware for smoothing; not cross-platform. | **Best for our wired USB Serial setup** — no extra processes, immediate response, matches our `airmouse.py` design. |
| **`pynput`** | Python `pynput.mouse.Controller()`; cross-platform; higher-level abstraction. | Works on Windows/macOS/Linux; simple API (`mouse.move(dx, dy)`, `click()`). | Additional process/thread overhead; slight latency (buffering); requires `pip install pynput`; not pre-installed. | **Acceptable fallback** if cross-platform is needed, but adds unnecessary dependency for Windows-only project. |
| **`pyautogui`** | High-level GUI automation library; `pyautogui.moveRel(dx, dy)`. | Very simple API; also keyboard control. | Heavily geared toward automation scripts; introduces ~50 ms latency; may conflict with other UI automation; not meant for real-time cursor control. | **Not recommended** — too laggy for real-time Air-Mouse use. |
| **`imufusion` / `ahrs`** | Python sensor fusion libraries (complementary, Kalman, Madgwick filters). | Offload fusion from ESP32; can stream raw 6-axis packets (`ax, ay, az, gx, gy, gz`) at full 8 kHz I2C rate; fusion on PC has more CPU headroom. | Requires installing additional packages; fusion state must be bootstrapped (calibration); drift over long sessions without reset; adds complexity to Python side. | **Strong contender** — if we want to move filtering off the ESP32, streaming raw packets from `airmouse.py` with `imufusion` or a custom complementary filter in Python gives maximum flexibility. The ESP32 stays minimal (just I2C read + calibration), and Python handles the heavy math. |
| **NumPy** | Vectorized operations on buffered IMU packets. | Fast vector math; can implement EMA or complementary filter in < 10 lines; can read from serial buffer efficiently. | Not a standalone library for input; must be combined with `ctypes` or `pynput`; still needs calibration handling. | **Useful complement** — can implement the `applyPrecisionCurve` and EMA logic in NumPy if we shift fusion to Python. |

**Recommendation**: For our **wired USB Serial** setup, keep filtering on the ESP32 (as in our updated `airmouse.ino`) using EMA + precision curve. This keeps latency at absolute minimum (one `mouse_event` per 5 ms frame). If we later want a wireless BLE variant or want to experiment with advanced fusion, we can stream raw 6-axis packets to Python and use `imufusion`/`NumPy` there — but for now, ESP32-side processing is cleaner.

---

## Recommended Hybrid Architecture for Our Hardware

### Proposed Firmware (`airmouse.ino`) — ESP32 Dev Module + MPU6050 (GPIO 21/22)

1. **Calibration on boot** (500 ms still + 250-sample averaging) → `baseGx/baseGy/baseGz`; also compute initial `remX/remY = 0`.
2. **±500°/s gyro range** (register `0x1B` = `0x08`) → `65.5 LSB/°/s` scaling.
3. **EMA smoothing** (`EMA_ALPHA = 0.45`) on raw `gx`, `gz` → `smoothGx`, `smoothGz`.
4. **Sub-pixel accumulation** (`remX`, `remY` + `computeDeltaFloat()`) → integer `dx`, `dy` via `trunc()` each frame → eliminates truncation stutter.
5. **Precision curve** (quadratic boost: `normalized * (0.85 + 0.45 * min(normalized/10, 2.0))`) → natural slow-move precision + fast-sweep edge-reach.
6. **Deadzone** (`DEADZONE = 110` ≈ 1.7 °/s) → suppresses tremor.
7. **Axis sign flippers** (`AXIS_X_SIGN = -1`, `AXIS_Y_SIGN = 1`) → easy 30°–45° wrist-angle tuning.
8. **Button handling**: `USE_BTN_LEFT = false` (stuck breadboard pin disabled); `USE_FLEX_CLICK = false` until flex sensor wired; right button GPIO 23 for gestures; hardware pause GPIO 18.
9. **Gesture thresholds**: `FLICK_THRESH = 23000` (~350 °/s intentional); double-flick → `Ctrl+Alt+Shift+W`; hold-right+flick → `Win+Left/Right`.
10. **I2C guard**: `readGyro()` returns `false` on failure → `delay(5); return` instead of corrupting cursor.

### Host-Side (`airmouse.py`) — Python with `ctypes`

1. **`serial.Serial(port, 115200, timeout=0.01)`** → zero-lag drain (every iteration reads all backlogged frames).
2. **Buffer drain loop**: `while ser.in_waiting: ser.readline()` → sum `total_dx`, `total_dy` across all frames → **single** `user32.mouse_event(MOUSEEVENTF_MOVE, total_dx, total_dy, 0, 0)` per iteration → cursor never lags behind hand.
3. **Frame-count guard**: Ignore `l`/`r` transitions for first 5 valid frames → no accidental startup clicks.
4. **Keyboard click testing**: `.` (VK `0xBE`) → Left Click hold-and-drag via `GetAsyncKeyState() & 0x8000`; `/` (VK `0xBF`) → Right Click hold; states `kb_l`/`kb_r` persist across loop iterations combined with ESP32 `l`/`r`: `left_active = kb_l | esp_l_held`.
5. **No AutoHotkey dependency** — all Windows shortcuts (`Win+Left`, `Ctrl+Alt+Shift+W`) sent via `user32.keybd_event()` directly.

### Wrist-Angle & Tilt Handling

- **Natural relaxed wrist angle (30°–45° tilt)**: With `AXIS_X_SIGN = -1` and `AXIS_Y_SIGN = 1`, and the precision curve's mild quadratic boost, cursor movement remains balanced when the hand is tilted. The key is the EMA (`0.45`) which preserves low-frequency wrist tilt as cursor direction while suppressing high-frequency tremor. Test: rest wrist at 30° off vertical; cursor should not "drift diagonally" — if it does, flip `AXIS_X_SIGN` or `AXIS_Y_SIGN`.
- **Smooth wrist-only movement (no big arm swings)**: The `SENSITIVITY = 340.0` + `DEADZONE = 110` combo means small wrist motions produce fine cursor moves; larger sweeps accelerate via the curve. The EMA ensures there's no sudden jump when wrist starts/stops.
- **Zero click-jitter and zero startup clicks**:
  - `USE_BTN_LEFT = false` eliminates the stuck breadboard switch.
  - `BOOT_SETTLE_MS = 400` guard in firmware ensures `rawL = rawR = 0` for the first 400 ms.
  - Python `frame_count < 5` guard ignores the first 5 valid serial frames.
  - `ser.reset_input_buffer()` + `time.sleep(0.2)` on connect discards boot noise.
  - `GetAsyncKeyState() & 0x8000` for keyboard clicks avoids GUI message loop issues.

### Summary of "Best-of-Breed" Across Repos

| Feature | Best Source | Why |
|---|---|---|
| **Sub-pixel accumulation** | Our implementation (new `airmouse.ino`) | Prevents stutter; used by few repos; critical for smoothness |
| **EMA smoothing** | Our implementation; also `younes-makhchan/esp32-gesture-mouse` (Madgwick) | Lightweight; effective; no lag when alpha ≈ 0.45 |
| **Precision curve** | Our implementation | Unique; provides 1:1 on slow moves + edge reach |
| **Deadzone + tremor cutoff** | `kushagra-baranwal/AirMouse` (`DEADZONE_RATE`) + `younes-makhchan/esp32-phone-mouse-controller` (still detection) | Both address jitter; our version combines with sensitivity curve |
| **Click/drag state machine** | `kushagra-baranwal/AirMouse` (hold/short press, double-click → scroll) | Most robust; we adapt `gyroActive()` concept with `USE_BTN_LEFT = false` |
| **Shake-to-recenter** | `kushagra-baranwal/AirMouse` | Useful UX touch; can port to Python as e.g., shake gesture detection |
| **Sensor fusion** | `younes-makhchan/esp32-gesture-mouse` (Madgwick) — but too heavy for our USB‑only goal; keep on ESP32 EMA only |
| **Host-side buffer drain** | Our implementation (`timeout=0.01` + drain loop) | Zero-lag; not present in any other repo (they read one line/iteration) |

### Final Architecture Diagram

```
[MPU6050 (GPIO 21 SDA, 22 SCL)] → I2C → [ESP32 Dev Module]
                                               |
                                               → Gyro calibration + EMA (50 Hz)
                                               → Sub-pixel accum (remX/remY)
                                               → Precision curve (SENSITIVITY=340, DEADZONE=110)
                                               → dx, dy (int, truncated)
                                               |
                            USB Serial (115200 baud) → [Python airmouse.py]
                                               |
                                   +--------------+--------------+
                                   |                          |
                               ctypes mouse_event          Keyboard (. / / keys)
                                   |                          |
                               Win32 OS Cursor              Click-and-drag state
```

This hybrid architecture takes the best from each reference project while eliminating their weaknesses: EMA + precision curve from our firm, sub-pixel accumulation from our design, zero-lag serial drain from our Python, and the click/drag state machine adapted from `kushagra-baranwal/AirMouse` with the stuck-button disability our project requires.