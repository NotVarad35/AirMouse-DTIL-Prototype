# Wearable Dorsal-Hand Air-Mouse

A wired, low-latency wearable Air-Mouse prototype mounted on the dorsal side of the hand. Built for the **Design Thinking & IDEA Lab (DTIL)** project, it translates wrist orientation and finger/switch inputs into native Windows cursor movement, left-click/drag, right-click, and hardware pause.

---

## System Architecture

```text
[MPU6050 + flex + pause switch + right button]
        --(I2C / GPIO)--> [ESP32 Dev Module]
        --(USB Serial 115200)--> [airmouse.py (Windows ctypes)] --> [OS cursor + mouse buttons]
```

- **Sensing:** MPU6050 (GY-521) 6-axis IMU; flex sensor on `GPIO 34`; pause switch on `GPIO 18`; right-click button on `GPIO 23`.
- **Wired power & data:** USB from the host PC/laptop — **no battery**, no BLE, no optical camera, no AutoHotkey dependency.
- **Two-module build:** removable ESP32 in female headers on a soldered perfboard; dorsal hand mount tethered by a single Ethernet cable to a hip enclosure. Zero loose jumper wires.
- **Host bridge:** reads 9-integer frames at `115200` baud and injects mouse events through `user32.dll` (`ctypes`).

Serial frame from firmware (one line per frame, ~125 Hz):

```text
ax,ay,az,gx,gy,gz,flex,btnR,paused
```

---

## Hardware Pinout (ESP32 Dev Module)

| Component | ESP32 pin | Function |
| --- | --- | --- |
| MPU6050 `VCC` | `3V3` | 3.3 V rail |
| MPU6050 `GND` | `GND` | Common ground |
| MPU6050 `SDA` | `GPIO 21` (`D21`) | I2C data |
| MPU6050 `SCL` | `GPIO 22` (`D22`) | I2C clock |
| MPU6050 `AD0` | `GND` | Locks I2C address to `0x68` |
| Flex sensor | `GPIO 34` (`ADC1`) | Left-click/drag; `10 kΩ` pull-down to `GND` |
| Pause switch (SPDT) | `GPIO 18` + `GND` | Hardware pause (`INPUT_PULLUP`, `LOW` = paused) |
| Right-click button | `GPIO 23` + `GND` | Right click / hold (`INPUT_PULLUP`) |

> **Note:** the old breadboard `GPIO 19` left-click button was a short-to-ground fault and has been removed. In the final build, left click comes from the flex sensor (`GPIO 34`) or the `.` test key.

---

## Quick Start

### 0. USB-serial driver (already installed)

The Silicon Labs **CP210x Universal Windows Driver v11.6.0** is installed, and the ESP32 CP2102 enumerates as **`COM5`**. The package is archived in `drivers/cp210x/`. If you ever need to reinstall:

```powershell
pnputil /add-driver "drivers\cp210x\silabser.inf" /install
```

### 1. Flash the ESP32 firmware

1. Open `airmouse.ino` in **Arduino IDE**.
2. Select **Board:** `ESP32 Dev Module` and the active **COM port** (`COM5`).
3. Keep the MPU6050 still for ~0.5 s after reset so startup calibration locks zero.
4. **Close the Arduino Serial Monitor** before starting the Python bridge so the port is free.

### 2. Run the Windows host bridge

```powershell
# Activate the virtual environment (Python 3.14.10 + pyserial 3.5)
.\.venv\Scripts\Activate.ps1

# Install dependencies (first time only)
pip install -r requirements.txt

# Launch the Air-Mouse (auto-detects the ESP32 COM port)
python airmouse.py

# Or specify the port explicitly
python airmouse.py --port COM5
```

On startup the bridge waits 2.5 s for the ESP32 to boot, then runs a **5 s hardware checkup** before calibration. During the checkup, flip the pause switch, press the right-click button, and bend the flex sensor so it can verify each input. Use `--skip-checkup` to bypass it.

Press `Ctrl + C` to release any held buttons and exit cleanly (the tuned settings line is printed for next time).

### Handy flags

```text
--skip-checkup   skip the 5 s first-connect hardware checkup
--debug          live status line 4x/second
-t, --telemetry  live sensor/state telemetry (F9 toggles)
--log FILE       also write telemetry + [HW] lines to FILE
--dry            read everything but never move/click the real cursor
--keep-accel     do not touch Windows pointer acceleration
--fwd x|y        sensor axis that points along the fingers
--gain N         pixels per degree
--invx / --invy  invert X / Y
```

