#!/usr/bin/env python3
"""backup_drive.py - tilt-to-drive template for the air mouse (Windows, pyserial only).

Uses the normal airmouse.ino firmware (flash it first, NOT the test sketch).
Line format from the ESP32:  ax,ay,az,gx,gy,gz,flex,btnR,paused

    wrist tilt left / right  ->  A / D   (steering)
    flex sensor bent         ->  W       (accelerate)
    right-click button       ->  S       (brake / reverse)
    pause switch to GND      ->  releases every key

Keys are sent as hardware SCAN CODES, which most games accept (plain virtual-key
presses are often ignored). If the game still ignores them, run PowerShell as
administrator. Use the game's windowed or borderless mode for the first test.

    python backup_drive.py --dry            # print what would be pressed, send nothing
    python backup_drive.py --port COM5      # live
    python backup_drive.py --port COM5 --tune   # also show the live numbers

Tuning (all can be set on the command line, or edit the CONFIG block):
    --dead 8      degrees of tilt ignored around neutral
    --full 35     degrees of tilt that count as full steering
    --swap        use the other accel axis for steering
    --invert      flip left/right
    --flex-drop 150   how far the flex ADC must fall below its resting value to count as bent
Hold the hand in a comfortable NEUTRAL pose when the script starts: that is the zero angle.
Ctrl+C stops and releases every key.
"""
import argparse
import math
import sys
import time

import serial
import serial.tools.list_ports

# ---------------- CONFIG ----------------
KEY_LEFT = 0x1E     # A  (scan code)
KEY_RIGHT = 0x20    # D
KEY_GAS = 0x11      # W
KEY_BRAKE = 0x1F    # S
PWM_PERIOD = 0.08   # seconds; steering key is tapped for a fraction of this (proportional steering)
SILENCE_S = 0.5     # release all keys if no data for this long
CAL_S = 1.5         # seconds of neutral pose measured at start
# ----------------------------------------

ACC_LSB = 16384.0


# ---- key injection (scan codes via SendInput) ----
class Keys:
    def __init__(self, dry):
        self.dry = dry
        self.down = set()
        self.ok = False
        if not dry:
            import ctypes
            from ctypes import wintypes
            self.ctypes = ctypes
            PUL = ctypes.POINTER(ctypes.c_ulong)

            class KI(ctypes.Structure):
                _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                            ("time", wintypes.DWORD), ("dwExtraInfo", PUL)]

            class MI(ctypes.Structure):
                _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                            ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", PUL)]

            class HI(ctypes.Structure):
                _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]

            class IU(ctypes.Union):
                _fields_ = [("ki", KI), ("mi", MI), ("hi", HI)]

            class INPUT(ctypes.Structure):
                _fields_ = [("type", wintypes.DWORD), ("u", IU)]

            self.KI, self.INPUT, self.IU = KI, INPUT, IU
            self.user32 = ctypes.windll.user32
            self.ok = True

    def _send(self, scan, up):
        c = self.ctypes
        flags = 0x0008 | (0x0002 if up else 0)  # KEYEVENTF_SCANCODE | KEYUP
        ki = self.KI(0, scan, flags, 0, None)
        inp = self.INPUT(1, self.IU(ki=ki))
        self.user32.SendInput(1, c.byref(inp), c.sizeof(inp))

    def set(self, scan, pressed):
        if pressed and scan not in self.down:
            self.down.add(scan)
            if not self.dry:
                self._send(scan, False)
        elif not pressed and scan in self.down:
            self.down.discard(scan)
            if not self.dry:
                self._send(scan, True)

    def release_all(self):
        for s in list(self.down):
            self.set(s, False)


NAMES = {KEY_LEFT: "A", KEY_RIGHT: "D", KEY_GAS: "W", KEY_BRAKE: "S"}


def find_port(explicit):
    if explicit:
        return explicit
    ports = list(serial.tools.list_ports.comports())
    for p in ports:
        d = f"{p.description} {p.manufacturer or ''}".lower()
        if any(k in d for k in ("cp210", "ch340", "ch910", "usb serial", "uart", "silicon labs")):
            return p.device
    if len(ports) == 1:
        return ports[0].device
    print("Pick a port with --port COMx. Found:", [(p.device, p.description) for p in ports])
    sys.exit(1)


def parse(line):
    p = line.strip().split(",")
    if len(p) != 9:
        return None
    try:
        v = [int(x) for x in p]
    except ValueError:
        return None
    return {"ax": v[0], "ay": v[1], "az": v[2], "flex": v[6], "btn": v[7], "paused": v[8]}


