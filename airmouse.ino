#include <Wire.h>

// ================================================================
// Pin Definitions
// ================================================================
const int SDA_PIN = 21;
const int SCL_PIN = 22;
const int PAUSE_PIN = 18; // SPDT switch to GND (LOW = Paused)
const int BTN_RIGHT = 23; // Tactile Right-Click to GND
const int FLEX_PIN = 34;  // Analog Flex Sensor (ADC1) + 10k pull-down to GND

// ================================================================
// Feature Toggles (documented in compare.md architecture)
// ================================================================
const bool USE_FLEX_CLICK = false; // Set true once flex sensor + 10k resistor are wired
const int  FLEX_THRESHOLD = 2100; // Adjust after checking analogRead(34)

// ================================================================
// Cursor Feel (200 Hz equivalent via 6 ms loop, tuned from compare.md)
// ================================================================
const int   DEADZONE    = 110;   // ~1.7 deg/s tremor cutoff
const float SENSITIVITY = 320.0; // Live-adjustable via [ and ] hotkeys
const float EMA_ALPHA   = 0.45;  // Low-pass smoothing (0.1 = heavy, 1.0 = raw)
const int   AXIS_X_SIGN = -1;    // Flip between -1 and 1 if Left/Right inverted
const int   AXIS_Y_SIGN = 1;     // Flip between -1 and 1 if Up/Down inverted

// ================================================================
// Gesture & Debounce (from kushagra-baranwal/AirMouse compare.md)
// ================================================================
const long          FLICK_THRESH   = 23000;
const unsigned long DEBOUNCE_MS    = 35;
const unsigned long BOOT_SETTLE_MS = 400;

// ================================================================
// MPU6050 Register Map Constants
// ================================================================
const byte PWR_MGMT_1 = 0x6B;
const byte PWR_MGMT_2 = 0x6C;
const byte GYRO_CFG   = 0x1B; // Full-Scale Range selection
const byte ACCEL_CFG  = 0x1C; // Accelerometer Full-Scale Range selection
const byte DLPF_1A    = 0x1A; // Low-Pass Filter configuration

// ================================================================
// State Variables
// ================================================================
byte mpuAddr = 0;
long baseGx = 0, baseGy = 0, baseGz = 0;
float smoothGx = 0, smoothGz = 0;
float remX = 0, remY = 0; // Sub-pixel fractional accumulators
unsigned long bootTime = 0, lastFlick = 0, lastCooldown = 0;

int stableLeft = 0, lastRawLeft = 0;
unsigned long lastLeftChange = 0;
int stableRight = 0, lastRawRight = 0;
unsigned long lastRightChange = 0;
bool cursorPaused = false;

// ================================================================
// readGyro : I2C burst read 0x3B→0x42, return true if 14 bytes obtained
// ================================================================
bool readGyro(int16_t &ax, int16_t &ay, int16_t &az, int16_t &gx, int16_t &gy, int16_t &gz) {
  Wire.beginTransmission(mpuAddr);
  Wire.write(0x3B); // Start at ACCEL_XOUT_H
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom(mpuAddr, (byte)14, (byte)true) != 14) return false;
  ax = Wire.read() << 8 | Wire.read();
  ay = Wire.read() << 8 | Wire.read();
  az = Wire.read() << 8 | Wire.read();
  // temp bytes skipped (2 bytes)
  gx = Wire.read() << 8 | Wire.read();
  gy = Wire.read() << 8 | Wire.read();
  gz = Wire.read() << 8 | Wire.read();
  return true;
}

// ================================================================
// applyPrecisionCurve : quadratic boost for natural feel
// ================================================================
float applyPrecisionCurve(float rawDelta, int deadzone, float sensitivity, int sign) {
  float mag = abs(rawDelta);
  if (mag <= deadzone) return 0.0f;
  float effective = mag - deadzone;
  float normalized = effective / sensitivity;
  // Quadratic: slow moves stay precise, fast sweeps accelerate to edges
  float curved = normalized * (0.85f + 0.40f * min(normalized / 10.0f, 2.0f));
  int out = (int)round(curved);
  if (out == 0 && effective > deadzone * 0.4f) out = 1;
  return (rawDelta > 0 ? 1.0f : -1.0f) * sign * out;
}

