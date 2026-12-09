# AirMouse: checklist

Last updated: 2026-12-09

## Current build

- ESP32 and breadboard in a cardboard box on the forearm; MPU-6050 on the back of the hand on short jumpers; USB to the PC is the only long cable.
- No Ethernet tether and no flex sensor any more.
- Defaults in `airmouse.py`: forward axis X, sensitivity 16 pixels per degree, twist click off.

## Done

- [x] Firmware: fixed 125 Hz streamer, safe byte order, I2C timeout and recovery, debounced inputs
- [x] Host: calibration, gravity-vector mapping, click and hold-to-drag state machine, hardware pause
- [x] Bench test for every component (`all_components_test`), passed on real hardware
- [x] Root cause of `NO_MPU` found (I2C over the long Ethernet cable) and the tether removed
- [x] Cursor control working on the bench rig
- [x] Calibration no longer rejects small movement
- [x] Cardboard forearm box built
- [x] Flex code removed from the host
- [x] README rewritten with the engineering log

## Next

- [ ] Confirm the GPIO 23 button as left click and drag on the real rig (implemented, tested in simulation only)
- [ ] Wear it and check the cursor over a full session; tune sensitivity, deadzone and smoothing
- [ ] Second hardware input for right click
- [ ] Re-test the I2C clock now that the wires are short (currently 50 kHz in `airmouse.ino`; 100 kHz or 400 kHz should work)
- [ ] Check why the startup checkup counts about 171 Hz while calibration measures 125 Hz
- [ ] Finish the MPU hand mount (cardboard base and Velcro strap) and tidy the box
- [ ] Wrist-twist click: tune the angle and direction, keep it off by default
- [ ] Test `backup_drive.py` in a game (about 20 minutes at most)
- [ ] Record a demo video and rehearse the presentation
- [ ] Delete the stray `hello_world.py` and the installer files in the project folder

## Notes

- Close the Arduino Serial Monitor before running any script on the COM port.
- Use `--dry` before anything that can click.
