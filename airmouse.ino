#include <Wire.h>

// --- Pin Definitions ---
const int PAUSE_PIN = 18; // SPDT switch to GND (LOW = Paused)
const int BTN_LEFT  = 19; // Tactile Left-Click to GND
const int BTN_RIGHT = 23; // Tactile Right-Click to GND
const int FLEX_PIN  = 34; // Analog Flex Sensor (ADC1) with 10k pull-down

// --- Flex Sensor Config ---
const bool USE_FLEX_CLICK = false; // Set true once flex sensor + 10k resistor are wired
const int  FLEX_THRESHOLD = 2100;

// --- Cursor Feel & Filtering (tuned for ±500 deg/s gyro scale) ---
const int   DEADZONE    = 130;   // ~2 deg/s tremor cutoff
const float SENSITIVITY = 250.0; // Sweet spot: slightly calmer than original 320, reaches all corners
const float EMA_ALPHA   = 0.50;  // Snappy smoothing without lag
const int   AXIS_X_SIGN = -1;    // Flip between -1 and 1 if Left/Right is inverted
const int   AXIS_Y_SIGN = 1;     // Flip between -1 and 1 if Up/Down is inverted

// --- Gesture Thresholds (at ±500 deg/s: 22000 ≈ 335 deg/s intentional snap) ---
const long          FLICK_THRESH   = 22000;
const unsigned long DEBOUNCE_MS    = 35;
const unsigned long BOOT_SETTLE_MS = 400;

byte mpuAddr = 0;
long baseGx = 0, baseGy = 0, baseGz = 0;
float smoothGx = 0, smoothGz = 0;
unsigned long bootTime = 0, lastFlick = 0, lastCooldown = 0;

int stableLeft = 0, lastRawLeft = 0;
unsigned long lastLeftChange = 0;
int stableRight = 0, lastRawRight = 0;
unsigned long lastRightChange = 0;

bool readGyro(int16_t &gx, int16_t &gy, int16_t &gz) {
  Wire.beginTransmission(mpuAddr);
  Wire.write(0x43);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom(mpuAddr, (uint8_t)6, (uint8_t)true) != 6) return false;
  gx = Wire.read() << 8 | Wire.read();
  gy = Wire.read() << 8 | Wire.read();
  gz = Wire.read() << 8 | Wire.read();
  return true;
}

void setup() {
  Serial.begin(115200);
  pinMode(PAUSE_PIN, INPUT_PULLUP);
  pinMode(BTN_LEFT, INPUT_PULLUP);
  pinMode(BTN_RIGHT, INPUT_PULLUP);

  Wire.begin(21, 22);
  Wire.setClock(100000); // 100 kHz for higher noise immunity on long jumpers
  delay(250);

  for (byte addr = 0x68; addr <= 0x69; addr++) {
    Wire.beginTransmission(addr);
    if (Wire.endTransmission() == 0) {
      mpuAddr = addr;
      break;
    }
  }

  if (mpuAddr == 0) {
    Serial.println("ERR:NO_MPU");
    return;
  }

  // Wake MPU6050
  Wire.beginTransmission(mpuAddr);
  Wire.write(0x6B);
  Wire.write(0);
  Wire.endTransmission(true);

  // Set Gyro Full-Scale Range to ±500 deg/s (0x08 -> 65.5 LSB/deg/s)
  Wire.beginTransmission(mpuAddr);
  Wire.write(0x1B);
  Wire.write(0x08);
  Wire.endTransmission(true);

  // Enable internal 44 Hz Low-Pass Filter (reduces mechanical vibration)
  Wire.beginTransmission(mpuAddr);
  Wire.write(0x1A);
  Wire.write(0x03);
  Wire.endTransmission(true);

  Serial.println("CALIBRATING");
  delay(500); // Gives user half a second to hold hand still

  int16_t gx, gy, gz;
  int validSamples = 0;
  for (int i = 0; i < 250; i++) {
    if (readGyro(gx, gy, gz)) {
      baseGx += gx;
      baseGy += gy;
      baseGz += gz;
      validSamples++;
    }
    delay(2);
  }
  if (validSamples > 0) {
    baseGx /= validSamples;
    baseGy /= validSamples;
    baseGz /= validSamples;
  }

  bootTime = millis();
  Serial.println("READY");
}

