"""Wearable Air-Mouse host bridge (Windows, Python 3, pyserial only).

ESP32 streams (115200 baud):  ax,ay,az,gx,gy,gz,flex,btnR,paused   (flex field is ignored: no flex sensor)
  gyro  +-500 dps -> 65.5 LSB/dps      accel +-2 g -> 16384 LSB/g

Run:   python airmouse.py --port COM5          (first launch runs a 5 s hardware checkup; --skip-checkup bypasses it)
       --debug = live status line, --dry = test without moving the real cursor
       -t/--telemetry = live variables (F9 toggles), --log FILE = save them too
       options: --fwd x|y  --gain N  --invx  --invy   (on exit it prints the command that restores your tuning)

Keys (work globally, click the terminal first so F5 etc. don't hit another app):
  F5  live twist angle on/off      F7  swap forward axis (Y <-> X)
  F8  recalibrate (hold still)    F11 invert X               F12 invert Y
  F9  live telemetry on/off
  F3  wrist-twist click ON/OFF (default OFF, or start with --twist)    F4  twist direction: either / + / -
  Twist = roll the hand about the finger axis like a doorknob: short twist = click, hold the twist = drag.
  [ ] sensitivity down/up         .   left click / hold-drag (test)   /  right click / hold (test)
Hardware: pause switch GPIO18 (freezes cursor, releases clicks), button GPIO23 = left click / hold-drag.
"""
import argparse, ctypes, math, sys, time
from collections import Counter, deque
import serial, serial.tools.list_ports

user32 = ctypes.windll.user32
MOVE, LDOWN, LUP, RDOWN, RUP = 0x0001, 0x0002, 0x0004, 0x0008, 0x0010
VK_PERIOD, VK_SLASH, VK_LBR, VK_RBR = 0xBE, 0xBF, 0xDB, 0xDD
VK_F1 = 0x70
VK_F2 = 0x71
VK_F3 = 0x72
VK_F4 = 0x73
VK_F5, VK_F6, VK_F7, VK_F8, VK_F11, VK_F12 = 0x74, 0x75, 0x76, 0x77, 0x7A, 0x7B
VK_F9 = 0x78

GYRO_LSB = 65.5            # LSB per deg/s at +-500 dps (GYRO_CONFIG = 0x08)
ACC_LSB = 16384.0          # LSB per g at +-2 g
DEFAULT_DT = 0.008         # firmware frame period (125 Hz); measured again at calibration

DEADZONE_DPS = 2.0         # rates below this (deg/s) are ignored
EMA_ALPHA = 0.45           # gyro low-pass: y += alpha * (x - y)
GRAV_ALPHA = 0.025         # accel pull on the gravity estimate (gyro propagates it between pulls)
BIAS_ALPHA = 0.004         # slow gyro-bias tracking while the hand is still
BIAS_STILL_DPS = 2.5       # "still" = all smoothed rates below this ...
BIAS_STILL_S = 0.5         # ... for this long
HOLD_S = 0.18              # press longer than this = hold/drag; shorter = click
LOOKAHEAD = 2              # frames of cursor motion held back so a click can discard the nudge before it
TEL_INTERVAL = 0.20       # seconds between telemetry records (5 per second)
CHECKUP_S = 5.0            # first-connect hardware checkup window before calibration
RESUME_HOLD_S = 0.3        # cursor frozen this long after the pause switch is released
MAX_STEP = 300             # safety clamp on pixels per batch
STILL_STD_DPS = 3.0        # calibration rejected if gyro noise is above this (hand moved)
MAX_BIAS_DPS = 20.0        # MPU6050 zero-rate offset is within +-20 deg/s; more than that = bad calibration
CAL_TRIES = 8              # calibration windows (~1.6 s each) before giving up
TWIST_DEG = 25.0           # roll away from the calibrated pose that counts as a twist click (--twist-deg)
TWIST_OFF_FRAC = 0.5       # twist is released when it falls back below this fraction of TWIST_DEG
TWIST_CONFIRM = 2          # consecutive frames beyond the threshold before the twist counts
TWIST_HOLD_S = 0.35        # twist held longer than this = drag (a twist is slower than a key press, so > HOLD_S)
TWIST_FREEZE_DPS = 45.0    # roll rate above this freezes the cursor, so the twist itself never moves it
TWIST_AFTER_S = 0.20       # cursor stays frozen this long after a fast roll


