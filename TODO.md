# Wearable Air-Mouse — Execution Checklist

**Target Deadlines:**
- **Core Hardware + Working Model:** Mon, Nov 30, 2026 — **DONE**
- **Final Touches (10s Driving Demo + Optional 1 Gesture):** Tue, Dec 1, 2026
- **Final Presentation / Demo:** Wed, Dec 2, 2026

**Core Standards (No Compromise):**
- Zero loose jumper wires in final assembly (all joints soldered cleanly to perfboard with strain relief)
- Removable ESP32 via female headers (no direct soldering to ESP32 pins)
- Wired USB power/data from the PC — **no battery** (avoids hand-mounted thermal risk)
- 100% deterministic cursor, click, hardware-pause, and demo behavior

---

## Completed (`[x]`)

- [x] **Firmware byte-shift & pause bug fixes (`airmouse.ino`)** — Fixed-rate 125 Hz (`FRAME_US = 8000`) raw 6-axis + GPIO/ADC streamer (`ax,ay,az,gx,gy,gz,flex,btnR,paused` at `115200` baud) with safe byte ordering, explicit temperature-byte discard (`w[3]`), 30 ms I2C timeout + auto-recovery, and 3-sample debounce on `PAUSE_PIN` (GPIO 18) and `BTN_RIGHT` (GPIO 23).
- [x] **Host tracking, click-freeze & sweep-safe gravity tuning (`airmouse.py`, commit `2e4bc3d`)** — 200-frame calibration + adaptive still-hand deadzone (`2.5 * max(std)`), sweep-gated gravity updates (`0.94 < mag < 1.06 and w_mag < 25.0`, `GRAV_ALPHA = 0.025`), `gain = 8.0` with softened `1.5x` boost, `LOOKAHEAD = 2`, `IDLE -> PENDING (180 ms) -> DRAGGING` click/drag state machine, live telemetry (`--telemetry` / `--log` / `F9`), and `F1`/`F2` + `F11`/`F12` invert hotkeys.
- [x] **Reference benchmark (`compare.md`, `snippets.csv`)** — Completed 20-repo benchmark and code snippet reference.
- [x] **Perfboard soldering complete** — 30-pin ESP32 DevKit seated in female headers (removable); MPU-6050 on the dorsal hand mount over the Ethernet tether; flex sensor + `10 kΩ` pull-down on `GPIO 34`; pause switch on `GPIO 18`; right-click button on `GPIO 23`. No loose jumpers remain.
- [x] **Continuity & short check** — Confirmed no short between `3.3V` and `GND` and full end-to-end continuity from every ESP32 socket to every sensor/switch pad before applying USB power.
- [x] **Insulation & strain relief** — Exposed joints insulated; Ethernet cable jacket secured with zip ties + light hot glue, keeping glue off the flex bend zone and ESP32 sockets.
- [x] **Wearable mounting & hip enclosure** — Dorsal hand assembly fixed with Velcro at a relaxed 30°–45° wrist posture; perfboard + ESP32 seated in the hip enclosure with micro-USB access and strain relief.
- [x] **Flex calibration & locked defaults** — Straight vs. bent ADC measured on `GPIO 34`; flex click + hold-drag verified; final `fwd_axis`, `inv_x`, `inv_y`, and `gain` defaults set in `airmouse.py`.
- [x] **PC environment / driver (Dec 1, 2026)** — Silicon Labs CP210x Universal Windows Driver **v11.6.0** installed via `pnputil /add-driver silabser.inf /install` (published as `oem64.inf`); ESP32 CP2102 now enumerates as **`COM5`** (Silicon Labs CP210x USB to UART Bridge). Driver package archived in `drivers/cp210x/`.
- [x] **Python environment (Dec 1, 2026)** — `.venv` recreated for this laptop at `C:\Games\nv\airmouse\.venv` on **Python 3.14.10** with **pyserial 3.5** (old cross-machine `Python312` path removed). `python airmouse.py --port COM5` runs.
- [x] **First-connect hardware checkup (`airmouse.py`)** — 5 s pre-calibration check (default on every launch, `--skip-checkup` bypasses) reports valid 9-field frames vs `ERR:NO_MPU` / `ERR:I2C_READ`, flex ADC min/max/delta on `GPIO 34`, and whether right-click (`GPIO 23`) / pause (`GPIO 18`) toggled; prints clear wiring hints on `ERR:NO_MPU` and continues instead of exiting.
- [x] **Formatted hardware/sensor logging (`airmouse.py`)** — `[HW]` status block every 0.25 s under `--debug` / `-t`, plus immediate `[SWITCH GPIO18]`, `[BTN_R GPIO23]`, and `[FLEX GPIO34]` transition lines; mirrored to `--log FILE`.

---

## Final Polish & Demo (Tue Dec 1 – Wed Dec 2)

- [ ] **Build standalone 10-second driving demo (`backup_drive.py`)** — Lightweight wrist-tilt to `A`/`D` steering-key mapper for Cyberpunk 2077 / Forza Horizon mini showcase ("not only desktop control, also this").
- [ ] **Optional 1 Gesture (Very Last, Only After Core Model Is 100% Solid)** — Add 1 single, hotkey-gated wrist gesture (e.g., quick roll-flick = Alt+Tab or Browser Back) that stays disabled by default during precision pointing.
- [ ] **Record backup demo video & rehearse 2-minute presentation** — Desktop pointing → click/drag → `GPIO 18` hardware pause → 10s driving clip.

---

## Resolved Notes

- **Breadboard GPIO 19 button short** — Removed; left-click is now the flex sensor (`GPIO 34`) or the `.` test key. No `GPIO 19` wiring in the final build.
- **Flex sensor "not yet wired"** — Resolved: wired to `GPIO 34` with a `10 kΩ` pull-down and calibrated.
- **Ethernet umbilical "not yet wired"** — Resolved: 6 conductors (`3.3V`, `GND`, `SDA 21`, `SCL 22`, `FLEX 34`, `BTN_R 23`) soldered and continuity-tested.
- **Virtualenv pointed at old machine path** — Resolved: `.venv` rebuilt against this laptop's Python 3.14.10.

**Last updated:** Dec 1, 2026
