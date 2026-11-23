# Wearable Dorsal-Hand Air-Mouse

A wired, low-latency wearable Air-Mouse prototype mounted on the dorsal side of the hand. Built for the **Design Thinking & IDEA Lab (DTIL)** project, it translates wrist orientation and finger/switch inputs into native Windows cursor movement, clicks, window-snapping gestures, and automated multi-window workspace shortcuts.

---

## System Architecture

```text
[MPU6050 IMU + Inputs] --(I2C / GPIO)--> [ESP32 Dev Module] --(USB Serial 115200)--> [airmouse.py (Windows ctypes)] --> [OS Cursor + AutoHotkey v2]

```


* **Hardware Sensing:** An **MPU6050 (GY-521)** 6-axis IMU measures angular velocity (`GyX`, `GyY`, `GyZ`). On boot, the firmware averages 200 samples (~0.4s) to zero out resting gyro drift and applies a noise deadzone (`±260`) to suppress hand tremor.
* **Wired Power & Data:** Powered directly over USB from the host PC/laptop (eliminating LiPo battery weight, charging circuits, and thermal risks on the hand).
* **Host HID Bridge (`airmouse.py`):** Reads comma-separated telemetry frames (`dx,dy,left,right,gesture`) over UART at `115200` baud and injects OS-level mouse and keyboard events directly via `user32.dll` (`ctypes`) with zero third-party GUI overhead.


---


## Hardware Pinout (ESP32 Dev Module)


| Component Pin | ESP32 Pin | Function |
| --- | --- | --- |
| **MPU6050 `VCC**` | `VIN` (`5V`) | Powers onboard 3.3V LDO regulator |
| **MPU6050 `GND**` | `GND` | Common ground |
| **MPU6050 `SDA**` | `GPIO 21` (`D21`) | I2C Data |
| **MPU6050 `SCL**` | `GPIO 22` (`D22`) | I2C Clock |
| **MPU6050 `AD0**` | `GND` | Locks I2C address to `0x68` |
| **SPDT Slide Switch** | `GPIO 18` + `GND` | Hardware Pause / Freeze toggle (`INPUT_PULLUP`) |
| **Left Click (Button / Flex)** | `GPIO 19` + `GND` | Primary click (`GPIO 34` ADC1 planned for analog flex sensor) |
| **Right Click Button** | `GPIO 23` + `GND` | Secondary click & window-snap modifier |


---


## Quick Start


### 1. Flash the ESP32 Firmware


1. Open the `.ino` sketch in **Arduino IDE**.
2. Select **Board:** `ESP32 Dev Module` and your active **COM Port**.
3. Keep the MPU6050 still for **0.5 seconds** right after power-on/reset so startup gyro calibration locks onto zero.
4. **Important:** Close the Arduino **Serial Monitor** before starting the Python bridge so the COM port is free.


### 2. Run the Windows HID Bridge


Open PowerShell in this folder and run:
```powershell
# Activate virtual environment
.\.venv\Scripts\Activate.ps1

# Install dependencies (first time only)
pip install -r requirements.txt

# Launch Air-Mouse (auto-detects ESP32 COM port)
python airmouse.py

```

To specify a COM port manually:
```powershell
python airmouse.py --port COM12

```

Press `Ctrl + C` in the terminal to cleanly release any held mouse buttons and close the serial connection.
---


## Controls & Gesture Mapping


| Input / Gesture | Action | OS Event Sent |
| --- | --- | --- |
| **Wrist Tilt (Yaw / Pitch)** | Smooth cursor movement | `MOUSEEVENTF_MOVE (dx, dy)` |
| **SPDT Switch ON (`GPIO 18` → `GND`)** | Freeze cursor & inputs | Hardware pause state |
| **Left Button / Flex Sensor** | Left click / drag | `MOUSEEVENTF_LEFTDOWN / UP` |
| **Right Button** | Right click | `MOUSEEVENTF_RIGHTDOWN / UP` |
| **Two Quick Horizontal Flicks** | Launch workflow layout | `Ctrl + Alt + Shift + W` (triggers AutoHotkey v2) |
| **Hold Right-Click + Flick Left** | Snap active window left | `Win + Left Arrow` |
| **Hold Right-Click + Flick Right** | Snap active window right | `Win + Right Arrow` |


---


## Tuning & Calibration


Edit the constants at the top of the `.ino` firmware if you want to adjust feel:
* `DEADZONE` (default `260`): Increase if the cursor creeps while your hand is resting.
* `SENSITIVITY` (default `320.0`): Decrease for faster cursor travel; increase for finer precision.
* `FLICK_THRESH` (default `22000`): Adjust angular velocity threshold required to trigger double-flick or window-snap gestures.
* **Axis Inversion:** If left/right or up/down movement is inverted based on sensor mounting orientation, flip the `-` sign on `dx` or `dy` in `loop()`.


---


## Roadmap


* [x] I2C gyro bring-up, startup drift calibration, and USB Serial telemetry
* [x] Zero-lag Windows `ctypes` cursor bridge & AutoHotkey v2 macro trigger
* [ ] Analog flex sensor integration on `GPIO 34` (`ADC1`) with voltage-divider threshold tuning
* [ ] Dorsal Velcro hand strap & 3D-printed hip-mounted enclosure