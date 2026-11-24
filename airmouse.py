"""Wearable Air-Mouse host bridge (Windows, Python 3, pyserial only).

ESP32 streams (115200 baud):  ax,ay,az,gx,gy,gz,flex,btnR,paused
  gyro  +-500 dps -> 65.5 LSB/dps      accel +-2 g -> 16384 LSB/g

Run:   python airmouse.py --port COM5          (add --debug to print a live status line)

Keys (work globally, click the terminal first so F5 etc. don't hit another app):
  F5  live flex value on/off      F6  flex click ON/OFF      F7  swap forward axis (Y <-> X)
  F8  recalibrate (hold still)    F11 invert X               F12 invert Y
  [ ] sensitivity down/up         .   left click / hold-drag (test)   /  right click / hold (test)
Hardware: pause switch GPIO18 (freezes cursor, releases clicks), right button GPIO23, flex GPIO34.
"""
import argparse, ctypes, math, sys, time
from collections import deque
import serial, serial.tools.list_ports

user32 = ctypes.windll.user32
MOVE, LDOWN, LUP, RDOWN, RUP = 0x0001, 0x0002, 0x0004, 0x0008, 0x0010
VK_PERIOD, VK_SLASH, VK_LBR, VK_RBR = 0xBE, 0xBF, 0xDB, 0xDD
VK_F5, VK_F6, VK_F7, VK_F8, VK_F11, VK_F12 = 0x74, 0x75, 0x76, 0x77, 0x7A, 0x7B

GYRO_LSB = 65.5            # LSB per deg/s at +-500 dps (GYRO_CONFIG = 0x08)
ACC_LSB = 16384.0          # LSB per g at +-2 g
DEFAULT_DT = 0.008         # firmware frame period (125 Hz); measured again at calibration

DEADZONE_DPS = 2.0         # rates below this (deg/s) are ignored
EMA_ALPHA = 0.45           # gyro low-pass: y += alpha * (x - y)
GRAV_ALPHA = 0.015         # accel pull on the gravity estimate (gyro propagates it between pulls)
BIAS_ALPHA = 0.004         # slow gyro-bias tracking while the hand is still
BIAS_STILL_DPS = 2.5       # "still" = all smoothed rates below this ...
BIAS_STILL_S = 0.5         # ... for this long
HOLD_S = 0.18              # press longer than this = hold/drag; shorter = click
LOOKAHEAD = 3              # frames of cursor motion held back so a click can discard the nudge before it
RESUME_HOLD_S = 0.3        # cursor frozen this long after the pause switch is released
MAX_STEP = 300             # safety clamp on pixels per batch
FLEX_CONFIRM = 2           # consecutive frames needed to switch the flex click on/off
STILL_STD_DPS = 1.5        # calibration rejected if gyro noise is above this (hand moved)


class Cfg:
    gain = 20.0            # pixels per degree of rotation
    inv_x = False          # F11
    inv_y = False          # F12
    fwd_axis = 1           # F7: sensor axis that points along the fingers (1 = Y, 0 = X)
    use_flex = False       # F6
    show_flex = False      # F5


def down(vk):
    return (user32.GetAsyncKeyState(vk) & 0x8000) != 0


class Edge:
    def __init__(self):
        self.prev = {}

    def hit(self, vk):
        cur = down(vk)
        was = self.prev.get(vk, False)
        self.prev[vk] = cur
        return cur and not was


def norm3(v):
    n = math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2)
    return [v[0] / n, v[1] / n, v[2] / n] if n > 1e-6 else None


def cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def parse(line):
    p = line.split(",")
    if len(p) != 9:
        return None
    try:
        return [int(x) for x in p]
    except ValueError:
        return None


def disable_pointer_accel():
    """Windows 'Enhance pointer precision' bends relative mouse_event moves (fast = extra far).
    Switch it off for this session only; returns the old setting so it can be restored."""
    try:
        old = (ctypes.c_int * 3)()
        if not user32.SystemParametersInfoW(0x0003, 0, old, 0):      # SPI_GETMOUSE
            return None
        new = (ctypes.c_int * 3)(0, 0, 0)
        user32.SystemParametersInfoW(0x0004, 0, new, 0)               # SPI_SETMOUSE, not persisted
        return old
    except Exception:
        return None