class Cfg:
    gain = 16.0           # pixels per degree of
    x_boost = 1.5         # extra px/deg on the horizontal axis only (--xboost)
    inv_x = False          # F11
    inv_y = False          # F12
    fwd_axis = 0           # F7: sensor axis that points along the fingers (1 = Y, 0 = X)
    use_twist = False      # F3 (off by default: cursor first, clicks later)
    twist_dir = 0          # F4: 0 = either direction, +1 / -1 = one direction only
    twist_deg = TWIST_DEG
    show_twist = False     # F5
    telemetry = False      # F9 / --telemetry


def center_cursor():
    """Put the pointer in the middle of the screen so the calibrated pose starts at the centre."""
    user32.SetCursorPos(user32.GetSystemMetrics(0) // 2, user32.GetSystemMetrics(1) // 2)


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


def wrap180(x):
    return (x + 180.0) % 360.0 - 180.0


def roll_of(g, fwd_axis):
    """Roll about the finger axis (the doorknob twist), in degrees, from the gravity unit vector (sensor frame).
    Independent of how far the forearm is pitched up or down."""
    side = g[0] if fwd_axis == 1 else g[1]
    return math.degrees(math.atan2(side, g[2]))


def parse(line):
    p = line.split(",")
    if len(p) != 9:
        return None
    try:
        return [int(x) for x in p]
    except ValueError:
        return None


class DryUser32:
    """--dry: same keyboard reads, but the mouse is never moved or clicked."""
    def __init__(self, real):
        self.real = real

    def mouse_event(self, *a):
        pass

    def SetCursorPos(self, *a):
        return 1

    def GetSystemMetrics(self, i):
        return self.real.GetSystemMetrics(i)

    def GetAsyncKeyState(self, vk):
        return self.real.GetAsyncKeyState(vk)

    def SystemParametersInfoW(self, *a):
        return 0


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
        self.deadzone = DEADZONE_DPS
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
        self.roll0 = 0.0                     # roll of the calibrated relaxed pose
        self.twist = 0.0                     # current roll away from that pose, deg
        self.om_f = 0.0                      # smoothed roll rate about the finger axis, deg/s
        self.twist_on = False
        self.twist_hi = self.twist_lo = 0
        self.twist_frz_until = 0.0
        self.left_src = "key"
        self.edge = Edge()
        self.last_err = 0.0
        self.last_rx = time.monotonic()
        self.dbg_t = 0.0
        self.last_dbg = ""
        # telemetry scratch values (updated every frame, printed at ~7 Hz)
        self.cur_f = [0] * 9
        self.mag = 0.0
        self.om_h = self.om_v = 0.0
        self.frz = "-"
        self.sum_dx = self.sum_dy = 0
        self.sum_n = 0
        self.t_start = time.monotonic()
        self.tel_t = 0.0
        self.tel_file = None
        self.prev_paused = None
        self.prev_btn_r = None
        self.hw_log_t = 0.0
        self.stop_flag = False               # set by the GUI to end run()
        self.recal_req = False               # set by the GUI to recalibrate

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
    def calibrate(self, n_frames=200, tries=CAL_TRIES, fatal=True):
        print("CALIBRATING NOW - keep the hand perfectly STILL in your relaxed pose (about 2 s)...")
        for attempt in range(tries):
            self.ser.reset_input_buffer()
            self.buf = b""
            gs, accs = [], []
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
            # no "hold still" rejection any more: the median ignores brief motion, and the slow bias tracking
            # (while the hand is still) fixes any remaining offset within a few seconds
            mean = [sorted(g[i] for g in gs)[n // 2] for i in range(3)]
            break
        else:
            print("!! Could not get a still window. If the sensor is resting on a table and this still fails, "
                  "it is wiring/noise: run  python check_serial.py --port COMx  and send me its output.")
            if fatal:
                sys.exit(1)
            return False

        self.bias = mean
        self.deadzone = max(DEADZONE_DPS, min(6.0, 2.5 * max(std)))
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
        self.reset_motion()
        self.left_state = "IDLE"
        self.roll0 = roll_of(self.grav, Cfg.fwd_axis)
        self.twist = 0.0
        self.twist_on = False
        self.twist_hi = self.twist_lo = 0
        print(f"OK  {n} frames | rate {1.0 / self.dt:.0f} Hz | gyro bias(raw)={['%.0f' % b for b in self.bias]} "
              f"| noise {max(std):.2f} deg/s")
        print(f"    accel magnitude {mag:.2f} g (should be 0.95-1.05) | resting tilt of sensor Z from vertical: {tilt:.0f} deg")
        if not 0.9 < mag < 1.1:
            print("    !! accel magnitude is not ~1 g even though the hand was still: check wiring, or the sensor range")
        print(f"    twist click: roll your hand like a doorknob more than {Cfg.twist_deg:.0f} deg from this pose "
              f"({'ON' if Cfg.use_twist else 'OFF, F3 turns it on'}); short = click, hold = drag")
        return True

    def countdown(self, secs=3):
        print(f"\nGet into your RELAXED working pose (30-45 deg tilt), then do not move. Calibrating in {secs} s...")
        for i in range(secs, 0, -1):
            print(f"   {i}...", flush=True)
            time.sleep(1.0)

    def settings_str(self):
        port = getattr(self.ser, "port", None) or "COMx"
        return (f"python airmouse.py --port {port} --fwd {'y' if Cfg.fwd_axis else 'x'} --gain {Cfg.gain:.0f}"
                + (" --invx" if Cfg.inv_x else "") + (" --invy" if Cfg.inv_y else ""))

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
        self.cur_f = f
        dx, dy = self._process(f, now)
        self.sum_dx += dx
        self.sum_dy += dy
        self.sum_n += 1
        return dx, dy

    def _process(self, f, now):
        ax, ay, az, gx, gy, gz, flex, btn_r, paused = f
        self.log_hardware(ax, ay, az, gx, gy, gz, flex, btn_r, paused, now)
        self.om_h = self.om_v = 0.0
        self.mag = math.sqrt((ax / ACC_LSB) ** 2 + (ay / ACC_LSB) ** 2 + (az / ACC_LSB) ** 2)
        self.frz = "-"
        if paused:
            self.frz = "P"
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
        w_mag = math.sqrt(dot(w, w))
        for i in range(3):
            self.sm[i] += EMA_ALPHA * (w[i] - self.sm[i])

        # gravity direction: rotate it with the gyro (g' = g - w x g dt), then nudge toward accel when ~1 g
        wr = [math.radians(x) for x in w]
        c = cross(wr, self.grav)
        g = [self.grav[i] - c[i] * self.dt for i in range(3)]
        if 0.94 < mag < 1.06 and w_mag < 25.0:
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
        self.om_h, self.om_v = om_h, om_v
        om_x = -om_h          # sweep right -> cursor right
        om_y = -om_v          # nod up -> cursor up
        if Cfg.inv_x:
            om_x = -om_x
        if Cfg.inv_y:
            om_y = -om_y

        # wrist twist (roll about the finger axis) = left click
        self.twist = wrap180(roll_of(self.grav, Cfg.fwd_axis) - self.roll0)
        self.om_f = dot(self.sm, fwd)
        self.update_twist(now)

        self.buttons(btn_r, now)

        frozen = (self.left_state == "PENDING"
                  or (self.right_held and now - self.right_t < HOLD_S)
                  or now < self.resume_until
                  or now < self.twist_frz_until)
        if frozen:
            self.frz = ("C" if self.left_state == "PENDING" else "R" if (self.right_held and now - self.right_t < HOLD_S)
                        else "T" if now < self.twist_frz_until else "S")
            self.remx = self.remy = 0.0
            self.flush_pipe()
            return 0, 0

        def shape(o):
            m = abs(o)
            if m < DEADZONE_DPS:
                return 0.0
            m -= self.deadzone
            return math.copysign(m * (1.0 + min(m / 200.0, 0.5)), o)   # up to 1.5x for fast moves

        mx = shape(om_x) * (Cfg.gain + Cfg.x_boost) * self.dt
        my = shape(om_y) * Cfg.gain * self.dt
        if LOOKAHEAD > 0:
            self.pipe.append((mx, my))
            mx, my = self.pipe.popleft()
        self.remx += mx
        self.remy += my
        dx, dy = math.trunc(self.remx), math.trunc(self.remy)
        self.remx -= dx
        self.remy -= dy
        if self.debug and not Cfg.telemetry and now - self.dbg_t > 0.25:
            self.dbg_t = now
            self.last_dbg = (f"rate={1 / self.dt:.0f}Hz om_h={om_h:+6.1f} om_v={om_v:+6.1f} dps | "
                             f"grav=({self.grav[0]:+.2f},{self.grav[1]:+.2f},{self.grav[2]:+.2f}) | "
                             f"twist={self.twist:+5.1f} on={int(self.twist_on)} | L={self.left_state} R={int(self.right_held)} | move=({dx:+d},{dy:+d})")
            print(self.last_dbg)
        return dx, dy

    def log_hardware(self, ax, ay, az, gx, gy, gz, flex, btn_r, paused, now):
        sw_state = "ON (PAUSED)" if paused else "OFF (ACTIVE)"
        btn_state = "PRESSED" if btn_r else "RELEASED"

        # Immediate log lines when switch or button changes state
        if self.prev_paused is not None and paused != self.prev_paused:
            print(f"\n[SWITCH GPIO18] -> {sw_state}")
        if self.prev_btn_r is not None and btn_r != self.prev_btn_r:
            print(f"\n[BUTTON GPIO23] -> {btn_state} (left click, state={self.left_state})")

        self.prev_paused = paused
        self.prev_btn_r = btn_r

        # Periodic formatted status block when --debug or -t/--telemetry is active
        if (self.debug or Cfg.telemetry) and (now - self.hw_log_t >= 0.25):
            self.hw_log_t = now
            g_dps = [
                (gx - self.bias[0]) / GYRO_LSB,
                (gy - self.bias[1]) / GYRO_LSB,
                (gz - self.bias[2]) / GYRO_LSB,
            ]
            line = (
                f"[HW] SW:{'ON ' if paused else 'OFF'} | BTN_R:{'DN' if btn_r else 'UP'} | "
                f"MPU a=({ax:+6d},{ay:+6d},{az:+6d}) g_dps=({g_dps[0]:+5.1f},{g_dps[1]:+5.1f},{g_dps[2]:+5.1f}) "
                f"h/v=({self.om_h:+5.1f},{self.om_v:+5.1f})"
            )
            print(line)
            if self.tel_file:
                self.tel_file.write(line + "\n")
                self.tel_file.flush()

    def telemetry(self, now):
        """One record = 3 short lines (each <= 118 chars, so a 120-column terminal never wraps them):
        S = sensor values, M = gravity / rates / output, I = settings, inputs and states."""
        ax, ay, az, gx, gy, gz, flex, btn_r, paused = self.cur_f
        b = [x / GYRO_LSB for x in self.bias]
        sm = self.sm
        t = f"{now - self.t_start:5.1f}s"
        l1 = (f"[{t} S] a=({ax:6d},{ay:6d},{az:6d}) g=({gx:6d},{gy:6d},{gz:6d}) |a|={self.mag:4.2f} "
              f"bias=({b[0]:+5.1f},{b[1]:+5.1f},{b[2]:+5.1f}) sm=({sm[0]:+5.1f},{sm[1]:+5.1f},{sm[2]:+5.1f})")
        l2 = (f"[{t} M] grav=({self.grav[0]:+.2f},{self.grav[1]:+.2f},{self.grav[2]:+.2f}) "
              f"om_h={self.om_h:+6.1f} om_v={self.om_v:+6.1f} | dx={self.sum_dx:+4d} dy={self.sum_dy:+4d} "
              f"remx={self.remx:+.2f} remy={self.remy:+.2f} n={max(1, self.sum_n)}")
        l3 = (f"[{t} I] gain={Cfg.gain:.0f} fwd={'Y' if Cfg.fwd_axis else 'X'} inv_x={int(Cfg.inv_x)} inv_y={int(Cfg.inv_y)} | "
              f"twist={self.twist:+5.1f} btn_r={btn_r} paused={paused} | "
              f"left={self.left_state} down={int(self.left_down)} rheld={int(self.right_held)} frz={self.frz}")
        self.sum_dx = self.sum_dy = 0
        self.sum_n = 0
        text = l1 + "\n" + l2 + "\n" + l3
        print(text)
        if self.tel_file:
            self.tel_file.write(text + "\n")
            self.tel_file.flush()

    def update_twist(self, now):
        if not Cfg.use_twist:
            self.twist_on = False
            self.twist_hi = self.twist_lo = 0
            return
        d = abs(self.twist) if Cfg.twist_dir == 0 else self.twist * Cfg.twist_dir
        if not self.twist_on:
            self.twist_hi = self.twist_hi + 1 if d > Cfg.twist_deg else 0
            if self.twist_hi >= TWIST_CONFIRM:
                self.twist_on, self.twist_lo = True, 0
                print(f"\n[TWIST] click ENGAGED ({self.twist:+.0f} deg)")
        else:
            self.twist_lo = self.twist_lo + 1 if d < Cfg.twist_deg * TWIST_OFF_FRAC else 0
            if self.twist_lo >= TWIST_CONFIRM:
                self.twist_on, self.twist_hi = False, 0
                print(f"\n[TWIST] click released ({self.twist:+.0f} deg)")
        if abs(self.om_f) > TWIST_FREEZE_DPS:           # fast roll: keep the cursor still so the twist cannot nudge it
            self.twist_frz_until = now + TWIST_AFTER_S

    def buttons(self, btn_r, now):
        key_in = down(VK_PERIOD) or bool(btn_r)      # tactile button (GPIO23) = left click / hold-drag
        twist_in = Cfg.use_twist and self.twist_on
        left_in = key_in or twist_in
        if self.left_state == "IDLE":
            if left_in:
                self.left_state, self.left_t = "PENDING", now
                self.left_src = "key" if key_in else "twist"
                self.flush_pipe()                      # throw away the motion just before the press
        elif self.left_state == "PENDING":
            hold_s = TWIST_HOLD_S if self.left_src == "twist" else HOLD_S
            if not left_in:                            # short press = click
                self.set_left(True)
                self.set_left(False)
                self.left_state = "IDLE"
            elif now - self.left_t > hold_s:           # long press = start drag
                self.set_left(True)
                self.left_state = "DRAGGING"
        elif self.left_state == "DRAGGING":
            if not left_in:
                self.set_left(False)
                self.left_state = "IDLE"

        right_in = down(VK_SLASH)                      # right click: keyboard '/' only for now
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
            Cfg.show_twist = not Cfg.show_twist
            print(f"\n[TWIST LIVE] {'ON' if Cfg.show_twist else 'OFF'}")
        if e.hit(VK_F3):
            Cfg.use_twist = not Cfg.use_twist
            print(f"\n[TWIST CLICK] {'ON' if Cfg.use_twist else 'OFF'}")
        if e.hit(VK_F4):
            Cfg.twist_dir = {0: 1, 1: -1, -1: 0}[Cfg.twist_dir]
            print(f"\n[TWIST DIRECTION] {'either way' if Cfg.twist_dir == 0 else ('+ only' if Cfg.twist_dir > 0 else '- only')}"
                  "  (watch the sign of the twist number with F5)")
        if e.hit(VK_F7):
            Cfg.fwd_axis = 1 - Cfg.fwd_axis
            print(f"\n[FWD AXIS] sensor {'Y' if Cfg.fwd_axis else 'X'} points along the fingers")
        if e.hit(VK_F9):
            Cfg.telemetry = not Cfg.telemetry
            self.sum_dx = self.sum_dy = self.sum_n = 0
            print(f"\n[TELEMETRY] {'ON  (3 lines every %.2f s | frz: P=pause C=click-pending R=right-hold S=resume-hold, - = moving)' % TEL_INTERVAL if Cfg.telemetry else 'OFF'}")
        if e.hit(VK_F1) or e.hit(VK_F11):
            Cfg.inv_x = not Cfg.inv_x
            print(f"\n[INVERT X] {Cfg.inv_x}")
        if e.hit(VK_F2) or e.hit(VK_F12):
            Cfg.inv_y = not Cfg.inv_y
            print(f"\n[INVERT Y] {Cfg.inv_y}")
        if e.hit(VK_LBR):
            if Cfg.gain <= 12.0:
                Cfg.gain = max(3.0, Cfg.gain - 1.0)
            else:
                Cfg.gain = max(3.0, Cfg.gain - 2.0)
            print(f"\n[GAIN] {Cfg.gain:.0f} px/deg")
        if e.hit(VK_RBR):
            if Cfg.gain >= 12.0:
                Cfg.gain = min(120.0, Cfg.gain + 2.0)
            else:
                Cfg.gain = min(120.0, Cfg.gain + 1.0)
            print(f"\n[GAIN] {Cfg.gain:.0f} px/deg")
        if e.hit(VK_F8):
            self.release_all()
            center_cursor()
            self.countdown(3)
            self.calibrate(fatal=False)

    def run(self):
        center_cursor()
        self.countdown(3)
        self.calibrate()
        self.t_start = time.monotonic()
        print("RUNNING.  Button GPIO23 = LEFT click / hold-drag ('.' key too, '/' = right click) | F3 twist-click on/off | F4 twist direction | F5 twist live | F7 swap axis | F8 recal | F9 telemetry | F11/F12 invert X/Y | [ ] sensitivity | Ctrl+C exit")
        last_twist_print = 0.0
        no_data_shown = False
        try:
            while not self.stop_flag:
                if self.recal_req:
                    self.recal_req = False
                    self.release_all()
                    center_cursor()
                    self.countdown(3)
                    self.calibrate(fatal=False)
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
                if Cfg.telemetry and now - self.tel_t >= TEL_INTERVAL:
                    self.tel_t = now
                    self.telemetry(now)
                if Cfg.show_twist and not Cfg.telemetry and now - last_twist_print > 0.2:
                    last_twist_print = now
                    print(f"\rTWIST={self.twist:+6.1f} deg (click at +-{Cfg.twist_deg:.0f}) on={'YES' if self.twist_on else 'no '}   ",
                          end="", flush=True)
                time.sleep(0.002)
        except KeyboardInterrupt:
            pass
        except serial.SerialException as e:
            print(f"\n!! serial error: {e}")
        finally:
            self.release_all()
            print("\nYour tuned settings - run this next time to start with them:\n  " + self.settings_str())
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


def hardware_checkup(ser, seconds=CHECKUP_S):
    """First-connect check: listen for valid frames + firmware diagnostics before calibration."""
    print(f"\n[CHECKUP] Listening on {ser.port} @ {ser.baudrate} baud for {seconds:g}s ...")
    print("          Flip the PAUSE switch and press the button now.")
    buf = b""
    frames = []
    errs = Counter()
    t0 = time.monotonic()
    while time.monotonic() - t0 < seconds:
        n = ser.in_waiting
        if n:
            buf += ser.read(n)
            if b"\n" in buf:
                *lines, buf = buf.split(b"\n")
                for ln in lines:
                    text = ln.decode("ascii", "ignore").strip()
                    if not text:
                        continue
                    if text.startswith("ERR") or text.startswith("INFO"):
                        errs[text.split()[0]] += 1
                        continue
                    f = parse(text)
                    if f:
                        frames.append(f)
        time.sleep(0.01)

    n = len(frames)
    print(f"[CHECKUP] Valid 9-field frames: {n} (~{n / seconds:.0f} Hz over {seconds:.0f}s; firmware target 125 Hz)")
    if n:
        ax, ay, az, gx, gy, gz, flex, btn_r, paused = frames[-1]
        print(f"          last: a=({ax},{ay},{az}) g=({gx},{gy},{gz}) btnR={btn_r} paused={paused}")
        btn_t = sum(1 for a, b in zip(frames, frames[1:]) if a[7] != b[7])
        pause_t = sum(1 for a, b in zip(frames, frames[1:]) if a[8] != b[8])
        print(f"[CHECKUP] BTN_R GPIO23: {btn_t} toggle(s) | PAUSE GPIO18: {pause_t} toggle(s)")
        if not btn_t:
            print("          -> No button toggle seen; press the button during checkup to verify.")
        if not pause_t:
            print("          -> No switch toggle seen; flip the pause switch during checkup to verify.")
    else:
        print("[CHECKUP] BTN_R/PAUSE: no frames yet, cannot evaluate inputs.")

    diag_keys = ("ERR:NO_MPU", "ERR:I2C_READ", "ERR:MPU_INIT_FAILED")
    for key in diag_keys:
        if errs[key]:
            print(f"[CHECKUP] {key}: {errs[key]} message(s)")
    other = sum(v for k, v in errs.items() if k not in diag_keys)
    if other:
        print(f"[CHECKUP] Other ERR/INFO messages: {other}")

    if errs["ERR:NO_MPU"]:
        print("\n[CHECKUP] ERR:NO_MPU - MPU6050 not answering at 0x68. Check:")
        print("          1. MPU VCC -> 3V3 and GND -> GND (shared ground with ESP32)")
        print("          2. SDA -> GPIO21, SCL -> GPIO22, AD0 -> GND (sets address 0x68)")
        print("          3. All six Ethernet-tether conductors and the hand-mount solder joints")
        print("          4. Re-flash airmouse.ino; Serial Monitor shows the INFO/ERR lines")
    if errs["ERR:I2C_READ"]:
        print("\n[CHECKUP] ERR:I2C_READ - intermittent I2C: check SDA/SCL/3V3/GND and tether strain relief.")
    if errs["ERR:MPU_INIT_FAILED"]:
        print("\n[CHECKUP] ERR:MPU_INIT_FAILED - MPU answered but init failed: re-flash and check 3V3/GND.")

    if n and not errs["ERR:NO_MPU"]:
        print("\n[CHECKUP] PASS - valid frames are arriving. Continuing to calibration ...")
    elif n:
        print("\n[CHECKUP] Frames arrived, but ERR:NO_MPU was seen earlier - recheck the tether before")
        print("          trusting calibration. Continuing to calibration ...")
    else:
        print("\n[CHECKUP] No valid frames: confirm COM port, close Serial Monitor, verify 115200 baud.")
        print("          Continuing to calibration; it reports the exact failure and F8 recalibrates later.")
    return n


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("-p", "--port")
    ap.add_argument("-b", "--baud", type=int, default=115200)
    ap.add_argument("--debug", action="store_true", help="print a status line 4x per second")
    ap.add_argument("--keep-accel", action="store_true", help="do not touch Windows pointer acceleration")
    ap.add_argument("-t", "--telemetry", action="store_true", help="print live variables (3 lines, 5x per second); F9 toggles it")
    ap.add_argument("--log", metavar="FILE", help="also write the telemetry lines to FILE (implies --telemetry)")
    ap.add_argument("--fwd", choices=["x", "y"], default="x", help="sensor axis that points along the fingers (F7 swaps it live)")
    ap.add_argument("--xboost", type=float, default=Cfg.x_boost, help="extra px/deg added to the horizontal axis only")
    ap.add_argument("--gain", type=float, default=Cfg.gain, help="pixels per degree (the [ and ] keys change it live)")
    ap.add_argument("--invx", action="store_true", help="invert X (F11)")
    ap.add_argument("--invy", action="store_true", help="invert Y (F12)")
    ap.add_argument("--twist-deg", type=float, default=TWIST_DEG, help="roll (deg) from the calibrated pose that counts as a twist click")
    ap.add_argument("--twist", action="store_true", help="enable the wrist-twist click (off by default; F3 toggles it live)")
    ap.add_argument("--dry", action="store_true", help="test run: read everything, but never move or click the real mouse")
    ap.add_argument("-sc", "--skip-checkup", action="store_true", help="skip the 5 s first-connect hardware checkup")
    a = ap.parse_args()
    Cfg.fwd_axis = 1 if a.fwd == "y" else 0
    Cfg.telemetry = a.telemetry or bool(a.log)
    Cfg.gain = a.gain
    Cfg.x_boost = a.xboost
    Cfg.inv_x, Cfg.inv_y = a.invx, a.invy
    Cfg.twist_deg = max(8.0, a.twist_deg)
    Cfg.use_twist = a.twist
    global user32
    if a.dry:
        user32 = DryUser32(user32)
        a.debug = True
        print("DRY RUN: the cursor will NOT move. Watch om_h / om_v / move=(dx,dy) while you move your hand.")
    ser = serial.Serial(find_port(a.port), a.baud, timeout=0)
    print("Port open. Waiting 2.5 s for the ESP32 to reset and boot (keep the hand still)...")
    time.sleep(2.5)
    if a.skip_checkup:
        print("[CHECKUP] Skipped (--skip-checkup).")
    else:
        hardware_checkup(ser)
    old = None if a.keep_accel else disable_pointer_accel()
    try:
        eng = Engine(ser, a.debug)
        if a.log:
            eng.tel_file = open(a.log, "w", encoding="utf-8")
        try:
            eng.run()
        finally:
            if eng.tel_file:
                eng.tel_file.close()
    finally:
        restore_pointer_accel(old)


if __name__ == "__main__":
    main()
