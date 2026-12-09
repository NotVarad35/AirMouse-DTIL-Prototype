#!/usr/bin/env python3
"""All-components bench test for the wearable air mouse (Windows, pyserial only).

Upload all_components_test/all_components_test.ino to the ESP32 first, close the
Arduino Serial Monitor, then run:

    python all_components_test.py                 (auto-detects the ESP32 port)
    python all_components_test.py --port COM5

It never moves the cursor. It shows a live line for every part and ticks off a
checklist as you exercise each one:

    MPU found            the ESP32 can talk to the MPU-6050 over I2C
    Accel (tilt)         tilt the MPU so gravity moves between axes
    Gyro (rotate)        rotate / shake the MPU
    Flex bend            bend the flex sensor, then straighten it
    Button               press and release the right-click button (GPIO 23)
    Pause switch         flip the slide switch both ways (GPIO 18)

Press Ctrl+C to stop; it prints a PASS / FAIL summary with hints.
"""
import argparse
import math
import sys
import time

import serial
import serial.tools.list_ports

GYRO_LSB = 65.5        # LSB per deg/s at +-500 dps (matches the test firmware)
ACC_LSB = 16384.0      # LSB per g at +-2 g

CHECKS = [
    ("mpu", "MPU found", "no I2C reply: check 3V3/GND/SDA(D21)/SCL(D22), keep wires short"),
    ("accel", "Accel (tilt)", "tilt the MPU so each axis points up/down at some point"),
    ("gyro", "Gyro (rotate)", "rotate or shake the MPU briskly"),
    ("flex", "Flex bend", "bend the flex sensor fully, then straighten it"),
    ("btn", "Button", "press and release the right-click button"),
    ("sw", "Pause switch", "flip the slide switch to both positions"),
]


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
    if len(p) != 16 or p[0] != "D":
        return None
    try:
        v = [int(x) for x in p[1:]]
    except ValueError:
        return None
    return {
        "ok": v[0], "addr": v[1], "who": v[2],
        "ax": v[3], "ay": v[4], "az": v[5],
        "gx": v[6], "gy": v[7], "gz": v[8],
        "temp": v[9] / 100.0, "flex": v[10],
        "btn": v[11], "btn_edges": v[12],
        "sw": v[13], "sw_edges": v[14],
    }


def flex_ohms(adc, rdiv):
    """Flex sits on the 3V3 side, the pull-down resistor on the GND side, D34 in the middle:
    V = 3.3 * Rdiv / (Rflex + Rdiv)  ->  Rflex = Rdiv * (3.3 / V - 1). The ESP32 ADC is not
    perfectly linear, so treat the result as an estimate."""
    v = adc * 3.3 / 4095.0
    if v < 0.02 or v > 3.28:
        return None
    return rdiv * (3.3 / v - 1.0)


def fmt_ohms(r):
    if r is None:
        return "  n/a "
    if r >= 1000:
        return f"{r / 1000:5.1f}k"
    return f"{r:5.0f} "