def restore_pointer_accel(old):
    if old is not None:
        try:
            user32.SystemParametersInfoW(0x0004, 0, old, 0)
        except Exception:
            pass


class Engine:
    def __init__(self, ser, debug=False):
        self.ser = ser
        self.debug = debug
        self.buf = b""
        self.dt = DEFAULT_DT
        self.bias = [0.0, 0.0, 0.0]          # raw gyro counts
        self.grav = [0.0, 0.0, 1.0]          # unit vector, sensor frame, points UP
        self.sm = [0.0, 0.0, 0.0]            # smoothed gyro, deg/s
        self.remx = self.remy = 0.0
        self.pipe = deque()
        self.still_n = 0
        self.left_state = "IDLE"             # IDLE / PENDING / DRAGGING
        self.left_t = 0.0
        self.left_down = False
        self.right_held = False
        self.right_t = 0.0
        self.was_paused = False
        self.resume_until = 0.0
        self.flex_base = 0.0
        self.flex_on_thr = 300.0
        self.flex_off_thr = 150.0
        self.flex_ok = False
        self.flex_on = False
        self.flex_hi = self.flex_lo = 0
        self.edge = Edge()
        self.last_flex = 0
        self.last_err = 0.0
        self.last_rx = time.monotonic()
        self.dbg_t = 0.0
        self.last_dbg = ""

    # ---------- serial ----------
    def frames(self):
        n = self.ser.in_waiting
        if n:
            self.buf += self.ser.read(n)
        if b"\n" not in self.buf:
            return []
        *lines, self.buf = self.buf.split(b"\n")
        out = []
        for ln in lines:
            text = ln.decode("ascii", "ignore").strip()
            if text.startswith("ERR") or text.startswith("INFO"):
                if time.monotonic() - self.last_err > 1.0:
                    print("\n[ESP32] " + text)
                    self.last_err = time.monotonic()
                continue
            f = parse(text)
            if f:
                out.append(f)
        if out:
            self.last_rx = time.monotonic()
        return out

    # ---------- calibration ----------
    def calibrate(self, n_frames=200, tries=3, fatal=True):
        print("\nCALIBRATING: put the hand in your RELAXED working pose (30-45 deg tilt) and keep it STILL for ~3 s...")
        for attempt in range(tries):
            self.ser.reset_input_buffer()
            self.buf = b""
            gs, accs, flexes = [], [], []
            t_first = t_last = None
            n_paused = 0
            t0 = time.monotonic()
            while len(gs) < n_frames and time.monotonic() - t0 < 8.0:
                for f in self.frames():
                    if f[8] == 1:
                        n_paused += 1
                        continue
                    now = time.monotonic()
                    t_first = t_first or now
                    t_last = now
                    gs.append(f[3:6])
                    accs.append(f[0:3])
                    flexes.append(f[6])
                time.sleep(0.004)
            if len(gs) < 40:
                why = "the PAUSE switch is ON (flip it to the other position)" if n_paused > 10 else \
                      "no data: close Arduino Serial Monitor, check the COM port, re-flash, check wiring"
                print("!! Calibration failed - " + why)
                if fatal:
                    sys.exit(1)
                return False
            n = len(gs)
            mean = [sum(g[i] for g in gs) / n for i in range(3)]
            std = [math.sqrt(sum((g[i] - mean[i]) ** 2 for g in gs) / n) / GYRO_LSB for i in range(3)]
            if max(std) > STILL_STD_DPS and attempt < tries - 1:
                print(f"   hand moved during calibration (noise {max(std):.2f} deg/s, need < {STILL_STD_DPS}). "
                      f"Hold still - retrying ({attempt + 2}/{tries})...")
                continue
            break

        self.bias = mean
        a = [sum(x[i] for x in accs) / n / ACC_LSB for i in range(3)]
        mag = math.sqrt(dot(a, a))
        g = norm3(a)
        if g:
            self.grav = g
        tilt = math.degrees(math.acos(max(-1.0, min(1.0, self.grav[2]))))
        if t_last and t_first and n > 10 and t_last > t_first:
            dt = (t_last - t_first) / (n - 1)
            if 0.004 <= dt <= 0.02:
                self.dt = dt
        fm = sum(flexes) / n
        p2p = max(flexes) - min(flexes)
        self.flex_base = fm
        self.flex_on_thr = max(300.0, 3.0 * p2p)
        self.flex_off_thr = self.flex_on_thr / 2.0
        self.flex_ok = 30 < fm < 4060 and p2p < 200
        self.reset_motion()
        self.left_state = "IDLE"
        self.flex_on = False
        self.flex_hi = self.flex_lo = 0
        print(f"OK  {n} frames | rate {1.0 / self.dt:.0f} Hz | gyro bias(raw)={['%.0f' % b for b in self.bias]} "
              f"| noise {max(std):.2f} deg/s")
        print(f"    accel magnitude {mag:.2f} g (should be 0.95-1.05) | resting tilt of sensor Z from vertical: {tilt:.0f} deg")
        if not 0.9 < mag < 1.1:
            print("    !! accel magnitude is not ~1 g: re-flash the new airmouse.ino (old one mis-read the bytes)")
        if not self.flex_ok:
            print(f"    flex: reads {fm:.0f} (noise {p2p}) -> sensor looks unwired/noisy, flex click will be unreliable")
        else:
            print(f"    flex: relaxed value {fm:.0f}; click ON when it moves > {self.flex_on_thr:.0f}, OFF when < {self.flex_off_thr:.0f} from that")
        return True

    def reset_motion(self):
        self.sm = [0.0, 0.0, 0.0]
        self.remx = self.remy = 0.0
        self.still_n = 0
        self.flush_pipe()

    def flush_pipe(self):
        self.pipe = deque([(0.0, 0.0)] * LOOKAHEAD)

    # ---------- mouse output ----------
    def set_left(self, want):
        if want and not self.left_down:
            user32.mouse_event(LDOWN, 0, 0, 0, 0)
            self.left_down = True
        elif not want and self.left_down:
            user32.mouse_event(LUP, 0, 0, 0, 0)
            self.left_down = False

    def release_all(self):
        self.set_left(False)
        if self.right_held:
            user32.mouse_event(RUP, 0, 0, 0, 0)
            self.right_held = False
        self.left_state = "IDLE"

    # ---------- per frame ----------
    def process(self, f, now):
        ax, ay, az, gx, gy, gz, flex, btn_r, paused = f
        self.last_flex = flex
        if paused:
            if not self.was_paused:
                self.release_all()
            self.was_paused = True
            self.reset_motion()
            return 0, 0
        a = [ax / ACC_LSB, ay / ACC_LSB, az / ACC_LSB]
        mag = math.sqrt(dot(a, a))
        if self.was_paused:
            self.was_paused = False
            self.resume_until = now + RESUME_HOLD_S
            if 0.8 < mag < 1.2:                       # hand may have moved while paused: re-seed gravity
                self.grav = norm3(a) or self.grav
            self.reset_motion()

        # bias-corrected gyro, deg/s
        w = [(gx - self.bias[0]) / GYRO_LSB, (gy - self.bias[1]) / GYRO_LSB, (gz - self.bias[2]) / GYRO_LSB]
        for i in range(3):
            self.sm[i] += EMA_ALPHA * (w[i] - self.sm[i])

        # gravity direction: rotate it with the gyro (g' = g - w x g dt), then nudge toward accel when ~1 g
        wr = [math.radians(x) for x in w]
        c = cross(wr, self.grav)
        g = [self.grav[i] - c[i] * self.dt for i in range(3)]
        if 0.9 < mag < 1.1:
            for i in range(3):
                g[i] += GRAV_ALPHA * (a[i] / mag - g[i])
        self.grav = norm3(g) or self.grav

        # slow bias tracking while still (kills thermal drift)
        if all(abs(x) < BIAS_STILL_DPS for x in self.sm):
            self.still_n += 1
            if self.still_n * self.dt > BIAS_STILL_S:
                raw = (gx, gy, gz)
                for i in range(3):
                    self.bias[i] += BIAS_ALPHA * (raw[i] - self.bias[i])
        else:
            self.still_n = 0

        # roll-independent split: rotation about world-vertical (sweep) and about the horizontal axis
        # perpendicular to the pointing direction (nod)
        fwd = [0.0, 1.0, 0.0] if Cfg.fwd_axis == 1 else [1.0, 0.0, 0.0]
        right = norm3(cross(fwd, self.grav)) or [1.0, 0.0, 0.0]
        om_h = dot(self.sm, self.grav)
        om_v = dot(self.sm, right)
        om_x = -om_h          # sweep right -> cursor right
        om_y = -om_v          # nod up -> cursor up
        if Cfg.inv_x:
            om_x = -om_x
        if Cfg.inv_y:
            om_y = -om_y

        self.buttons(btn_r, flex, now)

        frozen = (self.left_state == "PENDING"
                  or (self.right_held and now - self.right_t < HOLD_S)
                  or now < self.resume_until)
        if frozen:
            self.remx = self.remy = 0.0
            self.flush_pipe()
            return 0, 0

        def shape(o):
            m = abs(o)
            if m < DEADZONE_DPS:
                return 0.0
            m -= DEADZONE_DPS
            return math.copysign(m * (1.0 + min(m / 150.0, 1.0)), o)   # up to 2x for fast moves

        mx = shape(om_x) * Cfg.gain * self.dt
        my = shape(om_y) * Cfg.gain * self.dt
        if LOOKAHEAD > 0:
            self.pipe.append((mx, my))
            mx, my = self.pipe.popleft()
        self.remx += mx
        self.remy += my
        dx, dy = math.trunc(self.remx), math.trunc(self.remy)
        self.remx -= dx
        self.remy -= dy
        if self.debug and now - self.dbg_t > 0.25:
            self.dbg_t = now
            self.last_dbg = (f"rate={1 / self.dt:.0f}Hz om_h={om_h:+6.1f} om_v={om_v:+6.1f} dps | "
                             f"grav=({self.grav[0]:+.2f},{self.grav[1]:+.2f},{self.grav[2]:+.2f}) | "
                             f"flex={flex} on={int(self.flex_on)} | L={self.left_state} R={int(self.right_held)}")
            print(self.last_dbg)
        return dx, dy

    def update_flex(self, flex):
        if flex <= 5 or flex >= 4090 or not self.flex_ok:      # open/shorted/noisy wire never counts as a click
            self.flex_on = False
            self.flex_hi = self.flex_lo = 0
            return
        d = abs(flex - self.flex_base)
        if not self.flex_on:
            self.flex_hi = self.flex_hi + 1 if d > self.flex_on_thr else 0
            if self.flex_hi >= FLEX_CONFIRM:
                self.flex_on, self.flex_lo = True, 0
        else:
            self.flex_lo = self.flex_lo + 1 if d < self.flex_off_thr else 0
            if self.flex_lo >= FLEX_CONFIRM:
                self.flex_on, self.flex_hi = False, 0

    def buttons(self, btn_r, flex, now):
        self.update_flex(flex)
        left_in = down(VK_PERIOD) or (Cfg.use_flex and self.flex_on)
        if self.left_state == "IDLE":
            if left_in:
                self.left_state, self.left_t = "PENDING", now
                self.flush_pipe()                      # throw away the motion just before the press
        elif self.left_state == "PENDING":
            if not left_in:                            # short press = click
                self.set_left(True)
                self.set_left(False)
                self.left_state = "IDLE"
            elif now - self.left_t > HOLD_S:           # long press = start drag
                self.set_left(True)
                self.left_state = "DRAGGING"
        elif self.left_state == "DRAGGING":
            if not left_in:
                self.set_left(False)
                self.left_state = "IDLE"

        right_in = bool(btn_r) or down(VK_SLASH)
        if right_in and not self.right_held:
            user32.mouse_event(RDOWN, 0, 0, 0, 0)
            self.right_held, self.right_t = True, now
            self.flush_pipe()
        elif not right_in and self.right_held:
            user32.mouse_event(RUP, 0, 0, 0, 0)
            self.right_held = False

    def hotkeys(self):
        e = self.edge
        if e.hit(VK_F5):
            Cfg.show_flex = not Cfg.show_flex
            print(f"\n[FLEX LIVE] {'ON' if Cfg.show_flex else 'OFF'}")
        if e.hit(VK_F6):
            Cfg.use_flex = not Cfg.use_flex
            print(f"\n[FLEX CLICK] {'ON' if Cfg.use_flex else 'OFF'}"
                  + ("" if self.flex_ok or not Cfg.use_flex else "  (warning: flex looks unwired/noisy)"))
        if e.hit(VK_F7):
            Cfg.fwd_axis = 1 - Cfg.fwd_axis
            print(f"\n[FWD AXIS] sensor {'Y' if Cfg.fwd_axis else 'X'} points along the fingers")
        if e.hit(VK_F11):
            Cfg.inv_x = not Cfg.inv_x
            print(f"\n[INVERT X] {Cfg.inv_x}")
        if e.hit(VK_F12):
            Cfg.inv_y = not Cfg.inv_y
            print(f"\n[INVERT Y] {Cfg.inv_y}")
        if e.hit(VK_LBR):
            Cfg.gain = max(3.0, Cfg.gain - 2.0)
            print(f"\n[GAIN] {Cfg.gain:.0f} px/deg")
        if e.hit(VK_RBR):
            Cfg.gain = min(120.0, Cfg.gain + 2.0)
            print(f"\n[GAIN] {Cfg.gain:.0f} px/deg")
        if e.hit(VK_F8):
            self.release_all()
            print("\nRecalibrating in 1.5 s - get into your relaxed pose and hold still...")
            time.sleep(1.5)
            self.calibrate(fatal=False)

    def run(self):
        self.calibrate()
        print("RUNNING.  F5 flex live | F6 flex click | F7 swap axis | F8 recal | F11/F12 invert X/Y | [ ] sensitivity | Ctrl+C exit")
        last_flex_print = 0.0
        no_data_shown = False
        try:
            while True:
                tx = ty = 0
                now = time.monotonic()
                for f in self.frames():
                    dx, dy = self.process(f, now)
                    tx += dx
                    ty += dy
                tx = max(-MAX_STEP, min(MAX_STEP, tx))
                ty = max(-MAX_STEP, min(MAX_STEP, ty))
                if tx or ty:
                    user32.mouse_event(MOVE, tx, ty, 0, 0)
                # lost the ESP32 (cable pulled / crash): never leave a button stuck down
                if now - self.last_rx > 0.5:
                    if not no_data_shown:
                        print("\n!! no data from ESP32 - clicks released")
                        no_data_shown = True
                    self.release_all()
                else:
                    no_data_shown = False
                self.hotkeys()
                if Cfg.show_flex and now - last_flex_print > 0.2:
                    last_flex_print = now
                    d = abs(self.last_flex - self.flex_base)
                    print(f"\rflex={self.last_flex:4d}  relaxed={self.flex_base:4.0f}  delta={d:4.0f}  "
                          f"ON>{self.flex_on_thr:.0f} OFF<{self.flex_off_thr:.0f}  click={'YES' if self.flex_on else 'no '}   ",
                          end="", flush=True)
                time.sleep(0.002)
        except KeyboardInterrupt:
            pass
        except serial.SerialException as e:
            print(f"\n!! serial error: {e}")
        finally:
            self.release_all()
            try:
                self.ser.close()
            except Exception:
                pass
            print("\nClean exit.")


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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-p", "--port")
    ap.add_argument("-b", "--baud", type=int, default=115200)
    ap.add_argument("--debug", action="store_true", help="print a status line 4x per second")
    ap.add_argument("--keep-accel", action="store_true", help="do not touch Windows pointer acceleration")
    a = ap.parse_args()
    ser = serial.Serial(find_port(a.port), a.baud, timeout=0)
    print("Port open. Waiting 2.5 s for the ESP32 to reset and boot (keep the hand still)...")
    time.sleep(2.5)
    old = None if a.keep_accel else disable_pointer_accel()
    try:
        Engine(ser, a.debug).run()
    finally:
        restore_pointer_accel(old)


if __name__ == "__main__":
    main()
