# AirMouse: a wearable gyro mouse on an ESP32

A wired, wrist-worn air mouse. An MPU-6050 on the back of the hand measures how the wrist moves, an ESP32 streams the raw sensor data over USB, and a small Windows program turns it into real cursor movement, clicks and drag. No camera, no battery, no wireless link, and no AutoHotkey or other driver: just a microcontroller, one sensor, one Python file and the Windows mouse API.

Built by a first-year CS student for the Design Thinking and IDEA Lab (DTIL) course. The goal was a pointing device that is smooth at a relaxed wrist angle, has no drift, and never leaves a click stuck down.

```text
 back of hand                     forearm                          PC (Windows)
+--------------+   4 short    +----------------+   USB serial   +-------------------+
|  MPU-6050    |--jumpers---->|  ESP32 DevKit  |--115200 baud-->|   airmouse.py     |--> cursor,
|  (accel+gyro)|  (I2C)       |  + button      |  125 Hz        |   (ctypes/user32) |    clicks
+--------------+              |  + pause switch|                +-------------------+
                              +----------------+
```

## Status

| Part | State |
| --- | --- |
| MPU-6050 over I2C, accelerometer and gyro | Working, checked with the bench test |
| Cursor control (left/right, up/down) | Working on the author's rig |
| Hardware pause switch (GPIO 18) | Working |
| Tactile button (GPIO 23) as left click and hold-to-drag | Implemented and simulated, being confirmed on the rig |
| Wrist-twist click | Written, off by default, still being tuned |
| Tilt-to-drive demo (`backup_drive.py`) | Written, not yet tested in a game |
| Flex sensor | Dropped (see the engineering log) |

## How it works

**Firmware (`airmouse.ino`).** The ESP32 reads the MPU-6050 at a fixed 125 Hz and prints one line per sample:

```text
ax,ay,az,gx,gy,gz,flex,btnR,paused
```

Accelerometer range is +-2 g (16384 LSB/g) and gyro range is +-500 deg/s (65.5 LSB/dps). Inputs are debounced, I2C has a 30 ms timeout with automatic recovery, and the sketch uses no external libraries. The firmware only streams raw numbers: all tuning lives on the PC, so it can be changed without re-flashing.

**Host (`airmouse.py`).** The bridge uses only `pyserial` and `ctypes`.

- **Calibration.** About 200 frames at the relaxed pose give the gyro bias (median, so brief movement is ignored), the starting gravity direction and the real sample rate. Bias keeps tracking slowly whenever the hand is still, which removes thermal drift.
- **Orientation-independent mapping.** Gravity is tracked by integrating the gyro and gently pulling it toward the accelerometer when the reading is close to 1 g. Hand motion is then split into rotation about the vertical axis (cursor X) and rotation about the horizontal axis across the fingers (cursor Y). Because the split uses the gravity vector, the mouse works at a relaxed 30 to 45 degree wrist roll, not only with the hand held flat.
- **Click handling.** A short press is a click, and a press held longer than 180 ms starts a drag. The cursor freezes while a press is pending and the last two frames of motion are discarded, so pressing the button does not nudge the pointer.
- **Safety.** Pausing, losing USB for more than 0.5 s, or exiting releases every button. Windows "enhance pointer precision" is switched off while running and restored on exit.

## Hardware

| Part | Notes |
| --- | --- |
| ESP32 DevKit, 30 pin | Powered and read over USB |
| MPU-6050 (GY-521) | I2C address 0x68 |
| Tactile button | Left click and hold-to-drag |
| SPDT slide switch | Hardware pause |
| Breadboard, jumper wires, cardboard enclosure | Cardboard box on the forearm, Velcro mount on the back of the hand |

| Signal | ESP32 pin | Notes |
| --- | --- | --- |
| MPU SDA | GPIO 21 | I2C data |
| MPU SCL | GPIO 22 | I2C clock |
| MPU VCC / GND | 3V3 / GND | AD0 low selects address 0x68 |
| Button | GPIO 23 | INPUT_PULLUP, pressed = LOW |
| Pause switch | GPIO 18 | INPUT_PULLUP, middle pin to GPIO 18, one outer pin to GND, LOW = paused |

## Quick start

Requires Windows, Python 3 and the Arduino IDE with the ESP32 board package.

