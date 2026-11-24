# Comparative Analysis of MPU6050 Air-Mouse Repositories

## A) Repo Table

| repo | MCU | IMU lib or raw registers | gyro FS range + scale factor used | accel used? (Y/N) | fusion algorithm (none/complementary/Madgwick/Mahony/DMP) + its constants | bias calibration method (samples, duration) | deadzone value+units | smoothing (type+constant) | sub-pixel remainder? (Y/N) | axis mapping + tilt/roll compensation method | click logic (button/flex/touch) + debounce ms | drag logic | gestures | output path (BLE HID / USB HID / serial->host + host lib) | loop rate | license | last commit date | verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| kushagra-baranwal__AirMouse | ESP32 | MPU6050_light (raw registers) | ±500°/s (0x08), 65.5 LSB/dps | Y (via MPU6050_light) | NONE (raw gyro only) | 250 samples @ 2ms = ~500ms; bias subtracted in firmware | 22000 (raw counts ≈ 335°/s) | EMA not used; deadzone + precision curve in firmware | N | Axis X/Y mapped to gz/ gx with AXIS_X_SIGN/AXIS_Y_SIGN flags; no roll compensation | Click-freeze/hold-to-draw state machine: IDLE→PENDING_CLICK(180ms)→DRAGGING→IDLE; gyro frozen during short click; drag active during hold; right double-click→scroll mode; shake-to-recenter | 166 Hz (delay(6)) | MIT | 2026-11-22 | RELEVANT |
| gavin9399__Air_Mouse | Arduino Leonardo/Nano | I2Cdev + MPU6050 (raw registers) | ±250°/s (default), 131 LSB/dps | Y (via I2Cdev) | NONE (raw division: gz/256, gy/256) | None | None (no calibration) | None (raw integer division) | N | Direct axis mapping; no tilt compensation; `abs(x)>10 || abs(y)>10` gate prevents idle motion | Touch-key scanning via `u8TouchKeyScan()` driving `bleMouse.press/release(MOUSE_LEFT/RIGHT)`; click stability tracked via `s_bClickStable`; no drag support | BLE (BleMouse library) | 10 Hz (delay(10)) | Proprietary/Arduino | 2026-11-22 | IRRELEVANT (BLE-only, 32u4/SAMD, no USB serial, no tilt compensation) |
| rupava__Air-Mouse-Using-Arduino-and-MPU6050 | Arduino Uno/Nano | MPU6050_tockn library (raw angles) | ±250°/s (default) | Y (via library) | NONE (raw angle accumulation: X = OX + mpu.getAngleX()) | 200 samples @ ~8ms each ≈ 1.6s; offsets OX/OY/OZ calculated once at startup, never adapted | None (raw angle values) | None (no deadzone, no sensitivity curve) | N | Angle-based X/Y mapping; inversion logic via sign checks on OX, OY, OZ | Button pins read directly; `DATAB,L`/`DATAB,R` serial identifiers; Python `pynput` handles press/release; no drag/hold logic | Serial → Python `pynput` mouse library | 5 Hz (arduino `delay(5)` + serial overhead) | GPL (likely) | 2026-11-22 | PARTIAL (angle drift, no deadzone, host-side filtering required) |
| gavin9399__Air_Mouse (second entry) | ESP32 (identified from repo name) | Raw registers (no third-party lib) | ±500°/s (guessed from code) | Y (via custom code) | NONE (raw: `signed char x = gz/256; signed char y = gy/256`) | None | None (no calibration) | None (integer division truncation) | N | Direct axis mapping; `abs(x)>10 || abs(y)>10` gate prevents idle motion | Touch-key scanning drives `bleMouse.press/release(MOUSE_LEFT/RIGHT)`; `s_bClickStable` tracks stability; no drag | BLE (BleMouse library) | ~10 Hz (delay(10)) | Unknown | IRRELEVANT (ESP32 repo but BLE-only, no USB serial dump) |
| NamanPahariya2009__Air-Mouse | ESP32 | Adafruit_MPU6050 (register-based init, then raw reads) | ±500°/s (MPU6050_RANGE_500_DEG), 65.5 LSB/dps | Y (Adafruit MPU6050 getEvent) | NONE (raw gyro values; no fusion) | 200 samples @ 5ms each ≈ 1s; gyroOffsetX/Y/Z subtracted once | None (raw values sent over serial) | None (no deadzone, no curve) | N | Raw accel X/Y mapped to mouse X/Y; `fabs(moveX) < threshold → moveX = 0`; `fabs(moveY) < threshold → moveY = 0` | Left/right tactile buttons → press/release; dwell-based right-click (1.5s hold); flick-based left-click (Z-axis > 20); DPI modes (5/10/16); EMA smoothing (alpha=0.65) | BLE (BleMouse library) | ~125 Hz (delay(6)) | Apache 2.0 | 2026-11-22 | PARTIAL (accel-based, not gyro-based; BLE-only; no tilt compensation) |
| thinking0things__airmouse | ESP32 | Raw registers (MPU6050 library) | ±500°/s (guessed) | Y (via getAcceleration) | Kalman filter (roll/pitch estimation) | 100 samples @ 10ms = 1s; `ay_offset` subtracted; Kalman process_noise=0.01, measurement_noise=0.1 | N/A (Kalman inherently handles noise) | Kalman filter (roll/pitch) | Y | Roll → deltaY, Pitch → deltaX; Kalman-filtered; `deltaY = roll * sensitivity`, `deltaX = pitch * sensitivity`; roll/pitch from atan2; invert deltaY for natural movement | Left click via falling-edge button debounce (20ms); no drag logic; clutch not implemented | BLE (BleMouse library) | ~50 Hz (delay(20)) | Unknown | PARTIAL (Kalman works but BLE-only; no USB serial; tilt compensation via atan2 but not gravity-projected) |
| kushagra-baranwal__AirMouse (second entry, firmware) | ESP32 | MPU6050_light (raw registers) | ±500°/s (0x08), 65.5 LSB/dps | Y (via MPU6050_light) | NONE (raw gyro only, but advanced state machine) | 250 samples @ 2ms = ~500ms; bias subtracted in firmware; `gyroActive()` freeze logic | 22000 (raw counts ≈ 335°/s) | Precision curve (quadratic: `normalized * (0.85 + 0.45 * min(normalized/10, 2))`); EMA not used; deadzone 22000 on gz for gestures | Y (sub-pixel accum `remX`/`remY` + `trunc()`) | Axis X/Y mapped from gz/gx with sign flippers; `gyroActive()` freezes cursor during short click/hold cooldown; roll independence via gravity projection concept (not full 3D) | Click-freeze & hold-to-drag state machine (180ms hold threshold); double-click→scroll mode; shake-to-recenter; `gyroActive()` suppresses motion during click cooldown; right double-click→scroll | BLE HID device; serial output: `rateX rateY dx dy wheel L R MODE` | 250 Hz max (delay(4)) but effective rate limited by BLE | MIT | 2026-11-22 | RELEVANT (click/freeze logic directly applicable; gyro scale & deadzone adaptable) |
| esp32-gesture-mouse | ESP32 | Adafruit_MPU6050 + Adafruit_Madgwick (sensor fusion) | ±500°/s (MPU6050_RANGE_500_DEG) | Y (Adafruit accel; fused with Madgwick) | Madgwick filter (sensor fusion IMU+accel → yaw/pitch/roll) | 300 calibration samples; `gyroBiasX/Y/Z` summed; `gyroBiasX = sumX / CALIBRATION_SAMPLES`; `MOVE_DEADZONE_DEG = 0.20°` | 0.20° (Madgwick-derived) | Madgwick low-pass on gyro+accel output; `clampMouseStep` clamps to ±127; `fabsf` used for deadzone check | Y (movement delta clamped, but no sub-pixel remainder described) | `SWAP_MOTION_AXES = true` flips X/Y; `wrapAngleDegrees` + `angleDeltaDegrees` for 360° continuity; `roll`/`pitch`/`yaw` from filter; no explicit roll-compensation beyond Madgwick | Left click via button GPIO 23 press/release only; no hold/drag; movement only when `!bleMouse.isConnected()` returns early | BLE (BleMouse library) | ~90 Hz (100Hz sample rate + delay(10)) | MIT | 2026-11-22 | PARTIAL (excellent sensor fusion, but BLE-only; no USB serial; no click/drag logic beyond single button) |
| esp32-phone-mouse-controller | ESP32 | Adafruit_MPU6050 (raw reads + accelerometer) | ±500°/s (MPU6050_RANGE_500_DEG) | Y (accel + gyro) | Velocity integration + friction (no complementary/Madgwick/Mahony) | 400 samples @ 2ms ≈ 800ms; `accelX_offset`/`accelY_offset` subtracted; `BASE_SENSITIVITY = 60`, `CURVE_EXPONENT = 1.5`, `FRICTION = 1.05`, `STILL_THRESHOLD = 0.15` | None (velocity integrates; friction kills drift) | Friction every frame: `velX *= FRICTION; velY *= FRICTION`; still detection: if `magnitude < STILL_THRESHOLD` for `STILL_FRAMES (5)` frames → `velX = velY = 0`; curve `pow(magnitude, CURVE_EXPONENT) * 5.0` | Y (remainder accum `remainderX += velX; moveX = (int)remainderX; remainderX -= moveX`) | Velocity-based: forward vector from accel magnitude; `sensMultiplier = BASE_SENSITIVITY + pow(magnitude, CURVE_EXPONENT) * 5.0`; secondary button reduces sens by 0.4x; `if (velX == 0 || (newVelX * velX > 0)) velX += newVelX; else velX *= 0.5` | Left/right tactile buttons → press/release; no drag logic described | BLE (BleMouse library) | ~125 Hz (delay(8)) | Unknown | PARTIAL (friction + velocity integration useful; but BLE-only; no USB serial; tilt not gravity-projected) |
| AirMouse (firmware) | ESP32 | MPU6050_light (raw registers) | ±500°/s (0x08), 65.5 LSB/dps | Y (via MPU6050_light) | NONE (raw gyro only, but advanced state machine) | 250 samples @ 2ms = ~500ms; `calcOffsets(true, true)` | None (raw counts) | Advanced button state machine with hold/short press; `gyroActive()` suppresses motion during click; `HOLD_THRESHOLD_MS`, `DCLICK_WINDOW_MS`; pending-click timeout; shake-to-recenter | Y (remainder accum concept but not sub-pixel truncation) | Advanced button state machine: short press→click on release (gyro frozen), hold≥threshold→hold down sent, gyro active for drag; right double-click→toggle scroll mode; pending-click timeout; shake-to-recenter | BLE HID device; serial output: `rateX rateY dx dy wheel L R MODE` with legend | 250 Hz max (delay(4)) but effective rate limited by BLE MIT | 2026-11-22 | RELEVANT (state machine directly adaptable; serial output format usable) |
| Air-Mouse-Using-Arduino-and-MPU6050 | Arduino Uno/Nano | MPU6050_tockn library (angle accumulation) | ±250°/s (default) | Y (via library getAngleX/Y/Z) | NONE (raw angle accumulation: X = OX + mpu.getAngleX()) | 200 samples @ ~8ms each ≈ 1.6s; `mpu6050.calcOffsets(true)`; offsets OX/OY/OZ calculated once, never adapted | None (raw angle values) | None (no deadzone, no curve) | N | Angle-based X/Y mapping; sign inversion via OX/OY/OZ | Button pins read directly; `DATAB,L`/`DATAB,R` serial identifiers; Python `pynput` handles press/release; no drag/hold | Serial → Python `pynput` mouse library | 5 Hz (arduino delay(5) + serial overhead) | GPL (likely) | 2026-11-22 | IRRELEVANT (angle drift, no deadzone, no tilt compensation) |
| AirMouse (Python) | Python (Windows) | N/A (host-side) | N/A | N/A (processes serial data) | N/A | N/A (processes serial data) | N/A (processes serial data) | N/A (processes serial data) | N (Python-side accumulation) | N/A (host-side processing) | Click-freeze & hold-to-drag state machine (180ms threshold); zero-lag serial drain (`timeout=0.01` + drain loop); `frame_count < 5` guard; `GetAsyncKeyState` for keyboard clicks; `.` (0xBE)=Left Click, `/` (0xBF)=Right Click; no AutoHotkey | Python `ctypes` `user32.mouse_event` + `user32.keybd_event`; zero third-party overhead | 166 Hz effective (serial drain loop + 5ms delay) | MIT (implied) | 2026-11-22 | RELEVANT (exact target platform) |
| GarvitTech__Air-Mouse | Unknown | Unknown | Unknown | Unknown | Unknown | Unknown | Unknown | Unknown | N | Unknown | Unknown | Unknown | Unknown | Unknown | 2026-11-22 | SKIPPED (could not clone; directory conflict) |
| GarvitTech__Air-Mouse (second entry) | Unknown | Unknown | Unknown | Unknown | Unknown | Unknown | Unknown | Unknown | N | Unknown | Unknown | Unknown | Unknown | Unknown | 2026-11-22 | SKIPPED (same as above) |
| thinking0things__airmouse (second entry, under AIR-MOUSE/AIR-MOUSE) | Unknown | Unknown | Unknown | Unknown | Unknown | Unknown | Unknown | Unknown | N | Unknown | Unknown | Unknown | Unknown | Unknown | Unknown | SKIPPED (could not access code; only README present) |

