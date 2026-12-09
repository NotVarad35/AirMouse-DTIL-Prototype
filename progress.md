# Progress and engineering notes

State as of 2026-12-09. Pin numbers, constants and the serial format below match the current files.

## 1. Project

Wearable air mouse for a first-year Design Thinking and IDEA Lab (DTIL) project. Constraints: wired USB for power and data (no battery, no camera, no BLE), smooth at a relaxed 30 to 45 degree wrist tilt, no drift, no stuck clicks.

## 2. Hardware as built now

- ESP32 DevKit (30 pin) and a breadboard in a cardboard box on the forearm. USB to the PC is the only long cable.
- MPU-6050 on the back of the hand on a cardboard base with a Velcro strap, connected by short extended jumpers (white VCC, purple GND, blue SCL to GPIO 22, green SDA to GPIO 21).
- Tactile button on GPIO 23: left click and hold-to-drag.
- Pause slide switch on GPIO 18: middle pin to GPIO 18, one outer pin to GND, the other outer pin unused.
- Removed: Ethernet tether, flex sensor, the GPIO 19 button.

| Signal | ESP32 pin | Notes |
| --- | --- | --- |
| SDA | GPIO 21 | I2C data |
| SCL | GPIO 22 | I2C clock |
| BUTTON | GPIO 23 | INPUT_PULLUP, pressed = LOW |
| PAUSE | GPIO 18 | INPUT_PULLUP, LOW = paused |
| MPU AD0 | GND | I2C address 0x68 |

## 3. Firmware (`airmouse.ino`)

- 125 Hz fixed-rate stream: `ax,ay,az,gx,gy,gz,flex,btnR,paused` at 115200 baud. The flex field is still sent and ignored by the host.
- Register setup: PWR_MGMT_1 0x01, SMPLRT_DIV 0, CONFIG 0x03 (44 Hz filter), GYRO_CONFIG 0x08 (+-500 dps, 65.5 LSB/dps), ACCEL_CONFIG 0 (+-2 g, 16384 LSB/g).
- 30 ms I2C timeout, automatic MPU re-init after repeated read failures, debounced inputs, diagnostics `INFO:` and `ERR:` lines.
- I2C clock is currently 50 kHz (lowered while debugging the long cable). With short wires, 100 kHz or 400 kHz should work. This is untested.

## 4. Host (`airmouse.py`)

- Defaults: forward axis X, 16 pixels per degree, twist click off.
- Calibration takes the median gyro bias of about 200 frames; there is no stillness rejection. Slow bias tracking runs while the hand is still.
- Gravity-vector mapping: rotation about the vertical axis is cursor X, rotation about the horizontal axis across the fingers is cursor Y.
- Left click or drag from the GPIO 23 button or the `.` key. Right click is the `/` key. Press longer than 0.18 s starts a drag.
- Hotkeys: F3 twist click, F4 twist direction, F5 live twist angle, F7 swap axis, F8 recalibrate, F9 telemetry, F11 and F12 invert, `[` and `]` sensitivity.
- Options: `--dry`, `--skip-checkup`, `-t`, `--log`, `--fwd`, `--gain`, `--invx`, `--invy`, `--twist`, `--twist-deg`, `--keep-accel`.

## 5. Tools

- `all_components_test/` plus `all_components_test.py`: bench test for MPU, accel, gyro, button and switch.
- `backup_drive.py`: tilt to A and D key presses for a driving demo. Not yet tested in a game.

## 6. Problems solved

1. MPU not found over the Ethernet tether: I2C at 400 kHz over 1 m with SDA and SCL on one twisted pair. Found by running the same sensor on short jumpers. Fix: removed the tether.
2. Calibration rejected the hand: replaced the strict noise limit with a median bias.
3. Flex sensor dropped out at random: removed it, button is left click.
4. Wires inserted from the wrong side of the breadboard looked like a dead sensor: the bench test's empty I2C scan pointed at wiring.
5. Printed enclosures never arrived: cardboard instead.

## 7. Open items

See `TODO.md`.
