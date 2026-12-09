#!/usr/bin/env python3
"""airmouse_gui.py - window front-end for the air mouse (no terminal needed).

Double-click it, or:  python airmouse_gui.py
Needs airmouse.py and backup_drive.py in the same folder, and the normal airmouse.ino firmware.

Mouse mode : Start / Stop, Recalibrate, Centre cursor, sensitivity sliders.
Game mode  : (top-right button) watches for Cyberpunk 2077 in the foreground and, only then, drives:
                 wrist tilt left / right -> A / D
                 tactile button (GPIO23) -> W (forward)
                 pause slide switch ON   -> the button sends S instead (reverse)
             Alt-tab away from the game and every key is released automatically.
"""
import ctypes
import math
import os
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk

import serial

import airmouse as am
import backup_drive as bd

GAME_EXE = "cyberpunk2077.exe"
DEFAULT_PORT = "COM5"


# ---------- foreground-window detection (Windows) ----------
def foreground_exe():
    try:
        u = ctypes.windll.user32
        k = ctypes.windll.kernel32
        hwnd = u.GetForegroundWindow()
        pid = ctypes.c_ulong()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        h = k.OpenProcess(0x1000, False, pid.value)     # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(520)
            size = ctypes.c_ulong(520)
            if k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                return os.path.basename(buf.value).lower()
        finally:
            k.CloseHandle(h)
    except Exception:
        pass
    return ""


class LogWriter:
    """Redirects print() from airmouse.py into the window's log box."""
    def __init__(self, q):
        self.q = q

    def write(self, s):
        if s:
            self.q.put(s)

    def flush(self):
        pass