1. **Flash.** Open `airmouse.ino`, choose **ESP32 Dev Module** and the board's COM port, and upload. Close the Serial Monitor afterwards, because only one program can hold the port.
2. **Driver.** If the board does not appear as a COM port, install the Silicon Labs CP210x driver in `drivers/cp210x/`.
3. **Run.**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python airmouse.py --dry          # reads everything, moves nothing: use this first
python airmouse.py                # live
```

Hold your hand in its relaxed pose and keep still through the 3 second countdown. If the port is not found automatically, pass it with `--port COM5` (use your own port number).

Useful flags: `--dry`, `--skip-checkup`, `-t` (live telemetry), `--log FILE`, `--fwd x|y`, `--gain N`, `--invx`, `--invy`, `--twist`.

## Controls

| Input | Action |
| --- | --- |
| Wrist rotation | Cursor movement |
| Button on GPIO 23, or the `.` key | Left click; hold to drag |
| `/` key | Right click (keyboard only for now) |
| Pause switch | Freeze the cursor and release all buttons |
| `[` and `]` | Sensitivity down and up (default 16 pixels per degree) |
| F7 | Swap which sensor axis points along the fingers |
| F8 | Recalibrate |
| F11, F12 | Invert X, invert Y |
| F9 | Live telemetry |
| F3, F4, F5 | Wrist-twist click on or off, its direction, live twist angle |

Click the terminal window first so the function keys register. On exit the program prints the command that restores the settings you ended on.

## Testing

- `all_components_test/all_components_test.ino` and `all_components_test.py` form a bench test. The sketch reports every part ten times a second, and the script shows live values and a pass or fail for the MPU, the accelerometer, the gyro, the button and the switch. It does not move the cursor.
- `python airmouse.py --dry` runs the whole pipeline against the real sensor without touching the real mouse.
- The first launch also runs a 5 second hardware checkup that reports the frame rate, firmware errors and whether the button and switch toggled.

## Engineering log: problems and fixes

| Problem | Cause | Fix |
| --- | --- | --- |
| The MPU was not found (`ERR:NO_MPU`) although every wire passed a multimeter beep test | I2C over a 1 m Ethernet cable. SDA and SCL shared one twisted pair, and the 400 kHz signal did not survive the cable. The same sensor worked on short jumpers, which isolated the cause. | Removed the tether. The ESP32 now sits on the forearm and the sensor connects with short jumpers, so USB is the only long cable. I2C is currently set to 50 kHz in the firmware, which can be raised again. |
| A relaxed hand rests at a 30 to 45 degree roll, which changes which sensor axis means up and down | Mapping rotation straight onto sensor axes only works with the hand held flat | Track the gravity vector and split motion into vertical-axis and horizontal-axis rotation, so the mapping holds at any roll |
| Pressing a button can nudge the cursor | Hand motion just before and during the press moves the pointer | Freeze motion while a press is pending and discard the last two frames of movement |
| Byte-shifted sensor readings and a pause switch the PC never saw | The temperature word sat between the accelerometer and gyro bytes, and the pause flag was not reaching the PC | Read the burst in order, discard the temperature word, and always send `paused` as the last field |
| A button on GPIO 19 shorted to ground | Wiring fault on an early breadboard | Removed it from the design |
| Calibration kept failing with "not still enough" | A strict noise limit rejected any small movement | Use the median of the readings and let slow bias tracking finish the job, so the limit is gone |
| Flex sensor reading dropped to zero at random | Intermittent connection in its wires | Dropped the flex sensor and made the button the left click. The code for it was removed |
| The MPU disappeared again after rewiring | Jumpers had been inserted from the wrong side of the breadboard | The bench test showed an empty I2C scan immediately, and re-seating the wires fixed it |
| The ordered 3D-printed enclosures did not arrive | Supplier delay | Built the boxes from cardboard |
| The Python environment from another machine did not work on the new laptop | The `.venv` pointed at a Python path that no longer existed | Rebuilt the venv on Python 3.14 with pyserial 3.5 and installed the CP210x driver so the board shows up as a COM port |

## Repository layout

```text
airmouse.ino                          firmware (ESP32 Dev Module)
airmouse.py                           Windows host bridge
all_components_test/                  bench-test firmware (own folder so the Arduino IDE accepts it)
all_components_test.py                bench-test viewer
backup_drive.py                       tilt-to-steer demo, writes A and D key presses
drivers/cp210x/                       USB-serial driver for the ESP32 board
TODO.md, progress.md                  checklist and engineering notes
compare.md, snippets.csv              review of similar open-source air-mouse projects
```

## Known limits and next steps

- Tested on one hardware setup; the sensor mount and the forearm box are cardboard prototypes.
- Right click is a keyboard key for now. The next step is a second hardware input.
- The wrist-twist click is experimental and off by default.
- The driving demo needs a test in a real game, and some games ignore plain key injection.
- Raise the I2C clock back from 50 kHz now that the wiring is short.
- Windows only.

## Contact

GitHub: [NotVarad35](https://github.com/NotVarad35) | LinkedIn: [linkedin.com/in/notvarad](https://www.linkedin.com/in/notvarad)
