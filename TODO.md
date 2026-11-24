# Wearable Air-Mouse — Execution Checklist

**Core Standards (No Compromise):**
- Zero loose jumper wires in final assembly (all joints soldered cleanly to perfboard with strain relief)
- 100% deterministic cursor, click, gesture, and hardware-pause behavior
- Minimum possible footprint on the dorsal hand mount and hip enclosure

---

## Today (Nov 23) — Firmware, Wiring, Soldering & CAD

### 1. Bug Reproduction & 100% Code Fix
- [ ] Record real-time split view (hand motion + PowerShell `airmouse.py` telemetry + cursor response)
- [ ] Fix axis orientation, drift/deadzone, click debouncing, and gesture thresholds in `airmouse.ino` and `airmouse.py`
- [ ] Verify 100% bug-free cursor tracking, Left/Right clicks, window-snap flicks, and SPDT hardware pause

### 2. Flex Sensor & Ethernet Umbilical Integration
- [ ] Wire 1x Flex Sensor + `10kΩ` pull-down resistor into ESP32 `GPIO 34` (`ADC1`) as voltage divider
- [ ] Calibrate resting vs. bent ADC threshold in `airmouse.ino` for reliable Left-Click activation
- [ ] Wire 1x Tactile Button (`GPIO 23` + `GND`) for thumb-operated Right-Click
- [ ] Map 6 conductors of CAT5e/CAT6 Ethernet cable between Dorsal Hand Module (`3.3V`, `GND`, `SDA`, `SCL`, `FLEX`, `BTN_RIGHT`) and Hip Box (`ESP32`)
- [ ] Re-test full system over the Ethernet tether and patch any noise or threshold issues

### 3. Perfboard Soldering (Zero Jumper Wires)
- [ ] Trim perfboard to match exact ESP32 footprint
- [ ] Strip solid-core 24 AWG strands from Ethernet cable for flat, low-profile perfboard routing
- [ ] Solder female headers for ESP32, `10kΩ` voltage divider resistor, SPDT Pause switch (`GPIO 18`), and Ethernet umbilical pads
- [ ] Add zip-tie / hot-glue strain relief at the Ethernet cable entry point
- [ ] Run multimeter continuity & short-circuit check across `3V3`, `GND`, `SDA`, `SCL`, and GPIO pins
- [ ] Run full live Windows HID test on the soldered perfboard and fix any remaining edge-case bugs

### 4. Ergonomic Layout & CAD Design
- [ ] Finalize dorsal hand arrangement: MPU6050 centered on back of hand, flex sensor along index finger, Right-Click tactile button on thumb edge, Velcro strap routing
- [ ] Measure exact physical dimensions (`L × W × H`, hole positions, cable diameters) of soldered perfboard stack and hand components
- [ ] Model **Dorsal Hand Plate** (with Velcro strap slots + thumb button mount) and **Hip Enclosure** (with ESP32 standoffs, USB port cutout, SPDT switch slot, and belt clip) in CAD
- [ ] Export watertight `.STL` files ready for slicing

---

## Tomorrow (Nov 24) — 3D Printing & Final Verification (College IDEA Lab)

### 5. 3D Printing & Hardware Fit Check
- [ ] Slice and 3D print Dorsal Hand Plate and Hip Enclosure in IDEA Lab
- [ ] Test-fit perfboard/ESP32 inside Hip Enclosure (verify lid closure, USB plug clearance, and SPDT switch toggle)
- [ ] Assemble Dorsal Hand Plate onto Velcro strap with MPU6050, flex sensor finger loop, and thumb Right-Click button
- [ ] *(Fallback if print tolerance fails)* Assemble insulated rigid-box hip enclosure + rigid-plate Velcro strap mount with zip-tie strain relief

### 6. Final Presentation Readiness Check
- [ ] Run end-to-end live demo on laptop (`.\.venv\Scripts\python.exe airmouse.py`)
- [ ] Verify AutoHotkey v2 double-flick macro (`Ctrl+Alt+Shift+W`) and window-snapping gestures
- [x] Research 10 reference MPU6050 Air-Mouse repositories and compile comparative analysis (`compare.md`)
- [x] Design "Flash-Once ESP32 Streamer + Python Processing Engine" architecture based on compare.md findings
- [x] Implement minimal 166 Hz raw 6-axis I2C streamer in `airmouse.ino` (no external libraries, `115200` baud)
- [x] Implement Python gravity-compensated tracking engine with click-freeze/hold-to-drag state machine (`airmouse.py`)
- [x] Eliminate AutoHotkey dependency: all Windows shortcuts (`Win+Left/Right`, `Ctrl+Alt+Shift+W`) sent via `ctypes` `user32.keybd_event`
- [x] Commit final calibrated firmware and Python bridge to Git
- [ ] Run end-to-end live demo on laptop (`.\.venv\Scripts\python.exe airmouse.py`)
- [ ] Verify gravity-compensated tracking eliminates 30°–45° wrist-tilt diagonal bleed
- [ ] Verify click-freeze/hold-to-drag state machine works with keyboard `.` key and future flex sensor
- [ ] Verify zero-lag serial drain and hotkey responsiveness (F5/F6/F7/F10/[/]/F11/F12)
- [ ] Tune DEADZONE, SENSITIVITY, EMA_ALPHA for relaxed wrist angle (30°–45°) without diagonal cursor bleed