def tilt_deg(f, swap, invert):
    """Roll angle from gravity. Default: side axis = ay, up axis = az. --swap uses ax instead."""
    side = f["ax"] if swap else f["ay"]
    up = f["az"]
    ang = math.degrees(math.atan2(side / ACC_LSB, up / ACC_LSB))
    return -ang if invert else ang


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="Tilt-to-drive demo for the air mouse")
    ap.add_argument("-p", "--port")
    ap.add_argument("-b", "--baud", type=int, default=115200)
    ap.add_argument("--dry", action="store_true", help="print only, send no keys")
    ap.add_argument("--tune", action="store_true", help="show live angle / flex numbers")
    ap.add_argument("--dead", type=float, default=8.0)
    ap.add_argument("--full", type=float, default=35.0)
    ap.add_argument("--swap", action="store_true")
    ap.add_argument("--invert", action="store_true")
    ap.add_argument("--flex-drop", type=int, default=150)
    ap.add_argument("--no-gas", action="store_true", help="ignore the flex sensor")
    a = ap.parse_args()

    if sys.platform != "win32" and not a.dry:
        print("Key injection is Windows-only. Use --dry to test here.")
        sys.exit(1)

    keys = Keys(a.dry)
    try:
        ser = serial.Serial(find_port(a.port), a.baud, timeout=0.05)
    except serial.SerialException as e:
        print(f"Could not open the port: {e}\nClose the Arduino Serial Monitor and other scripts first.")
        sys.exit(1)

    print(f"Port {ser.port} open. {'DRY RUN, no keys sent.' if a.dry else 'LIVE: keys go to the focused window.'}")
    time.sleep(2.0)
    ser.reset_input_buffer()
    print(f"Hold your hand in a comfortable neutral pose for {CAL_S:.1f} s (flex relaxed)...")

    cal_angles, cal_flex = [], []
    base_angle = None
    base_flex = None
    t_start = time.monotonic()
    last_rx = time.monotonic()
    t_pwm = time.monotonic()
    last_ui = 0.0
    last_state = ""
    buf = b""
    try:
        while True:
            now = time.monotonic()
            buf += ser.read(256)
            f = None
            while b"\n" in buf:
                raw, buf = buf.split(b"\n", 1)
                text = raw.decode("ascii", "ignore").strip()
                if text and not text[0].isdigit() and text[0] != "-":
                    print("[ESP32]", text)
                    continue
                fr = parse(text)
                if fr:
                    f = fr
            if f is None:
                if now - last_rx > SILENCE_S:
                    keys.release_all()
                continue
            last_rx = now

            ang = tilt_deg(f, a.swap, a.invert)

            if base_angle is None:
                if f["paused"] == 0 and (f["ax"] or f["ay"] or f["az"]):
                    cal_angles.append(ang)
                    cal_flex.append(f["flex"])
                if now - t_start >= CAL_S and cal_angles:
                    base_angle = sum(cal_angles) / len(cal_angles)
                    base_flex = sum(cal_flex) / len(cal_flex)
                    print(f"Neutral set: angle {base_angle:.1f} deg, flex {base_flex:.0f}. Drive!  (Ctrl+C to stop)")
                continue

            if f["paused"]:
                keys.release_all()
                state = "PAUSED"
            else:
                rel = ang - base_angle
                mag = abs(rel)
                steer = 0.0
                if mag > a.dead:
                    steer = min(1.0, (mag - a.dead) / max(1.0, a.full - a.dead))
                    steer = math.copysign(steer, rel)
                # proportional steering: tap the key for a fraction of each PWM period
                phase = ((now - t_pwm) % PWM_PERIOD) / PWM_PERIOD
                keys.set(KEY_LEFT, steer < 0 and phase < abs(steer))
                keys.set(KEY_RIGHT, steer > 0 and phase < abs(steer))
                bent = (not a.no_gas) and f["flex"] > 5 and f["flex"] < base_flex - a.flex_drop
                keys.set(KEY_GAS, bent)
                keys.set(KEY_BRAKE, bool(f["btn"]))
                intent = ("A" if steer < 0 else "D" if steer > 0 else "") + (" W" if bent else "") + (" S" if f["btn"] else "")
                state = intent.strip() or "-"
                if a.tune and now - last_ui > 0.15:
                    last_ui = now
                    sys.stdout.write(f"\rangle {rel:+6.1f} deg  steer {steer:+.2f}  flex {f['flex']:4d}/{base_flex:.0f}  keys: {state:<8}   ")
                    sys.stdout.flush()
            if state != last_state and not a.tune:
                last_state = state
                print("keys:", state)
    except KeyboardInterrupt:
        pass
    finally:
        keys.release_all()
        try:
            ser.close()
        except Exception:
            pass
        print("\nStopped, all keys released.")


if __name__ == "__main__":
    main()
