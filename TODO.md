# Wearable Air-Mouse — Execution Checklist

**Target Deadlines:**
- **Core Hardware + Working Model:** Mon, Nov 30, 2026
- **Final Touches (10s Driving Demo + Optional 1 Gesture):** Tue, Dec 1, 2026
- **Final Presentation / Demo:** Wed, Dec 2, 2026

**Core Standards (No Compromise):**
- Zero loose jumper wires in final assembly (all joints soldered cleanly to perfboard with strain relief)
- Removable ESP32 via female headers (no direct soldering to ESP32 pins)
- 100% deterministic cursor, click, hardware-pause, and demo behavior

---

## Completed (`[x]`)

- [x] **Firmware byte-shift & pause bug fixes (`airmouse.ino`)** — Fixed-rate 125 Hz (`FRAME_US = 8000`) raw 6-axis + GPIO/ADC streamer (`ax,ay,az,gx,gy,gz,flex,btnR,paused` at `115200` baud) with safe byte ordering, explicit temperature-byte discard (`w[3]`), 30 ms I2C timeout + auto-recovery, and 3-sample debounce on `PAUSE_PIN` (GPIO 18) and `BTN_RIGHT` (GPIO 23).
- [x] **Host tracking, click-freeze & sweep-safe gravity tuning (`airmouse.py`, commit `2e4bc3d`)** — 200-frame calibration + adaptive still-hand deadzone (`2.5 * max(std)`), sweep-gated gravity updates (`0.94 < mag < 1.06 and w_mag < 25.0`, `GRAV_ALPHA = 0.025`), `gain = 8.0` with softened `1.5x` boost, `LOOKAHEAD = 2`, `IDLE -> PENDING (180 ms) -> DRAGGING` click/drag state machine, live telemetry (`--telemetry` / `--log` / `F9`), and `F1`/`F2` + `F11`/`F12` invert hotkeys.
- [x] **Reference benchmark (`compare.md`, `snippets.csv`)** — Completed 20-repo benchmark and code snippet reference.

---

## Immediate — Perfboard Soldering & Continuity Check (Thu Nov 26 – Fri Nov 27)

- [ ] **Solder ESP32 female headers** at `(0, -y)` edge position for clean micro-USB access (1-pin-shorter rail leaves `EN` unconnected; verify `3V3`, `GND`, `D23`, `D22`, `D21`, `D18`, `D34` are all seated).
- [ ] **Solder `10 kΩ` flex pull-down resistor & on-board `3.3V`/`GND` rails** using stripped copper conductors from broken USB cables.
- [ ] **Solder Ethernet tether & peripheral leads** — 6 conductors (`3.3V`, `GND`, `SDA 21`, `SCL 22`, `FLEX 34`, `BTN_R 23`) direct-soldered to perfboard and MPU6050, thin lead to flex sensor, tactile right-click button (`GPIO 23`), and pause switch (`GPIO 18`).
- [ ] **Multimeter continuity & short check** — Confirm zero short between `3.3V` and `GND` and full end-to-end continuity from every ESP32 socket to every sensor/switch pad before plugging in USB.
- [ ] **Insulate & strain-relieve** — Wrap exposed joints in electrical tape; secure Ethernet cable jacket with zip ties + light hot glue (keep glue off flex bend zone and ESP32 sockets).

---

## Wearable Mounting & End-to-End Tuning (Sat Nov 28 – Sun Nov 29)

- [ ] **Mount dorsal hand assembly with Velcro straps** — Fix MPU6050 flat to match natural ~30°–45° relaxed wrist/handshake posture, route flex sensor along index finger, and mount right-click button comfortably.
- [ ] **Assemble hip enclosure** — Seat perfboard + ESP32 inside enclosure with micro-USB cable access and zip-tie strain relief.
- [ ] **Calibrate flex sensor (`F5` / `F6`) & lock final `Cfg` defaults** — Measure straight vs. bent ADC values on `GPIO 34`, verify flex click + hold-drag, and save final `fwd_axis`, `inv_x`, `inv_y`, and `gain` defaults in `airmouse.py`.

---

## Final Polish & Bonus Showcase (Mon Nov 30 – Tue Dec 1)

- [ ] **Build standalone 10-second driving demo (`backup_drive.py`)** — Lightweight wrist-tilt to `A`/`D` steering-key mapper for Cyberpunk 2077 / Forza Horizon mini showcase ("not only desktop control, also this").
- [ ] **Optional 1 Gesture (Very Last, Only After Core Model Is 100% Solid)** — Add 1 single, hotkey-gated wrist gesture (e.g., quick roll-flick = Alt+Tab or Browser Back) that stays disabled by default during precision pointing.
- [ ] **Record backup demo video & rehearse 2-minute presentation** — Desktop pointing → click/drag → `GPIO 18` hardware pause → 10s driving clip.

---

**Last updated:** Nov 26, 2026