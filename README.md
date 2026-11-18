# Wearable Gesture-Controlled Air-Mouse 🖱️
**SPPU Design Thinking and IDEA Lab (DTIL) Project - Phase 1 Prototype**

This repository contains the firmware and PC-side automation scripts for an ergonomic, zero-lag, wearable Air-Mouse. Designed to prevent RSI (Carpal Tunnel) by translating wrist tilts (MPU6050) into cursor movement and finger taps into clicks.

### Hardware Architecture (Split Design)
* **Hip-Mounted Control Box:** Arduino Pro Micro (ATmega32U4) for native USB HID mouse emulation.
* **Hand-Mounted Sensor Array:** MPU6050 (6-axis IMU) and tactile microswitches.
* **Wiring:** I2C routing via multi-core CAT6 arm loom.

### Directory Structure
* `/firmware` - C++ code for the Arduino Pro Micro (`Mouse.h` and I2C sensor fusion)
* `/pc_software` - Python scripts for the double-flick workflow launcher
* `/cad_models` - (WIP) 3D print files for the hip enclosure