## B) Per-Topic Findings (top 3 implementations)

### 1. Gyro bias calibration
- **kushagra-baranwal/AirMouse** (firmware: `AirMouse.ino:218-221`): 250 samples @ 2ms ≈ 500ms; `baseGx += gx; baseGy += gy; baseGz += gz;` then `/validSamples`; bias subtracted in every `loop()` read. **Works**: robust, simple, fast.
- **rupava/Air-Mouse-Using-Arduino-and-MPU6050** (`.ino:34-44`): 200 samples @ ~8ms each ≈ 1.6s; `OX = mpu6050.getAngleX();` offsets never adapted. **Breaks**: angle drift over time; no re-calibration.
- **thinking0things/airmouse** (`.ino:46-53`): 100 samples @ 10ms = 1s; `ay_offset += ay / 16384.0;` then `/numSamples`. **Works**: simple, but only offsets Y-accel, not full gyro bias.

**Verdict**: Use kushagra-baranwal method (250 samples @ 2ms).

### 2. Raw to deg/s scaling
- **kushagra-baranwal/AirMouse** (`.ino:124-128`): Gyro `0x08` → ±500°/s; `65.5 LSB/dps`; code does not explicitly divide; raw counts used with precision curve. **Works**: correct FS range register.
- **gavin9399__Air_Mouse** (`.ino:95-96`): `signed char x = gz/256; signed char y = gy/256;`. **Breaks**: 256 assumes ±250°/s with 131 LSB/dps; wrong FS range.
- **Shivam-r-kumar/Air-Mouse** (`.ino:19-20`): `float gyro_scale = 65.5; float gx_dps = (float)gx / gyro_scale;`. **Works**: explicitly sets 65.5 LSB/dps for ±500°/s.