int applyPrecisionCurve(float rawDelta, int deadzone, float sensitivity, int sign) {
  float mag = abs(rawDelta);
  if (mag <= deadzone) return 0;
  float effective = mag - deadzone;
  float normalized = effective / sensitivity;
  // Precise 1:1 on slow finger moves, accelerates smoothly on wide sweeps to reach edges
  float curved = normalized * (0.85f + 0.45f * min(normalized / 10.0f, 2.0f));
  int out = (int)round(curved);
  if (out == 0 && effective > deadzone * 0.4f) out = 1;
  return (rawDelta > 0 ? 1 : -1) * sign * out;
}

void loop() {
  if (mpuAddr == 0) {
    Serial.println("ERR:NO_MPU");
    delay(1000);
    return;
  }

  if (digitalRead(PAUSE_PIN) == LOW) {
    smoothGx = 0;
    smoothGz = 0;
    Serial.println("0,0,0,0,0");
    delay(20);
    return;
  }

  int16_t rawGx, rawGy, rawGz;
  if (!readGyro(rawGx, rawGy, rawGz)) {
    delay(8);
    return; // Skip dropped I2C frame instead of slamming cursor to corner
  }

  float gx = (float)(rawGx - baseGx);
  float gz = (float)(rawGz - baseGz);

  smoothGx = EMA_ALPHA * gx + (1.0f - EMA_ALPHA) * smoothGx;
  smoothGz = EMA_ALPHA * gz + (1.0f - EMA_ALPHA) * smoothGz;

  int rawL = (digitalRead(BTN_LEFT) == LOW) ? 1 : 0;
  if (USE_FLEX_CLICK && analogRead(FLEX_PIN) > FLEX_THRESHOLD) {
    rawL = 1;
  }
  int rawR = (digitalRead(BTN_RIGHT) == LOW) ? 1 : 0;

  if (millis() - bootTime < BOOT_SETTLE_MS) {
    rawL = 0;
    rawR = 0;
  }

  if (rawL != lastRawLeft) { lastLeftChange = millis(); lastRawLeft = rawL; }
  if ((millis() - lastLeftChange) > DEBOUNCE_MS) { stableLeft = rawL; }

  if (rawR != lastRawRight) { lastRightChange = millis(); lastRawRight = rawR; }
  if ((millis() - lastRightChange) > DEBOUNCE_MS) { stableRight = rawR; }

  int gesture = 0;
  if (stableRight == 1 && (millis() - lastCooldown > 700)) {
    if (gz > FLICK_THRESH)       { gesture = 2; lastCooldown = millis(); }
    else if (gz < -FLICK_THRESH) { gesture = 3; lastCooldown = millis(); }
  } else if (stableRight == 0 && (millis() - lastCooldown > 1800)) {
    if (abs(gz) > FLICK_THRESH && (millis() - lastFlick > 180)) {
      if (millis() - lastFlick < 550) {
        gesture = 1;
        lastCooldown = millis();
      }
      lastFlick = millis();
    }
  }

  int dx = applyPrecisionCurve(smoothGz, DEADZONE, SENSITIVITY, AXIS_X_SIGN);
  int dy = applyPrecisionCurve(smoothGx, DEADZONE, SENSITIVITY, AXIS_Y_SIGN);

  Serial.print(dx); Serial.print(',');
  Serial.print(dy); Serial.print(',');
  Serial.print(stableLeft); Serial.print(',');
  Serial.print(stableRight); Serial.print(',');
  Serial.println(gesture);

  delay(8);
}