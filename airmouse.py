"""Wearable Air-Mouse host bridge (Windows).
ESP32 streams: ax,ay,az,gx,gy,gz,flexVal,btnR,paused  (115200 baud)
Gyro range +-500 dps -> 65.5 LSB/dps. Accel +-2g -> 16384 LSB/g.
"""
import argparse, ctypes, math, sys, time
import serial, serial.tools.list_ports

user32 = ctypes.windll.user32
MOVE, LDOWN, LUP, RDOWN, RUP = 0x0001, 0x0002, 0x0004, 0x0008, 0x0010
VK_CTRL, VK_ALT, VK_SHIFT, VK_LWIN, VK_LEFT, VK_RIGHT, VK_W = 0x11, 0x12, 0x10, 0x5B, 0x25, 0x27, 0x57
VK_PERIOD, VK_SLASH, VK_LBR, VK_RBR = 0xBE, 0xBF, 0xDB, 0xDD
VK_F5, VK_F6, VK_F7, VK_F8, VK_F11, VK_F12, VK_ESC = 0x74, 0x75, 0x76, 0x77, 0x7A, 0x7B, 0x1B

GYRO_LSB = 65.5
ACC_LSB = 16384.0
FRAME_DT = 0.0065          # firmware loop ~ 6 ms + I2C time
DEADZONE_DPS = 2.0         # tremor cutoff (deg/s)
EMA_ALPHA = 0.45
GRAV_ALPHA = 0.02
HOLD_MS = 180
FLICK_DPS = 350.0          # snap / double-flick threshold
SNAP_COOLDOWN = 0.7
DFLICK_WINDOW = 0.55
FLEX_THRESHOLD = 2100


class Cfg:
    gain = 25.0            # pixels per degree of rotation ([ and ] change it)
    inv_x = False          # F11
    inv_y = False          # F12
    fwd_axis = 1           # F7: which sensor axis points along the fingers (1=Y, 0=X)
    use_flex = False       # F6


def down(vk):
    return (user32.GetAsyncKeyState(vk) & 0x8000) != 0


def combo(keys):
    for k in keys:
        user32.keybd_event(k, 0, 0, 0)
    time.sleep(0.02)
    for k in reversed(keys):
        user32.keybd_event(k, 0, 2, 0)


class Edge:
    """Rising-edge detector for hotkeys."""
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