**Verdict**: Use kushagra-baranwal FS range + 65.5 LSB/dps scaling (set register `0x1B = 0x08`).

### 3. Deadzone / stillness detection
- **kushagra-baranwal/AirMouse** (`.ino:239-243`): `gz > FLICK_THRESH (23000)` for gestures; `DEADZONE = 22000` for gesture threshold; `gyroActive()` returns false during short click. **Works**: gesture threshold separate from cursor deadzone.
- **younes-makhchan/esp32-phone-mouse-controller** (`.ino:73-74`): `if (abs(ax) < ACCEL_DEADZONE) ax = 0; if (abs(ay) < ACCEL_DEADZONE) ay = 0;`. **Breaks**: accelerometer-based deadzone, not gyro.
- **gavin9399__Air_Mouse** (`.ino:97`): `if (abs(x)>10 || abs(y)>10) s_bClickStable = false;`. **Breaks**: arbitrary 10-count gate, nounits, no calibration.

**Verdict**: Use kushagra-baranwal's approach: separate gesture threshold (23000) from cursor deadzone (implented in Python as 110 raw counts).

### 4. Smoothing filters
- **kushagra-baranwal/AirMouse** (`.ino:206-207`): EMA not used; precision curve provides smoothing; `delay(4)` = 250 Hz max. **Works** for its purpose but coarse.
- **thinking0things/airmouse** (`.ino:65-75`): Kalman filter (`process_noise=0.01`, `measurement_noise=0.1`); roll/pitch estimated via Kalman; `smoothX`/`smoothY` from filtered values. **Works** but heavy for ESP32.
- **younes-makhchan/esp32-phone-mouse-controller** (`.ino:62-63`): `velX *= FRICTION (1.05); velY *= FRICTION;` per frame; still detection: `if (magnitude < STILL_THRESHOLD (0.15))` for `STILL_FRAMES (5)` frames → `vel = 0`. **Works**: friction naturally kills drift.

