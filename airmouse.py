import argparse
import ctypes
import sys
import time
import serial
import serial.tools.list_ports

user32 = ctypes.windll.user32
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010

# Virtual-Key codes for Windows shortcuts
VK_CONTROL = 0x11
VK_MENU = 0x12   # Alt
VK_SHIFT = 0x10
VK_LWIN = 0x5B
VK_LEFT = 0x25
VK_RIGHT = 0x27
VK_W = 0x57

# Keyboard click testing keys (correct Windows VK codes)
VK_OEM_PERIOD = 0xBE   # '.' and '>' key -> Left Click
VK_OEM_2 = 0xBF        # '/' and '?' key -> Right Click


def find_esp32_port() -> str | None:
    ports = list(serial.tools.list_ports.comports())
    keywords = ("cp210", "ch340", "ch910", "usb serial", "uart", "silicon labs")
    for p in ports:
        desc = f"{p.description} {p.manufacturer or ''}".lower()
        if any(k in desc for k in keywords):
            return p.device
    return ports[0].device if len(ports) == 1 else None


def press_combo(keys: list[int]) -> None:
    for k in keys:
        user32.keybd_event(k, 0, 0, 0)
    time.sleep(0.05)
    for k in reversed(keys):
        user32.keybd_event(k, 0, 2, 0)


def main() -> None:
    parser = argparse.ArgumentParser(description="Wearable Air-Mouse Serial HID Bridge")
    parser.add_argument("-p", "--port", help="Explicit COM port (e.g., COM12)")
    parser.add_argument("-b", "--baud", type=int, default=115200, help="Baud rate (default: 115200)")
    args = parser.parse_args()

    port = args.port or find_esp32_port()
    if not port:
        available = [f"{p.device} ({p.description})" for p in serial.tools.list_ports.comports()]
        print("Could not auto-detect ESP32 COM port.")
        print("Available ports:", available or "None")
        print("Re-run with: python airmouse.py --port COMx")
        sys.exit(1)

    print(f"Connecting to {port} at {args.baud} baud...")
    # timeout=0.01 eliminates serial buffer lag by returning immediately
    ser = serial.Serial(port, args.baud, timeout=0.01)
    # Flush stale serial buffer bytes on connect so startup boot noise is discarded
    ser.reset_input_buffer()
    time.sleep(0.2)  # Wait for the ESP32 boot settle period (~400 ms)
    print("Air-Mouse active! Move sensor to control cursor. Press Ctrl+C to exit.")

    frame_count = 0
    prev_l, prev_r = 0, 0
    # Keyboard click-test state (tracks hold across console frames without GUI message loop)
    kb_l = 0  # 0 = up, 1 = pressed held, 2 = just released
    kb_r = 0  # 0 = up, 1 = pressed held, 2 = just released
    # ESP32 button state tracking (combined with keyboard hold)
    esp_l_held = False  # from last drained frame
    esp_r_held = False  # from last drained frame
    try:
        while True:
            # --- Zero-lag serial drain: read ALL backlogged frames in one iteration ---
            total_dx = 0
            total_dy = 0
            dx_last = 0
            dy_last = 0
            l_last = 0
            r_last = 0
            gest_last = 0
            # Drain every currently available byte/line from the serial buffer
            while ser.in_waiting:
                raw = ser.readline()  # consume each framed line
                line = raw.decode("utf-8", errors="ignore").strip()
                if not line or line in ("READY", "ERR:NO_MPU"):
                    if line == "ERR:NO_MPU":
                        print("[WARNING] ESP32 reported MPU6050 not detected on I2C!")
                    continue
                parts = line.split(",")
                if len(parts) != 5:
                    continue
                try:
                    dx, dy, l, r, gest = map(int, parts)
                except ValueError:
                    continue
                total_dx += dx
                total_dy += dy
                dx_last = dx
                dy_last = dy
                l_last = l
                r_last = r
                gest_last = gest

            # Issue ONE mouse movement event with accumulated deltas per iteration
            # so the cursor never lags behind your hand
            if total_dx != 0 or total_dy != 0:
                user32.mouse_event(MOUSEEVENTF_MOVE, total_dx, total_dy, 0, 0)

            # --- Combine keyboard click-test state with ESP32 button states ---
            # Read keyboard hold state via GetAsyncKeyState (works in console apps)
            if user32.GetAsyncKeyState(VK_OEM_PERIOD) & 0x8000:
                kb_l = 1  # key is held down
            else:
                # key was just released
                if kb_l == 1:
                    kb_l = 2  # mark as released
                    user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
                if kb_l >= 2:
                    kb_l = 0  # reset after processed

            # Right click: active if keyboard / key is held (kb_r)
            if user32.GetAsyncKeyState(VK_OEM_2) & 0x8000:
                kb_r = 1  # key is held down
            else:
                # key was just released
                if kb_r == 1:
                    kb_r = 2  # mark as released
                    user32.mouse_event(MOUSEEVENTF_RIGHTUP, 0, 0, 0, 0)
                if kb_r >= 2:
                    kb_r = 0  # reset after processed

            # Combined left click: keyboard hold OR last ESP32 button state
            # Since USE_BTN_LEFT=false in firmware, we rely on keyboard hold for now
            # but the framework combines both: left_active = kb_l or esp_l_held
            left_active = kb_l | (1 if esp_l_held else 0)
            right_active = kb_r | (1 if esp_r_held else 0)

            if left_active != prev_l:
                user32.mouse_event(MOUSEEVENTF_LEFTDOWN if left_active else MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
                prev_l = left_active

            if right_active != prev_r:
                user32.mouse_event(MOUSEEVENTF_RIGHTDOWN if right_active else MOUSEEVENTF_RIGHTUP, 0, 0, 0, 0)
                prev_r = right_active

            # Gesture handling using the last read gesture from the drained frames
            if gest_last == 1:
                # Double-flick -> Ctrl + Alt + Shift + W (AutoHotkey v2 workflow trigger)
                press_combo([VK_CONTROL, VK_MENU, VK_SHIFT, VK_W])
            elif gest_last == 2:
                # Right-hold + Left flick -> Snap window left (Win + Left)
                press_combo([VK_LWIN, VK_LEFT])
            elif gest_last == 3:
                # Right-hold + Right flick -> Snap window right (Win + Right)
                press_combo([VK_LWIN, VK_RIGHT])

            # Update ESP32 held state for next iteration
            esp_l_held = bool(l_last)
            esp_r_held = bool(r_last)

    except KeyboardInterrupt:
        print("\nStopping Air-Mouse bridge...")
    finally:
        if prev_l:
            user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
        if prev_r:
            user32.mouse_event(MOUSEEVENTF_RIGHTUP, 0, 0, 0, 0)
        ser.close()


if __name__ == "__main__":
    main()