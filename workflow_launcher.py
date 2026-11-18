"""
Air-Mouse PC Automation Script
Listens for the 'DOUBLE_FLICK' gesture from the Arduino via Serial
and automatically opens the user's workflow.
"""

import serial
import time
import subprocess
import webbrowser

# Configure this to your Arduino's COM port
ARDUINO_PORT = 'COM3' 
BAUD_RATE = 115200

def launch_workflow():
    print("[*] Gesture Detected! Launching DTIL Workflow...")
    # Open browser tabs
    webbrowser.open('https://github.com')
    webbrowser.open('https://chat.google.com')
    # Open VS Code (or Neovim terminal)
    subprocess.Popen(['code'])

def main():
    print(f"Connecting to Air-Mouse on {ARDUINO_PORT}...")
    try:
        ser = serial.Serial(ARDUINO_PORT, BAUD_RATE, timeout=1)
        print("Connected. Listening for accelerometer spike gestures...")
        
        while True:
            if ser.in_waiting > 0:
                line = ser.readline().decode('utf-8').strip()
                if line == "GESTURE:DOUBLE_FLICK":
                    launch_workflow()
                    time.sleep(2) # Cooldown to prevent spamming
                    
    except Exception as e:
        print(f"Hardware Error: {e}")
        print("Please check USB connection and try again.")

if __name__ == "__main__":
    main()