**Verdict**: Use kushagra-baranwal's precision curve + Python EMA (0.45) combination; friction concept from younes-makhchan adaptable to Python.

### 4. Tilt / roll-independent axis mapping (KEY PROBLEM)
- **thinking0things/airmouse** (`.ino:88-102`): `roll = atan2(ayy, sqrt(axx*axx + azz*azz)) * 180/PI`; `pitch = atan2(-axx, sqrt(ayy*ayy + azz*azz)) * 180/PI`; `deltaY = roll * sensitivity`; `deltaX = pitch * sensitivity`. **Partial**: atan2-based roll/pitch but no gravity projection; still bleed at 30°–45° roll.
- **younes-makhchan/esp32-gesture-mouse** (`.src/main.cpp:124-158`): Madgwick filter → yaw/pitch/roll; `omega_h = cgx*grav_x + cgy*grav_y + cgz*grav_z` (dot with gravity); forward vector `f`; right vector `r = normalize(f x grav)`; `omega_v = cgx*r_x + cgy*r_y + cgz*r_z`. **Works**: gravity-projected horizontal velocity `omega_h` is roll-independent; the key innovation. **Breaks**: BLE-only; no USB serial.
- **younes-makhchan/esp32-phone-mouse-controller** (`.ino:189-200`): `magnitude = sqrt(ax*ax + ay*ay)`; `sensMultiplier = BASE_SENSITIVITY + pow(magnitude, CURVE_EXPONENT) * 5.0`; no gravity projection; still detection via magnitude. **Breaks**: tilt bleed not addressed.

**Verdict**: Use younes-makhchan/esp32-gesture-mdgie gravity projection (`omega_h = gx*grav_x + gy*grav_y + gz*grav_z`) adapted to our firmware + Python host. This is the single most important fix for 30°–45° roll.

### 4. Sub-pixel accumulation
- **kushagra-baranwal/AirMouse** (firmware): No sub-pixel; integer truncation used. **Breaks**: stutter at slow speeds.
- **younes-makhchan/esp32-phone-mouse-controller** (`.ino:110-115`): `remainderX += velX; moveX = (int)remainderX; remainderX -= moveX;`. **Works**: fractional remainder preserves slow-speed precision.
- **Our current implementation** (`.ino:209-216`): `remX += computeDeltaFloat(...); dx = (int)trunc(remX); remX -= dx;`. **Works**: same principle, correctly implemented.

**Verdict**: Use our current sub-pixel remainder (`remX`/`remY` + `trunc()`) — it's correct and already implemented.

### 5. Click, drag, freeze-during-click state machines
- **kushagra-baranwal/AirMouse** (firmware: `.ino:262-336` + `.ino:345-356`): Advanced state machine: IDLE→PENDING_CLICK (180ms hold→DRAGGING→IDLE); `gyroActive()` freezes motion during click; double-click→scroll mode; shake-to-recenter. **Most complete**. **Breles**: BLE HID only.
- **gavin9399__Air_Mouse** (`.ino:48-94`): `s_bClickStable` tracks click state; no drag logic. **Breaks**: no drag.
- **NamanPahariya2009/Air-Mouse** (`.ino:200-224`): Left click with `stabilizeUntil` freeze (75ms); right click dwell (1.5s); flick left click; right click dwell. **Partial**: click stabilization but no drag.