class App:
    def __init__(self, root):
        self.root = root
        root.title("Air Mouse")
        root.geometry("520x560")
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.q = queue.Queue()
        self.thread = None
        self.engine = None
        self.mode = None            # None / "mouse" / "game"
        self.stop_evt = threading.Event()
        self.recal_evt = threading.Event()
        self.status_text = "Stopped"
        self.game_state = "-"
        self.pending_status = None
        self.old_accel = None
        self.connecting = False

        pad = {"padx": 10, "pady": 4}

        top = ttk.Frame(root)
        top.pack(fill="x", **pad)
        ttk.Label(top, text="Port").pack(side="left")
        self.port = tk.StringVar(value=DEFAULT_PORT)
        ttk.Entry(top, textvariable=self.port, width=8).pack(side="left", padx=6)
        self.game_btn = tk.Button(top, text="Game mode: OFF", width=16, command=self.toggle_game,
                                  bg="#444", fg="white", relief="raised")
        self.game_btn.pack(side="right")

        row = ttk.Frame(root)
        row.pack(fill="x", **pad)
        self.start_btn = ttk.Button(row, text="Start", command=self.toggle_mouse)
        self.start_btn.pack(side="left", padx=(0, 6))
        ttk.Button(row, text="Recalibrate", command=self.recalibrate).pack(side="left", padx=6)
        ttk.Button(row, text="Centre cursor", command=am.center_cursor).pack(side="left", padx=6)

        sl = ttk.LabelFrame(root, text="Mouse sensitivity")
        sl.pack(fill="x", **pad)
        self.gain = tk.DoubleVar(value=am.Cfg.gain)
        self.xb = tk.DoubleVar(value=am.Cfg.x_boost)
        self._slider(sl, "Overall (px/deg)", self.gain, 4, 40, self.on_gain)
        self._slider(sl, "Horizontal extra", self.xb, 0, 10, self.on_xb)
        opt = ttk.Frame(sl)
        opt.pack(fill="x", padx=6, pady=2)
        self.invx = tk.BooleanVar(value=am.Cfg.inv_x)
        self.invy = tk.BooleanVar(value=am.Cfg.inv_y)
        self.swap = tk.BooleanVar(value=bool(am.Cfg.fwd_axis))
        ttk.Checkbutton(opt, text="Invert X", variable=self.invx, command=self.on_opts).pack(side="left", padx=4)
        ttk.Checkbutton(opt, text="Invert Y", variable=self.invy, command=self.on_opts).pack(side="left", padx=4)
        ttk.Checkbutton(opt, text="Swap axis", variable=self.swap, command=self.on_opts).pack(side="left", padx=4)

        gm = ttk.LabelFrame(root, text="Game mode (Cyberpunk 2077)")
        gm.pack(fill="x", **pad)
        self.dead = tk.DoubleVar(value=8.0)
        self.full = tk.DoubleVar(value=35.0)
        self._slider(gm, "Steering dead zone (deg)", self.dead, 0, 25, None)
        self._slider(gm, "Full steering at (deg)", self.full, 15, 70, None)
        g2 = ttk.Frame(gm)
        g2.pack(fill="x", padx=6, pady=2)
        self.g_inv = tk.BooleanVar(value=False)
        self.g_swap = tk.BooleanVar(value=False)
        self.g_any = tk.BooleanVar(value=False)
        ttk.Checkbutton(g2, text="Invert steering", variable=self.g_inv).pack(side="left", padx=4)
        ttk.Checkbutton(g2, text="Swap steering axis", variable=self.g_swap).pack(side="left", padx=4)
        ttk.Checkbutton(g2, text="Drive in any window (test)", variable=self.g_any).pack(side="left", padx=4)
        ttk.Label(gm, text="Button = W (forward).  Slide switch ON = button becomes S (reverse).",
                  foreground="#555").pack(anchor="w", padx=8, pady=(0, 4))

        self.status = tk.StringVar(value="Stopped")
        ttk.Label(root, textvariable=self.status, font=("Segoe UI", 10, "bold")).pack(anchor="w", **pad)
        self.log = tk.Text(root, height=10, state="disabled", bg="#111", fg="#ddd", font=("Consolas", 9))
        self.log.pack(fill="both", expand=True, **pad)

        self.pump()

    # ---------- small helpers ----------
    def _slider(self, parent, label, var, lo, hi, cb):
        f = ttk.Frame(parent)
        f.pack(fill="x", padx=6, pady=1)
        ttk.Label(f, text=label, width=24).pack(side="left")
        val = ttk.Label(f, width=5)
        val.pack(side="right")

        def changed(_=None):
            val.config(text=f"{var.get():.1f}")
            if cb:
                cb()
        ttk.Scale(f, from_=lo, to=hi, variable=var, command=changed).pack(side="left", fill="x", expand=True)
        changed()

    def on_gain(self):
        am.Cfg.gain = float(self.gain.get())

    def on_xb(self):
        am.Cfg.x_boost = float(self.xb.get())

    def on_opts(self):
        am.Cfg.inv_x, am.Cfg.inv_y = self.invx.get(), self.invy.get()
        am.Cfg.fwd_axis = 1 if self.swap.get() else 0

    def say(self, s):
        self.q.put(s + "\n")

    def set_status(self, s):
        self.pending_status = s

    def pump(self):
        try:
            while True:
                s = self.q.get_nowait()
                self.log.config(state="normal")
                self.log.insert("end", s)
                self.log.see("end")
                self.log.config(state="disabled")
        except queue.Empty:
            pass
        if self.pending_status is not None:
            self.status.set(self.pending_status)
            self.pending_status = None
        if self.thread is not None and not self.thread.is_alive():
            self.thread = None
            self.mode = None
            self.start_btn.config(text="Start")
            self.game_btn.config(text="Game mode: OFF", bg="#444")
            self.status.set("Stopped")
        self.root.after(80, self.pump)

    # ---------- start / stop ----------
    def stop_all(self):
        if self.thread is None:
            return
        self.stop_evt.set()
        if self.engine is not None:
            self.engine.stop_flag = True
        self.thread.join(timeout=4.0)
        self.thread = None
        self.mode = None
        self.engine = None

    def toggle_mouse(self):
        if self.connecting:
            self.say("Still connecting - wait a moment before clicking again.")
            return
        if self.mode == "mouse":
            self.stop_all()
            self.start_btn.config(text="Start")
            self.status.set("Stopped")
            return
        self.stop_all()
        self.start(self.mouse_worker, "mouse")
        self.start_btn.config(text="Stop")
        self.game_btn.config(text="Game mode: OFF", bg="#444")

    def toggle_game(self):
        if self.connecting:
            self.say("Still connecting - wait for 'Game mode on' before clicking again.")
            return
        if self.mode == "game":
            self.stop_all()
            self.game_btn.config(text="Game mode: OFF", bg="#444")
            self.status.set("Stopped")
            return
        self.stop_all()
        self.start(self.game_worker, "game")
        self.start_btn.config(text="Start")
        self.game_btn.config(text="Game mode: ON", bg="#1a7f37")

    def start(self, target, mode):
        self.stop_evt.clear()
        self.mode = mode
        self.thread = threading.Thread(target=target, daemon=True)
        self.thread.start()

    def recalibrate(self):
        if self.mode == "mouse" and self.engine is not None:
            self.engine.recal_req = True
        elif self.mode == "game":
            self.recal_evt.set()

    def on_close(self):
        self.stop_all()
        self.root.destroy()

    # ---------- workers ----------
    def open_port(self, timeout=0):
        port = self.port.get().strip() or DEFAULT_PORT
        try:
            ser = serial.Serial(port, 115200, timeout=timeout)
        except serial.SerialException as e:
            self.say(f"Could not open {port}: {e}")
            self.say("Close the Arduino Serial Monitor and any other airmouse window, then try again.")
            self.set_status(f"Cannot open {port}")
            return None
        self.say(f"Opened {port}. Waiting 2.5 s for the ESP32 to boot (hold still)...")
        self.set_status("Connecting...")
        self.connecting = True
        time.sleep(2.5)
        self.connecting = False
        return ser

    def mouse_worker(self):
        old_out = sys.stdout
        sys.stdout = LogWriter(self.q)
        ser = None
        try:
            ser = self.open_port()
            if ser is None:
                return
            self.old_accel = am.disable_pointer_accel()
            self.engine = am.Engine(ser, False)
            self.set_status("Calibrating - hold still in your relaxed pose")
            am.center_cursor()
            self.engine.countdown(3)
            try:
                self.engine.calibrate()
            except SystemExit:
                self.say("Calibration failed - is the MPU connected? Press Start to retry.")
                self.set_status("Calibration failed")
                return
            self.engine.t_start = time.monotonic()
            self.set_status("Running (mouse mode)")
            self.engine.run_loop_only = True
            self.run_engine_loop()
        except Exception as e:
            self.say(f"Error: {e}")
        finally:
            am.restore_pointer_accel(self.old_accel)
            self.old_accel = None
            try:
                if ser:
                    ser.close()
            except Exception:
                pass
            sys.stdout = old_out

    def run_engine_loop(self):
        """Same loop as Engine.run() minus the calibration it already did."""
        e = self.engine
        no_data = False
        try:
            while not e.stop_flag:
                if e.recal_req:
                    e.recal_req = False
                    self.set_status("Recalibrating - hold still")
                    e.release_all()
                    am.center_cursor()
                    e.countdown(3)
                    e.calibrate(fatal=False)
                    self.set_status("Running (mouse mode)")
                tx = ty = 0
                now = time.monotonic()
                for f in e.frames():
                    dx, dy = e.process(f, now)
                    tx += dx
                    ty += dy
                tx = max(-am.MAX_STEP, min(am.MAX_STEP, tx))
                ty = max(-am.MAX_STEP, min(am.MAX_STEP, ty))
                if tx or ty:
                    am.user32.mouse_event(am.MOVE, tx, ty, 0, 0)
                if now - e.last_rx > 0.5:
                    if not no_data:
                        self.say("No data from the ESP32 - clicks released.")
                        self.set_status("No data from ESP32")
                        no_data = True
                    e.release_all()
                elif no_data:
                    no_data = False
                    self.set_status("Running (mouse mode)")
                e.hotkeys()
                time.sleep(0.002)
        except serial.SerialException as ex:
            self.say(f"Serial error: {ex}")
        finally:
            e.release_all()

    def game_worker(self):
        keys = bd.Keys(False)
        ser = None
        try:
            ser = self.open_port(timeout=0.02)
            if ser is None:
                return
            ser.reset_input_buffer()
            base = None
            cal = []
            cal_t0 = None
            nframes = 0
            t_diag = time.monotonic()
            buf = b""
            last_rx = time.monotonic()
            t_pwm = time.monotonic()
            last_game_check = 0.0
            in_game = False
            last_state = ""
            self.say("Game mode on. Hold a neutral pose for the first 1.5 s.")
            self.set_status("Calibrating neutral pose...")
            while not self.stop_evt.is_set():
                now = time.monotonic()
                if self.recal_evt.is_set():
                    self.recal_evt.clear()
                    base, cal, cal_t0 = None, [], None
                    keys.release_all()
                    self.set_status("Calibrating neutral pose...")
                try:
                    buf += ser.read(256)
                except serial.SerialException as ex:
                    self.say(f"Serial error: {ex}")
                    break
                f = None
                while b"\n" in buf:
                    raw, buf = buf.split(b"\n", 1)
                    text = raw.decode("ascii", "ignore").strip()
                    if text and (text[0].isdigit() or text[0] == "-"):
                        fr = bd.parse(text)
                        if fr:
                            f = fr
                if now - last_game_check > 0.3:
                    last_game_check = now
                    in_game = self.g_any.get() or foreground_exe() == GAME_EXE
                if f is None:
                    if base is None and now - t_diag > 2.0:
                        t_diag = now
                        self.say(f"Waiting for sensor frames... got {nframes} so far. If this stays 0: replug USB, close other programs using COM5.")
                    if now - last_rx > bd.SILENCE_S:
                        keys.release_all()
                        self.set_status("No data from ESP32")
                    time.sleep(0.005)
                    continue
                last_rx = now
                nframes += 1
                ang = bd.tilt_deg(f, self.g_swap.get(), self.g_inv.get())
                if base is None:
                    if cal_t0 is None:
                        cal_t0 = now
                        self.say("Sensor data is arriving - hold your neutral pose for 1.5 s...")
                    if f["ax"] or f["ay"] or f["az"]:
                        cal.append(ang)
                    if now - cal_t0 >= bd.CAL_S and cal:
                        base = sum(cal) / len(cal)
                        self.say(f"Neutral set ({base:.1f} deg, {len(cal)} frames).")
                        self.set_status("Game mode armed - click into Cyberpunk")
                    continue
                if not in_game:
                    keys.release_all()
                    self.set_status("Game mode armed - start Cyberpunk and click into the game window")
                    last_state = ""
                    continue
                rel = ang - base
                dead, full = self.dead.get(), self.full.get()
                mag = abs(rel)
                steer = 0.0
                if mag > dead:
                    steer = math.copysign(min(1.0, (mag - dead) / max(1.0, full - dead)), rel)
                phase = ((now - t_pwm) % bd.PWM_PERIOD) / bd.PWM_PERIOD
                keys.set(bd.KEY_LEFT, steer < 0 and phase < abs(steer))
                keys.set(bd.KEY_RIGHT, steer > 0 and phase < abs(steer))
                btn = bool(f["btn"])
                reverse = bool(f["paused"])
                keys.set(bd.KEY_GAS, btn and not reverse)
                keys.set(bd.KEY_BRAKE, btn and reverse)
                state = ("A" if steer < 0 else "D" if steer > 0 else "-") + (
                    " S" if btn and reverse else " W" if btn else "")
                if state != last_state:
                    last_state = state
                    self.set_status(f"DRIVING  keys: {state}   (switch {'ON = reverse' if reverse else 'OFF = forward'})")
        except Exception as e:
            self.say(f"Error: {e}")
        finally:
            keys.release_all()
            try:
                if ser:
                    ser.close()
            except Exception:
                pass
            self.say("Game mode stopped, all keys released.")


def main():
    if sys.platform != "win32":
        print("The window version is Windows-only.")
        sys.exit(1)
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
