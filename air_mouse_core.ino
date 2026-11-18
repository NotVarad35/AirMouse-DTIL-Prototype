/*
 * DTIL Air-Mouse Core Firmware (Phase 1)
 * Hardware: Arduino Pro Micro (ATmega32U4) + MPU6050 + Tactile Buttons
 */

#include <Wire.h>
#include <Mouse.h>

// --- PIN DEFINITIONS (Frugal Tactile Button Pivot) ---
const int LEFT_CLICK_PIN = 2;
const int RIGHT_CLICK_PIN = 3;
const int PAUSE_SWITCH_PIN = 4; // Physical switch on the hand

// MPU6050 I2C Address
const int MPU_ADDR = 0x68;

void setup() {
  Serial.begin(115200);
  
  // Initialize I2C for MPU6050
  Wire.begin();
  Wire.beginTransmission(MPU_ADDR);
  Wire.write(0x6B); // Power management register
  Wire.write(0);    // Wake up MPU6050
  Wire.endTransmission(true);

  // Setup Button Pins with internal pull-up resistors (No external resistors needed!)
  pinMode(LEFT_CLICK_PIN, INPUT_PULLUP);
  pinMode(RIGHT_CLICK_PIN, INPUT_PULLUP);
  pinMode(PAUSE_SWITCH_PIN, INPUT_PULLUP);

  // Take control of the PC mouse
  Mouse.begin();
  Serial.println("Air-Mouse Hardware Initialized. Ready for gestures.");
}

void loop() {
  // 1. Check Hardware Pause Switch
  if (digitalRead(PAUSE_SWITCH_PIN) == LOW) {
    // Switch is OFF: Freeze cursor so user can type on keyboard
    return; 
  }

  // 2. Read Tactile Buttons (Active LOW)
  bool leftClick = (digitalRead(LEFT_CLICK_PIN) == LOW);
  bool rightClick = (digitalRead(RIGHT_CLICK_PIN) == LOW);

  // Execute Left Click
  if (leftClick && !Mouse.isPressed(MOUSE_LEFT)) {
    Mouse.press(MOUSE_LEFT);
  } else if (!leftClick && Mouse.isPressed(MOUSE_LEFT)) {
    Mouse.release(MOUSE_LEFT);
  }

  // Execute Right Click
  if (rightClick && !Mouse.isPressed(MOUSE_RIGHT)) {
    Mouse.press(MOUSE_RIGHT);
  } else if (!rightClick && Mouse.isPressed(MOUSE_RIGHT)) {
    Mouse.release(MOUSE_RIGHT);
  }

  // 3. TODO: MPU6050 Sensor Fusion & Kalman Filtering
  // (Gyro X/Y raw data will be mapped to deltaX and deltaY here)
  int deltaX = 0; 
  int deltaY = 0;

  // Move the cursor
  Mouse.move(deltaX, deltaY, 0);

  // Small delay for stability
  delay(10);
}