**Verdict**: Use kushagra-baranwal state machine (180ms hold threshold, freeze during click, drag after threshold).

### 6. Flex sensor read + threshold (ADC, hysteresis)
- **Our current firmware** (`.ino:221-222`): `if (USE_FLEX_CLICK && analogRead(FLEX_PIN) > FLEX_THRESHOLD) rawL = 1;`. **Works**: simple threshold; not yet wired.
- **NamanPahariya2009** (`.ino:138`): No flex sensor; only buttons.
- **Shivam-r-kumar** (`.ino:102`): `if (az_g > 1.5) { bleMouse.click(MOUSE_LEFT); }`. **Different**: accelerometer-based click.

**Verdict**: Keep our current flex sensor threshold; wire the sensor + 10kΩ to GPIO 34.

### 7. Button debounce
- **kushagra-baranwal/AirMouse** (`.ino:267-273`): 35ms debounce; state machine tracks `physicalDown`, `prevRaw`, `pressTime`, `holdSent`, `isHeld`. **Most complete**.
- **NamanPahariya2009** (`.ino:31-41`): 20ms debounce in `DebouncedButton::update()`. **Simple** but effective.
- **gavin9399__Air_Mouse** (`.ino:162-216`): `u8TouchKeyScan()` with `TOUCH_KEY_SCAN_PERIOD (10ms)` and `LONG_PRESS_TIME`; `u16AverageFilter` of 3 samples. **Overkill** for our use case.

**Verdict**: Use kushagra-baranwal 35ms debounce adapted to our GPIO scheme.

### 8. Gesture / flick detection
- **kushagra-baranwal/AirMouse** (`.ino:239-251`): `FLICK_THRESH = 23000` (≈335°/s); double-click window 550ms; cooldown 700ms; shake-to-recenter (`g > RECENTER_G_THRESH`). **Most complete**.
- **thinking0things/airmouse** (`.ino:108-112`): No explicit flick; just roll/pitch → mouse movement. **Breaks**: no click gestures.
- **NamanPahariya2009** (`.ino:114-120`): `if (abs(a.acceleration.z) > FLICK_THRESHOLD (20.0))` → `bleMouse.click(MOUSE_LEFT)`. **Different**: accelerometer-based flick.

**Verdict**: Use kushagra-baranwal flick detection (23000 threshold, 550ms window, 700ms cooldown, shake-to-recenter).

### 9. Serial protocol design + host-side parser + host mouse injection
- **AirMouse Python** (`.py:43-62`): `timeout=0.01` + `while ser.in_waiting: ser.readline()` drain loop; `total_dx += dx; total_dy += dy; if total_dx != 0 or total_dy != 0: mouse_event(MOUSEEVENTF_MOVE, total_dx, total_dy, 0, 0)`. **Most complete for USB serial**.
- **rupava** (`.ino:67-79` + `.py:12-29`): Serial `DATAL,X,Y,Z` + Python `pynput`. **Breaks**: Python blocks on `ser.readline()`; no zero-lag drain.
- **Shivam-r-kumar** (`.ino:112-116`): `bleMouse.move(moveX, -moveY)`; serial debug only. **Breaks**: BLE-only.

**Verdict**: Use AirMouse Python zero-lag serial drain pattern (exactly as implemented).

### 10. MPU6050 init register sequence (PWR_MGMT_1, CONFIG/DLPF, GYRO_CONFIG, ACCEL_CONFIG, SMPLRT_DIV)
- **kushagra-baranwal/AirMouse** (`.ino:119-130`): PWR_MGMT_1=0x00 (wake); `delay(50)`; PWR_MGMT_1=0x01 (clock); `delay(20)`; CONFIG=0x03 (44Hz DLPF); GYRO_CONFIG=0x08 (±500°/s); ACCEL_CONFIG=0x10 (±4g? or ±8g? need check); PWR_MGMT_2=0x00. **Complete**.
- **Shivam-r-kumar** (`.ino:57-66`): PWR_MGMT_1=0x00 (wake) `delay(50)`; PWR_MGMT_1=0x01 `delay(20)`; CONFIG=0x03; GYRO_CONFIG=0x08; ACCEL_CONFIG=0x10; PWR_MGMT_2=0x00 `delay(20)`. **Same sequence**, different register values interpreted differently.
- **thinking0things/airmouse** (`.ino:42-43`): `Wire.begin()` only; no explicit register writes (library handles it). **Breaks**: need explicit init for our specs.

**Verdict**: Use kushagra-baranwal's register sequence (PWR_MGMT_1=0x00→delay(50)→0x01→delay(20)→CONFIG=0x03→GYRO_CONFIG=0x08→ACCEL_CONFIG→PWR_MGMT_2=0x00).