// ================================================================
// setup
// ================================================================
void setup() {
  Serial.begin(115200);

  pinMode(PAUSE_PIN, INPUT_PULLUP);
  pinMode(BTN_RIGHT, INPUT_PULLUP);

  Wire.begin(SDA_PIN, SCL_PIN);
  Wire.setClock(400000); // 400 kHz Fast I2C for low-latency reads

  // Auto-detect MPU6050 at 0x68 or 0x69
  mpuAddr = 0;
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
  Wire.write(PWR_MGMT_1);
  Wire.write(0x00);
  Wire.endTransmission(true);

  // Set Gyro Full-Scale Range to ±500 deg/s (0x08 → 65.5 LSB/deg/s)
  Wire.beginTransmission(mpuAddr);
  Wire.write(GYRO_CFG);
  Wire.write(0x08);
  Wire.endTransmission(true);

  // Set Accel Full-Scale Range to ±2g (0x00 → 16384 LSB/g)
  Wire.beginTransmission(mpuAddr);
  Wire.write(ACCEL_CFG);
  Wire.write(0x00);
  Wire.endTransmission(true);

  // Set DLPF to 44 Hz (0x03 → 44 Hz bandwidth)
  Wire.beginTransmission(mpuAddr);
  Wire.write(DLPF_1A);
  Wire.write(0x03);
  Wire.endTransmission(true);

  // Calibrate resting bias (keep hand still for ~0.4s)
  int16_t gx, gy, gz, ax, ay, az;
  int validSamples = 0;
  Serial.println("CALIBRATING");
  delay(400); // Give user time to hold hand still
  for (int i = 0; i < 200; i++) {
    if (readGyro(ax, ay, az, gx, gy, gz)) {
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

// ================================================================
// loop
// ================================================================
void loop() {
  if (mpuAddr == 0) {
    Serial.println("ERR:NO_MPU");
    delay(1000);
    return;
  }

  // Hardware pause switch active
  if (digitalRead(PAUSE_PIN) == LOW) {
    smoothGx = 0;
    smoothGz = 0;
    remX = 0;
    remY = 0;
    cursorPaused = true;
    // Send zeros while paused
    Serial.print("0,0,0,0,0,0,0,0,0\n");
    delay(6); // ~166 Hz rate even when paused
    return;
  }
  cursorPaused = false;

  int16_t ax, ay, az, gx, gy, gz;
  if (!readGyro(ax, ay, az, gx, gy, gz)) {
    delay(5);
    return; // Skip frame on I2C drop instead of slamming cursor
  }

  // --- Read GPIO / ADC ---
  int flexVal = analogRead(FLEX_PIN);
  int btnR    = (digitalRead(BTN_RIGHT) == LOW) ? 1 : 0;

  // --- Raw gyro bias removal ---
  float rgx = (float)(gx - baseGx);
  float gy_ = (float)(gy - baseGy);
  float gz_ = (float)(gz - baseGz);

  // --- EMA smoothing ---
  smoothGx = EMA_ALPHA * rgx + (1.0f - EMA_ALPHA) * smoothGx;
  smoothGz = EMA_ALPHA * gz_ + (1.0f - EMA_ALPHA) * smoothGz;

  // --- Sub-pixel accumulation (prevents truncation stutter) ---
  remX += applyPrecisionCurve(smoothGz, DEADZONE, SENSITIVITY, AXIS_X_SIGN);
  remY += applyPrecisionCurve(smoothGx, DEADZONE, SENSITIVITY, AXIS_Y_SIGN);

  int dx = (int)trunc(remX);
  int dy = (int)trunc(remY);
  remX -= dx;
  remY -= dy;

  // --- Button logic (BTN_LEFT disabled; USE_FLEX_CLICK gated) ---
  // BTN_LEFT intentionally disabled to prevent stuck breadboard switch clicks
  // Right button from GPIO 23
  int rawL = 0; // USE_BTN_LEFT ? ((digitalRead(BTN_LEFT) == LOW) ? 1 : 0) : 0;
  if (USE_FLEX_CLICK && flexVal > FLEX_THRESHOLD) rawL = 1;
  int rawR = btnR;

  // --- Boot settle guard (prevents startup click glitch) ---
  if (millis() - bootTime < BOOT_SETTLE_MS) {
    rawL = 0;
    rawR = 0;
  }

  // --- Debounced buttons ---
  if (rawL != lastRawLeft) { lastLeftChange = millis(); lastRawLeft = rawL; }
  if ((millis() - lastLeftChange) > DEBOUNCE_MS) { stableLeft = rawL; }

  if (rawR != lastRawRight) { lastRightChange = millis(); lastRawRight = rawR; }
  if ((millis() - lastRightChange) > DEBOUNCE_MS) { stableRight = rawR; }

  // --- Gesture handling (from compare.md kushagra-baranwal analysis) ---
  int gesture = 0; // 1=DoubleFlick, 2=SnapLeft, 3=SnapRight
  if (stableRight == 1 && (millis() - lastCooldown > 700)) {
    if (gz_ > FLICK_THRESH)       { gesture = 2; lastCooldown = millis(); }
    else if (gz_ < -FLICK_THRESH) { gesture = 3; lastCooldown = millis(); }
  } else if (stableRight == 0 && (millis() - lastCooldown > 1800)) {
    if (abs(gz_) > FLICK_THRESH && (millis() - lastFlick > 180)) {
      if (millis() - lastFlick < 550) {
        gesture = 1;
        lastCooldown = millis();
      }
      lastFlick = millis();
    }
  }

  // --- Output CSV: ax,ay,az,gx,gy,gz,flexVal,btnR,paused ---
  Serial.print(ax); Serial.print(',');
  Serial.print(ay); Serial.print(',');
  Serial.print(az); Serial.print(',');
  Serial.print(gx); Serial.print(',');
  Serial.print(gy); Serial.print(',');
  Serial.print(gz); Serial.print(',');
  Serial.print(flexVal); Serial.print(',');
  Serial.print(stableRight); Serial.print(',');
  Serial.println(cursorPaused ? 1 : 0);

  delay(6); // ~166 Hz update rate
}