class Engine:
    def __init__(self, ser):
        self.ser = ser
        self.buf = b""
        self.bias = [0.0, 0.0, 0.0]
        self.grav = [0.0, 0.0, 1.0]
        self.sm = [0.0, 0.0, 0.0]
        self.remx = self.remy = 0.0
        self.left_state = "IDLE"      # IDLE / PENDING / DRAGGING
        self.left_t = 0.0
        self.left_down = False
        self.right_held = False
        self.right_gesture = False
        self.last_snap = 0.0
        self.last_flick = 0.0
        self.flick_armed = True
        self.was_paused = False
        self.edge = Edge()
        self.last_frame = None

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
            f = parse(ln.decode("ascii", "ignore").strip())
            if f:
                out.append(f)
        return out

    def calibrate(self, n_frames=120, timeout=6.0):
        print("Calibrating - keep the hand STILL and at your relaxed resting pose...")
        self.ser.reset_input_buffer()
        self.buf = b""
        gs, accs = [], []
        t0 = time.time()
        while len(gs) < n_frames and time.time() - t0 < timeout:
            for f in self.frames():
                if f[8] == 1:
                    continue
                gs.append(f[3:6])
                accs.append(f[0:3])
            time.sleep(0.005)
        if len(gs) < 20:
            print("!! No valid frames. Close Arduino Serial Monitor, check wiring/COM port, and that the pause switch is OFF.")
            sys.exit(1)
        self.bias = [sum(g[i] for g in gs) / len(gs) for i in range(3)]
        a = [sum(x[i] for x in accs) / len(accs) / ACC_LSB for i in range(3)]
        g = norm3(a)
        if g:
            self.grav = g
        self.sm = [0.0, 0.0, 0.0]
        self.remx = self.remy = 0.0
        print(f"Calibrated on {len(gs)} frames. gyro bias={['%.0f' % b for b in self.bias]} grav={['%.2f' % x for x in self.grav]}")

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

    # ---------- per-frame ----------
    def process(self, f, now):
        ax, ay, az, gx, gy, gz, flex, btn_r, paused = f
        if paused:
            if not self.was_paused:
                self.release_all()
                self.left_state = "IDLE"
            self.was_paused = True
            self.sm = [0.0, 0.0, 0.0]
            self.remx = self.remy = 0.0
            return 0, 0
        self.was_paused = False

        # gravity vector: only trust accel when ~1 g
        a = [ax / ACC_LSB, ay / ACC_LSB, az / ACC_LSB]
        mag = math.sqrt(dot(a, a))
        if 0.85 < mag < 1.15:
            for i in range(3):
                self.grav[i] += GRAV_ALPHA * (a[i] - self.grav[i])
            g = norm3(self.grav)
            if g:
                self.grav = g

        # bias removed gyro in deg/s
        w = [(gx - self.bias[0]) / GYRO_LSB, (gy - self.bias[1]) / GYRO_LSB, (gz - self.bias[2]) / GYRO_LSB]
        for i in range(3):
            self.sm[i] += EMA_ALPHA * (w[i] - self.sm[i])

        # tilt-independent decomposition
        fwd = [0.0, 1.0, 0.0] if Cfg.fwd_axis == 1 else [1.0, 0.0, 0.0]
        right = norm3(cross(fwd, self.grav))
        if right is None:
            right = [1.0, 0.0, 0.0]
        om_h = dot(self.sm, self.grav)    # sweep left/right (rotation about vertical)
        om_v = dot(self.sm, right)        # nod up/down
        if Cfg.inv_x:
            om_h = -om_h
        if Cfg.inv_y:
            om_v = -om_v

        # flick / gestures use un-smoothed horizontal rate
        raw_h = dot(w, self.grav)
        self.gestures(raw_h, btn_r, now)

        # buttons
        self.buttons(btn_r, flex, now)

        # frozen while a click is pending (prevents click-drift)
        if self.left_state == "PENDING" or self.right_held:
            self.remx = self.remy = 0.0
            return 0, 0

        def shape(o):
            m = abs(o)
            if m < DEADZONE_DPS:
                return 0.0
            m -= DEADZONE_DPS
            boost = 1.0 + min(m / 150.0, 1.0)      # gentle acceleration
            return math.copysign(m * boost, o)

        self.remx += shape(om_h) * Cfg.gain * FRAME_DT
        self.remy += shape(om_v) * Cfg.gain * FRAME_DT
        dx, dy = math.trunc(self.remx), math.trunc(self.remy)
        self.remx -= dx
        self.remy -= dy
        return dx, dy

    def buttons(self, btn_r, flex, now):
        # left: keyboard '.' or flex
        left_in = down(VK_PERIOD) or (Cfg.use_flex and flex > FLEX_THRESHOLD)
        if self.left_state == "IDLE":
            if left_in:
                self.left_state, self.left_t = "PENDING", now
        elif self.left_state == "PENDING":
            if not left_in:                       # short press = click
                self.set_left(True)
                self.set_left(False)
                self.left_state = "IDLE"
            elif now - self.left_t > HOLD_MS / 1000.0:
                self.set_left(True)               # long press = drag
                self.left_state = "DRAGGING"
        elif self.left_state == "DRAGGING":
            if not left_in:
                self.set_left(False)
                self.left_state = "IDLE"

        # right: ESP32 button or '/'. Plain press+release = right click; with flick = snap
        right_in = bool(btn_r) or down(VK_SLASH)
        if right_in and not self.right_held:
            self.right_held = True
            self.right_gesture = False
        elif not right_in and self.right_held:
            self.right_held = False
            if not self.right_gesture:
                user32.mouse_event(RDOWN, 0, 0, 0, 0)
                user32.mouse_event(RUP, 0, 0, 0, 0)

    def gestures(self, raw_h, btn_r, now):
        strong = abs(raw_h) > FLICK_DPS
        if not strong:
            self.flick_armed = True
            return
        if not self.flick_armed:
            return
        self.flick_armed = False
        if now - self.last_snap < SNAP_COOLDOWN:
            return
        right_in = bool(btn_r) or down(VK_SLASH)
        if right_in:
            self.right_gesture = True
            combo([VK_LWIN, VK_LEFT] if raw_h > 0 else [VK_LWIN, VK_RIGHT])
            self.last_snap = now
        else:
            if now - self.last_flick < DFLICK_WINDOW:
                combo([VK_CTRL, VK_ALT, VK_SHIFT, VK_W])
                self.last_snap = now
                self.last_flick = 0
            else:
                self.last_flick = now

    def hotkeys(self):
        e = self.edge
        if e.hit(VK_F6):
            Cfg.use_flex = not Cfg.use_flex
            print(f"\n[FLEX CLICK] {'ON' if Cfg.use_flex else 'OFF'}")
        if e.hit(VK_F7):
            Cfg.fwd_axis = 1 - Cfg.fwd_axis
            print(f"\n[FWD AXIS] {'Y' if Cfg.fwd_axis else 'X'}")
        if e.hit(VK_F11):
            Cfg.inv_x = not Cfg.inv_x
            print(f"\n[INVERT X] {Cfg.inv_x}")
        if e.hit(VK_F12):
            Cfg.inv_y = not Cfg.inv_y
            print(f"\n[INVERT Y] {Cfg.inv_y}")
        if e.hit(VK_LBR):
            Cfg.gain = max(3.0, Cfg.gain - 3.0)
            print(f"\n[GAIN] {Cfg.gain:.0f} px/deg")
        if e.hit(VK_RBR):
            Cfg.gain = min(120.0, Cfg.gain + 3.0)
            print(f"\n[GAIN] {Cfg.gain:.0f} px/deg")
        if e.hit(VK_F8):
            self.release_all()
            self.calibrate(80)

    def run(self):
        self.calibrate()
        print("RUNNING. F7 swap axis | F11/F12 invert X/Y | [ ] sensitivity | F8 recal | F6 flex | '.' left | '/' right | Ctrl+C exit")
        try:
            while True:
                tx = ty = 0
                now = time.monotonic()
                for f in self.frames():
                    dx, dy = self.process(f, now)
                    tx += dx
                    ty += dy
                    self.last_frame = f
                if tx or ty:
                    user32.mouse_event(MOVE, tx, ty, 0, 0)
                self.hotkeys()
                time.sleep(0.002)
        except KeyboardInterrupt:
            pass
        finally:
            self.release_all()
            self.ser.close()
            print("\nClean exit.")


def find_port(explicit):
    ports = list(serial.tools.list_ports.comports())
    if explicit:
        return explicit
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
    a = ap.parse_args()
    ser = serial.Serial(find_port(a.port), a.baud, timeout=0)
    time.sleep(2.0)        # ESP32 auto-resets on open; wait for its boot + calibration
    Engine(ser).run()


if __name__ == "__main__":
    main()