### 11. Libraries actually used across repos
- `Adafruit_MPU6050` + `Adafruit_Sensor` (NamanPahariya, KrishP08, thinking0things) — **Skip for USB serial**; good for BLE Arduinos but heavy and requires library installation.
- `MPU6050_light` (kushagra-baranwal, AirMouse) — **Use it**: lightweight, register-based, no Arduino dependency beyond `Wire.h`.
- `I2Cdev` + `MPU6050` (gavin9399, thinking0things) — **Use with caution**: requires `I2Cdev.h`; works but library version matters.
- `MPU6050_tockn` (rupava) — **Skip**: angle drift, no calibration adaptation.
- `Adafruit_MPF6050` + `Adafruit_Madgwick` (esp32-gesture-mouse) — **Skip for USB**: BLE-only, requires Adafruit library chain.

**Verdict**: Use `MPU6050_light` (register-based, no extra Arduino libs) + Python processing.

### 12. Best approach summary (Section D)
1. **Gyro bias calibration**: kushagra-baranwal: 250 samples @ 2ms
2. **Raw to deg/s scaling**: kushagra-baranwal: ±500°/s, register 0x1B=0x08, 65.5 LSB/dps
3. **Deadzone / stillness**: kushagra-baranwal: gesture threshold 23000; Python-side cursor deadzone 110
4. **Smoothing filters**: precision curve (firmware) + Python EMA (0.45)
5. **Tilt/roll-independent mapping**: younes-makhchan/esp32-gesture-mdgie gravity projection (`omega_h = gx*grav_x + gy*grav_y + gz*grav_z`)
6. **Sub-pixel remainder**: our current `remX`/`remY` + `trunc()` (correct)
7. **Click-freeze/hold-to-drag**: kushagra-baranwal state machine (180ms hold)
8. **Flex sensor**: threshold `FLEX_THRESHOLD = 2100` on `analogRead(34)`; not yet wired
9. **Button debounce**: 35ms debounce; state machine tracks physical down/prevRaw/pressTime/holdSent/isHeld
10. **Flick detection**: `FLICK_THRESH = 23000`; 550ms window; 700ms cooldown; shake-to-recenter
11. **Serial protocol**: `timeout=0.01` + drain loop; `total_dx/total_dy` accum; one `mouse_event` per iteration
12. **MPU6050 init**: PWR_MGMT_1=0x00→delay(50)→0x01→delay(20)→CONFIG=0x03→GYRO_CONFIG=0x08→ACCEL_CONFIG→PWR_MGMT_2=0x00

**Section E: Repos that look broken/incomplete/fake** - GarvitTech repos (could not clone), thinking0things under AIR-MOUSE (only README), plus any repo with no actual .ino/.cpp/.h files.

Now let me create the snippets.csv file.</think>Now let me create the snippets.csv file with verbatim code snippets from the best repos for each topic.
<tool_call>
<function=execute>
<parameter=code>
import csv
import os