---

## Hardware Checkup & Logging

The first-connect checkup listens to the raw serial port for 5 s and reports:

- whether **valid 9-field frames** are arriving (and at what rate),
- **`ERR:NO_MPU` / `ERR:I2C_READ`** diagnostics from the firmware,
- **flex ADC min/max/delta** on `GPIO 34`,
- whether **right-click (`GPIO 23`)** and **pause (`GPIO 18`)** toggled.

If `ERR:NO_MPU` appears it prints wiring hints (MPU `3V3`/`GND`, `SDA=21`, `SCL=22`, `AD0`→`GND`, tether continuity, re-flash) and **continues** rather than exiting. With `--debug` or `-t`, a formatted `[HW]` block is printed every 0.25 s, and switch/button/flex state changes print immediate `[SWITCH GPIO18]`, `[BTN_R GPIO23]`, and `[FLEX GPIO34]` lines.

---

## Controls & Gesture Mapping

| Input / Gesture | Action | OS Event |
| --- | --- | --- |
| Wrist tilt | Smooth cursor movement | `MOUSEEVENTF_MOVE (dx, dy)` |
| Pause switch ON (`GPIO 18` → `GND`) | Freeze cursor & inputs | Hardware pause |
| Flex sensor (`GPIO 34`) / `.` key | Left click / hold-drag | `MOUSEEVENTF_LEFTDOWN / UP` |
| Right button (`GPIO 23`) / `/` key | Right click / hold | `MOUSEEVENTF_RIGHTDOWN / UP` |

### Hotkeys (click the terminal first)

| Key | Action |
| --- | --- |
| `F5` | Toggle live flex readout |
| `F6` | Toggle flex-driven left click |
| `F7` | Swap forward axis (Y ↔ X) |
| `F8` | Release, 3 s countdown, recalibrate |
| `F9` | Toggle telemetry |
| `F1` / `F11` | Invert X |
| `F2` / `F12` | Invert Y |
| `[` / `]` | Sensitivity down / up |
| `.` / `/` | Left click-drag / right click-hold (test) |

---

## Tuning & Calibration

All tuning lives in `airmouse.py` (the firmware only streams raw data):

- **Deadzone:** `DEADZONE_DPS` (default `2.0`), auto-widened during calibration.
- **Gain:** `Cfg.gain` (default `8.0` px/deg) — change live with `[` / `]`.
- **Forward axis / invert:** `F7`, `F11`/`F1`, `F12`/`F2`.
- **Flex thresholds:** tuned during calibration from the relaxed reading; `FLEX_MIN_ON = 300`, `FLEX_CONFIRM = 2`.
- **Calibration:** keep the hand still in the relaxed pose for ~2 s; `max(std)` must stay below `STILL_STD_DPS = 3.0 °/s`.

---

## Troubleshooting

- **`ERR:NO_MPU`** — MPU not answering at `0x68`: check `3V3`/`GND`, `SDA=GPIO21`, `SCL=GPIO22`, `AD0`→`GND`, then the Ethernet-tether conductors and solder joints. Re-flash and open the Serial Monitor to see `INFO`/`ERR` lines.
- **`ERR:I2C_READ`** — intermittent I2C: check loose `SDA`/`SCL`/`3V3`/`GND` and tether strain relief.
- **No valid frames** — confirm `COM5`, close the Arduino Serial Monitor, verify `115200` baud and that the firmware is flashed.
- **Flex ADC reads `0`** — check the `GPIO 34` divider, the `10 kΩ` pull-down, and the tether lead.
- **No button/switch toggle during checkup** — press/flip it while the 5 s checkup is running.

---

## Roadmap

- [x] I2C gyro bring-up, startup drift calibration, and USB Serial telemetry
- [x] Zero-lag Windows `ctypes` cursor bridge
- [x] Analog flex sensor on `GPIO 34` (`ADC1`) with `10 kΩ` pull-down + click hysteresis
- [x] Hardware pause (`GPIO 18`) and right-click (`GPIO 23`)
- [x] Soldered perfboard, removable ESP32, dorsal Velcro mount + hip enclosure
- [x] CP210x driver install (ESP32 on `COM5`) and Python 3.14 venv
- [x] First-connect hardware checkup + formatted `[HW]` logging
- [ ] 10-second driving demo (`backup_drive.py`) and optional single gesture