class Tracker:
    def __init__(self, rdiv, flex_delta):
        self.rdiv = rdiv
        self.flex_delta = flex_delta
        self.passed = {k: False for k, _, _ in CHECKS}
        self.acc_lo = [9.0, 9.0, 9.0]
        self.acc_hi = [-9.0, -9.0, -9.0]
        self.gyro_peak = 0.0
        self.flex_lo = None
        self.flex_hi = None
        self.btn_seen = set()
        self.sw_seen = set()
        self.prev = None
        self.mag = 0.0
        self.warned_flex = False

    def _pass(self, key, events, text):
        if not self.passed[key]:
            self.passed[key] = True
            events.append(f"[PASS] {text}")

    def update(self, f):
        events = []
        prev = self.prev

        if f["ok"]:
            self._pass("mpu", events, f"MPU found at 0x{f['addr']:02X} (WHO_AM_I=0x{f['who']:02X})")
            a = [f["ax"] / ACC_LSB, f["ay"] / ACC_LSB, f["az"] / ACC_LSB]
            self.mag = math.sqrt(sum(x * x for x in a))
            for i in range(3):
                self.acc_lo[i] = min(self.acc_lo[i], a[i])
                self.acc_hi[i] = max(self.acc_hi[i], a[i])
            span = max(h - l for h, l in zip(self.acc_hi, self.acc_lo))
            if span >= 0.6 and 0.8 < self.mag < 1.2:
                self._pass("accel", events, f"Accelerometer responds to tilt (axis span {span:.2f} g, |a| {self.mag:.2f} g)")
            g = [f["gx"] / GYRO_LSB, f["gy"] / GYRO_LSB, f["gz"] / GYRO_LSB]
            self.gyro_peak = max(self.gyro_peak, max(abs(x) for x in g))
            if self.gyro_peak >= 60.0:
                self._pass("gyro", events, f"Gyro responds to rotation (peak {self.gyro_peak:.0f} deg/s)")
        elif prev is not None and prev["ok"]:
            events.append("[WARN] lost the MPU (loose wire?)")

        flex = f["flex"]
        self.flex_lo = flex if self.flex_lo is None else min(self.flex_lo, flex)
        self.flex_hi = flex if self.flex_hi is None else max(self.flex_hi, flex)
        delta = self.flex_hi - self.flex_lo
        if delta >= self.flex_delta and self.flex_lo > 5 and self.flex_hi < 4090:
            r_lo = flex_ohms(self.flex_lo, self.rdiv)
            r_hi = flex_ohms(self.flex_hi, self.rdiv)
            self._pass("flex", events,
                       f"Flex sensor changes with bending (ADC {self.flex_lo}..{self.flex_hi}, "
                       f"about {fmt_ohms(r_hi).strip()}..{fmt_ohms(r_lo).strip()} ohms)")
        if flex <= 5 and not self.warned_flex and not self.passed["flex"]:
            events.append("[WARN] flex reads ~0: pink wire (D34) or orange wire (3V3) not connected, or 10k to GND only")
            self.warned_flex = True

        self.btn_seen.add(f["btn"])
        if prev is not None and prev["btn"] != f["btn"]:
            events.append("[BTN  GPIO23] " + ("PRESSED" if f["btn"] else "released"))
        if self.btn_seen == {0, 1}:
            self._pass("btn", events, f"Button works (pressed and released, {f['btn_edges']} edges)")

        self.sw_seen.add(f["sw"])
        if prev is not None and prev["sw"] != f["sw"]:
            events.append("[SWITCH GPIO18] " + ("GND side (PAUSED)" if f["sw"] else "open side (active)"))
        if self.sw_seen == {0, 1}:
            self._pass("sw", events, f"Pause switch works (both positions seen, {f['sw_edges']} toggles)")

        self.prev = f
        return events

    def live_line(self, f):
        if f["ok"]:
            gm = max(abs(f["gx"]), abs(f["gy"]), abs(f["gz"])) / GYRO_LSB
            mpu = f"MPU 0x{f['addr']:02X} |a|={self.mag:4.2f}g gyro={gm:5.1f}dps {f['temp']:4.1f}C"
        else:
            mpu = "MPU NOT FOUND"
        r = flex_ohms(f["flex"], self.rdiv)
        flex = f"FLEX {f['flex']:4d} ~{fmt_ohms(r)}"
        btn = "BTN " + ("DOWN" if f["btn"] else "up  ")
        sw = "SW " + ("GND/PAUSE" if f["sw"] else "open     ")
        done = sum(self.passed.values())
        return f"{mpu} | {flex} | {btn} | {sw} | {done}/{len(CHECKS)}"

    def summary(self):
        lines = ["", "=" * 60, "COMPONENT TEST SUMMARY", "=" * 60]
        for key, name, hint in CHECKS:
            if self.passed[key]:
                lines.append(f"  PASS  {name}")
            else:
                lines.append(f"  FAIL  {name}  -> {hint}")
        if self.flex_lo is not None:
            lines.append(f"  flex ADC seen: min {self.flex_lo}, max {self.flex_hi}")
        lines.append(f"  gyro peak seen: {self.gyro_peak:.0f} deg/s")
        if all(self.passed.values()):
            lines.append("")
            lines.append("  ALL COMPONENTS WORK.")
        return "\n".join(lines)


def say(msg):
    sys.stdout.write("\r" + " " * 118 + "\r" + msg + "\n")
    sys.stdout.flush()


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="Bench test for every air-mouse component")
    ap.add_argument("-p", "--port")
    ap.add_argument("-b", "--baud", type=int, default=115200)
    ap.add_argument("--rdiv", type=float, default=9700.0,
                    help="measured value of your pull-down resistor in ohms (default 9700)")
    ap.add_argument("--flex-delta", type=int, default=300,
                    help="ADC counts the flex reading must change to count as 'bent' (default 300)")
    a = ap.parse_args()

    try:
        ser = serial.Serial(find_port(a.port), a.baud, timeout=0.2)
    except serial.SerialException as e:
        print(f"Could not open the port: {e}")
        print("Close the Arduino Serial Monitor, check the cable, or pick the port with --port COMx.")
        sys.exit(1)

    print(f"Port {ser.port} open. Waiting 2 s for the ESP32 to boot...")
    time.sleep(2.0)
    ser.reset_input_buffer()
    print("Testing. Do each of these: tilt the MPU, rotate it, bend the flex, press the button, flip the switch.")
    print("Ctrl+C for the summary.\n")

    t = Tracker(a.rdiv, a.flex_delta)
    latest = None
    last_ui = 0.0
    last_rx = time.monotonic()
    no_data_shown = False
    all_done_shown = False
    try:
        while True:
            raw = ser.readline()
            now = time.monotonic()
            if raw:
                text = raw.decode("ascii", "ignore").strip()
                if text.startswith("D,"):
                    f = parse(text)
                    if f:
                        last_rx = now
                        no_data_shown = False
                        latest = f
                        for e in t.update(f):
                            say(e)
                        if not all_done_shown and all(t.passed.values()):
                            all_done_shown = True
                            say("[DONE] every component passed. Ctrl+C for the summary.")
                elif text:
                    say("[ESP32] " + text)
            if latest and now - last_ui >= 0.2:
                last_ui = now
                sys.stdout.write("\r" + t.live_line(latest).ljust(118)[:118])
                sys.stdout.flush()
            if now - last_rx > 3.0 and not no_data_shown:
                no_data_shown = True
                say("[WARN] no data from the ESP32: upload all_components_test.ino, close the Serial Monitor, check the cable")
    except KeyboardInterrupt:
        pass
    except serial.SerialException as e:
        say(f"[ERROR] serial error: {e}")
    finally:
        print(t.summary())
        try:
            ser.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