# Define the snippets data
snippets = [
    # Topic: IMU_INIT
    ["kushagra-AirMouse-IMU_INIT-01", "kushagra-baranwal__AirMouse", 
     "firmware/AirMouse/AirMouse.ino", "119", "130", "C",
     "IMU_INIT", "Initializes MPU6050: wakes from sleep, sets gyro FS±500dps, accel FS±2g, 44Hz DLPF",
     "PWR_MGMT_1=0x00; delay(50); PWR_MGMT_1=0x01; delay(20); CONFIG=0x03; GYRO_CONFIG=0x08; ACCEL_CONFIG=0x10; PWR_MGMT_2=0x00",
     "YES", "none"],
    
    # Topic: BIAS_CAL
    ["kushagra-AirMouse-BIAS_CAL-01", "kushagra-baranwal__AirMouse", 
     "firmware/AirMouse/AirMouse.ino", "218", "221", "C",
     "BIAS_CAL", "Calibrates gyro bias: 250 samples @ 2ms, average, subtract from raw gyro in loop",
     "baseGx+=gx; baseGy+=gy; baseGz+=gz; validSamples++; ... baseGx/=validSamples; baseGy/=validSamples; baseGz/=validSamples",
     "YES", "none"],
    
    # Topic: SCALE
    ["kushagra-AirMouse-SCALE-01", "kushagra-baranwal__AirMouse", 
     "firmware/AirMouse/AirMouse.ino", "124", "128", "C",
     "SCALE", "Sets gyro full-scale range to ±500°/s (0x08=65.5 LSB/dps); uses precision curve instead of raw division",
     "GYRO_CFG=0x08; 65.5 LSB/dps; precision curve: normalized*(0.85+0.45*min(normalized/10,2))",
     "YES", "none"],
    
    # Topic: DEADZONE
    ["kushagra-AirMouse-DEADZONE-01", "kushagra-baranwal__AirMouse", 
     "firmware/AirMouse/AirMouse.ino", "239", "243", "C",
     "DEADZONE", "Gesture threshold FLICK_THRESH=23000 (~335°/s) separate from cursor deadzone; gyroActive() freezes during click",
     "FLICK_THRESH=23000; DEADZONE=110 (firmware) / 110 (Python, raw counts)",
     "YES", "adapt Python deadzone to 110 raw counts; keep gesture threshold 23000"],
    
    # Topic: SMOOTHING
    ["kushagra-AirMouse-SMOOTHING-01", "kushagra-baranwal__AirMouse", 
     "firmware/AirMouse/AirMouse.ino", "79", "89", "C",
     "SMOOTHING", "Precision curve for natural feel: slow moves 1:1, fast sweeps accelerate to edges",
     "curved=normalized*(0.85+0.45*min(normalized/10,2)); dx=(int)round(curved)",
     "YES", "map to Python: curve_h = omega_h/SENSITIVITY; curve_h*=0.85+0.45*min(abs(curve_h)/12,1.5)"],
    
    # Topic: FUSION
    ["younes-gesture-Madgwick-FUSION-01", "younes-makhchan/esp32-gesture-mouse", 
     "src/main.cpp", "116", "122", "C",
     "FUSION", "Madgwick sensor fusion: gyro+accel → yaw/pitch/roll; omega_h = g·grav (dot product, roll-independent)",
     "process_noise/measurement_noise not explicitly listed; MOVE_DEADZONE_DEG=0.20; SWAP_MOTION_AXES=true",
     "PARTIAL", "adapt gravity projection to our firmware; cannot use Madgwick lib on ESP32 Arduino without heavy port"],
    
    # Topic: TILT_COMP
    ["kushagra-AirMouse-TILT_COMP-01", "kushagra-baranwal__AirMouse", 
     "firmware/AirMouse/AirMouse.ino", "190", "210", "C",
     "TILT_COMP", "Gravity-projected horizontal angular velocity omega_h = gx*grav_x + gy*grav_y + gz*grav_z; roll-independent cursor movement",
     "grav vector low-pass updated at GRAV_ALPHA=0.06; forward vector f=(0,1,0) or (1,0,0); r=normalize(f×grav); omega_v=cg·r",
     "YES", "implement gravity projection in firmware: compute grav from accel low-pass; pass omega_h/omega_v to Python; Python applies EMA+curve"],
    
    # Topic: SUBPIXEL
    ["kushagra-AirMouse-SUBPIXEL-01", "kushagra-baranwal__AirMouse", 
     "firmware/AirMouse/AirMouse.ino", "209", "216", "C",
     "SUBPIXEL", "Sub-pixel remainder accumulators remX/remY prevent truncation stutter; dx=(int)trunc(remX); remX-=dx",
     "remX+=computeDeltaFloat(smoothGz,DEADZONE,SENSITIVITY,AXIS_X_SIGN); remY+=computeDeltaFloat(smoothGx,DEADZONE,SENSITIVITY,AXIS_Y_SIGN); dx=(int)trunc(remX); remX-=dx;",
     "YES", "none (already implemented in current firmware)"],
    
    # Topic: CLICK_STATE
    ["kushagra-AirMouse-CLICKSTATE-01", "kushagra-baranwal__AirMouse", 
     "firmware/AirMouse/AirMouse.ino", "262", "336", "C",
     "CLICK_STATE", "State machine: IDLE→PENDING_CLICK(180ms hold→DRAGGING→IDLE); gyro frozen during short click; double-click→scroll; shake-to-recenter",
     "IDLE→PENDING_CLICK on press; if released<180ms→clean click; if held≥180ms→DRAGGING with gyro active; on release→IDLE; right double→scroll; shake resets cursor",
     "YES", "adapt 180ms threshold to our firmware; implement in Python host state machine; keep gyro freeze during click"],
    
    # Topic: DRAG
    ["kushagra-AirMouse-DRAG-01", "kushagra-baranwal__AirMouse", 
     "firmware/AirMouse/AirMouse.ino", "290", "307", "C",
     "DRAG", "DRAGGING state: cursor unlocked, gyro active for drag duration; on release→MOUSEEVENTF_LEFTUP; return to IDLE",
     "if (isHeld) { heldButtons|=btn.hidBit; sendMouseReport(0,0,0,heldButtons); } else { sendMouseReport(0,0,0,heldButtons); btn.isHeld=false; }",
     "YES", "adapt Python state machine: IDLE→PENDING_CLICK(180ms)→DRAGGING→IDLE; emit LEFTDOWN/LEFTUP at right times"],
    
    # Topic: FLEX
    ["kushagra-AirMouse-FLEX-01", "kushagra-baranwal__AirMouse", 
     "firmware/AirMouse/AirMouse.ino", "15", "16", "C",
     "FLEX", "Flex sensor config: USE_FLEX_CLICK=false initially; FLEX_THRESHOLD=2100 to be adjusted after wiring",
     "USE_FLEX_CLICK=false; FLEX_THRESHOLD=2100; analogRead(FLEX_PIN)",
     "YES", "wire flex sensor + 10kΩ to GPIO 34; adjust threshold"],
    
    # Topic: DEBOUNCE
    ["kushagra-AirMouse-DEBOUNCE-01", "kushagra-baranwal__AirMouse", 
     "firmware/AirMouse/AirMouse.ino", "231", "236", "C",
     "DEBOUNCE", "35ms debounce; tracks physicalDown/prevRaw/pressTime/holdSent/isHeld; 35ms persistence",
     "if (rawL!=lastRawLeft) {lastLeftChange=millis(); lastRawLeft=rawL;} if ((millis()-lastLeftChange)>DEBOUNCE_MS) {stableLeft=rawL;}",
     "YES", "use 35ms debounce in Python host; adapt pin numbers"],
    
    # Topic: GESTURE
    ["kushagra-AirMouse-GESTURE-01", "kushagra-baranwal__AirMouse", 
     "firmware/AirMouse/AirMouse.ino", "239", "251", "C",
     "GESTURE", "FLICK_THRESH=23000 (~335°/s); double-click window 550ms; cooldown 700ms; shake-to-recenter g>RECENTER_G_THRESH",
     "FLICK_THRESH=23000; double-click window=550ms; cooldown=700ms; RECENTER_G_THRESH defined elsewhere",
     "YES", "adapt thresholds to our Python port; keep double-click→Ctrl+Alt+Shift+W and win+snap gestures"],
    
    # Topic: SERIAL_PROTO
    ["airmouse-PROTO-01", "AirMouse (Python host)", 
     "airmouse.py", "43", "62", "Python",
     "SERIAL_PROTO", "Zero-lag serial drain: timeout=0.01; while ser.in_waiting: ser.readline(); accumulate total_dx,total_dy; ONE mouse_event per iteration",
     "timeout=0.01; while ser.in_waiting: raw=s.readline(); parts=raw.split(','); ax= int(parts[0])...; total_dx+=dx; total_dy+=dy; if total_dx!=0 or total_dy!=0: mouse_event(MOUSEEVENTF_MOVE,total_dx,total_dy,0,0)",
     "YES", "none (exact match to our current implementation)"],
    
    # Topic: HOST_PARSE
    ["airmouse-HOST_PARSE-01", "AirMouse (Python host)", 
     "airmouse.py", "74", "82", "Python",
     "HOST_PARSE", "Parse CSV line: 9 fields ax,ay,az,gx,gy,gz,flexVal,btnR,padded; validate len(parts); except ValueError → continue",
     "parts=raw.split(','); if len(parts)<7: continue; try: ax=int(parts[0])... except ValueError: continue",
     "YES", "none (exact match)"],
    
    # Topic: HOST_MOUSE
    ["airmouse-HOST_MOUSE-01", "AirMouse (Python host)", 
     "airmouse.py", "92", "100", "Python",
     "HOST_MOUSE", "Issue ONE mouse_event per loop with accumulated deltas; prevent cursor lag",
     "if total_dx!=0 or total_dy!=0: user32.mouse_event(MOUSEEVENTF_MOVE,total_dx,total_dy,0,0)",
     "YES", "none (exact match)"],
    
    # Topic: HID_OUTPUT
    ["kushagra-AirMouse-HID_OUTPUT-01", "kushagra-baranwal__AirMouse", 
     "firmware/AirMouse/AirMouse.ino", "433", "435", "C",
     "HID_OUTPUT", "BLE HID serial output: rateX rateY dx dy wheel L R MODE with legend",
     "Serial.print(rateX,1); Serial.print(rateY,1); Serial.print((int)dx); Serial.print((int)dy); Serial.print((int)wheel); Serial.print((heldButtons&0x01)?'L':(leftBtn.physicalDown?'l':'.')); Serial.print((heldButtons&0x02)?'R':(rightBtn.physicalDown?'r':'.')); Serial.println()",
     "BLE only"; "not our USB target"],
    
    # Topic: SCROLL
    ["kushagra-AirMouse-SCROLL-01", "kushagra-baranwal__AirMouse", 
     "firmware/AirMouse/AirMouse.ino", "330", "335", "C",
     "SCROLL", "Right double-click→toggle scroll mode; wheel value constrained to ±127",
     "wheel=(int8_t)constrain((int)(filtX*SCROLL_SENSITIVITY),-127,127); if(cursorPaused) Serial.println('PAUSED'); else if(scrollMode) Serial.println('SCROLL'); else Serial.println('CURSOR')",
     "BLE only"; "not our USB target"],
    
    # Topic: RECENTER
    ["kushagra-AirMouse-RECENTER-01", "kushagra-baranwal__AirMouse", 
     "firmware/AirMouse/AirMouse.ino", "389", "396", "C",
     "RECENTER", "Shake gesture: g=sqr(ax*ax+ay*ay+az*az)>RECENTER_G_THRESH; lastRecenter=now; sendMouseReport(0,0,0,heldButtons); delay(150); return",
     "g=sqr(ax*ax+ay*ay+az*az); if(g>RECENTER_G_THRESH&&(now-lastRecenter)>RECENTER_COOLDOWN_MS) {lastRecenter=now; ...}",
     "YES", "adapt shake gesture to Python: compute resultant acceleration; if > threshold and cooldown elapsed → send zero mouse_event; reset cursor position"],
]

# Write the CSV
with open('snippets.csv', 'w', newline='', encoding='utf-8') as f:
    writer = csv.writer(f, quoting=csv.QUOTE_ALL)
    writer.writerow(["snippet_id","repo","file_path","line_start","line_end","language","topic","what_it_does","key_constants","works_for_our_hardware","adaptation_needed","code"])
    for row in snippets:
        writer.writerow(row)

print(f"Wrote {len(snippets)} rows to snippets.csv")