#include <Wire.h>

// --- Pin Definitions ---
const int PAUSE_PIN = 18; // SPDT switch to GND (LOW = Paused)
const int BTN_LEFT  = 19; // Tactile Left-Click to GND (backup / digital)
const int BTN_RIGHT = 23; // Tactile Right-Click to GND
const int FLEX_PIN  = 34; // Analog Flex Sensor (ADC1) with 10k pull-down to GND

// --- Flex Sensor Config ---
const bool USE_FLEX_CLICK = false; // Set true once flex sensor + 10k resistor are wired
const int  FLEX_THRESHOLD = 2100;  // Adjust after checking analogRead(34)

// --- Cursor Feel & Filtering ---
const int   DEADZONE     = 450;    // Suppresses hand micro-tremor
const float SENSITIVITY  = 1150.0; // Higher = calmer, more controllable cursor
const float EMA_ALPHA    = 0.35;   // Low-pass smoothing (0.1 = heavy smooth, 1.0 = raw)
const int   AXIS_X_SIGN  = -1;     // Flip between -1 and 1 if Left/Right is inverted
const int   AXIS_Y_SIGN  = 1;      // Flip between -1 and 1 if Up/Down is inverted

// --- Gesture Thresholds ---
const long          FLICK_THRESH   = 29500; // Requires intentional snap (~225 deg/s)
const unsigned long DEBOUNCE_MS    = 35;
const unsigned long BOOT_SETTLE_MS = 400;   // Prevents startup click glitch

byte mpuAddr = 0;
long baseGx = 0, baseGy = 0, baseGz = 0;
float smoothGx = 0, smoothGz = 0;
unsigned long bootTime = 0, lastFlick = 0, lastCooldown = 0;

// Debounce state
int stableLeft = 0, lastRawLeft = 0;
unsigned long lastLeftChange = 0;
int stableRight = 0, lastRawRight = 0;
unsigned long lastRightChange = 0;

void readGyro(int16_t &gx, int16_t &gy, int16_t &gz) {
  Wire.beginTransmission(mpuAddr);
  Wire.write(0x43);
  Wire.endTransmission(false);
  Wire.requestFrom(mpuAddr, (uint8_t)6, (uint8_t)true);
  gx = Wire.read() << 8 | Wire.read();
  gy = Wire.read() << 8 | Wire.read();
  gz = Wire.read() << 8 | Wire.read();
}

void setup() {
  Serial.begin(115200);
  pinMode(PAUSE_PIN, INPUT_PULLUP);
  pinMode(BTN_LEFT, INPUT_PULLUP);
  pinMode(BTN_RIGHT, INPUT_PULLUP);

  Wire.begin(21, 22);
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

  Wire.beginTransmission(mpuAddr);
  Wire.write(0x6B);
  Wire.write(0); // Wake MPU6050
  Wire.endTransmission(true);
  delay(150);

  // Calibrate resting bias (keep hand still for ~0.5s)
  int16_t gx, gy, gz;
  for (int i = 0; i < 250; i++) {
    readGyro(gx, gy, gz);
    baseGx += gx;
    baseGy += gy;
    baseGz += gz;
    delay(2);
  }
  baseGx /= 250;
  baseGy /= 250;
  baseGz /= 250;

  bootTime = millis();
  Serial.println("READY");
}

int applyPrecisionCurve(float rawDelta, int deadzone, float sensitivity, int sign) {
  float mag = abs(rawDelta);
  if (mag <= deadzone) return 0;
  float effective = mag - deadzone;
  float normalized = effective / sensitivity;
  // Subtle quadratic boost: slow movements stay ultra-precise, fast sweeps cover screen
  float curved = normalized * (0.65f + 0.35f * min(normalized / 12.0f, 1.5f));
  int out = (int)round(curved);
  if (out == 0 && effective > deadzone * 0.5f) out = 1;
  return (rawDelta > 0 ? 1 : -1) * sign * out;
}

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
    Serial.println("0,0,0,0,0");
    delay(20);
    return;
  }

  int16_t rawGx, rawGy, rawGz;
  readGyro(rawGx, rawGy, rawGz);

  float gx = (float)(rawGx - baseGx);
  float gz = (float)(rawGz - baseGz);

  // Exponential Moving Average (EMA) smoothing
  smoothGx = EMA_ALPHA * gx + (1.0f - EMA_ALPHA) * smoothGx;
  smoothGz = EMA_ALPHA * gz + (1.0f - EMA_ALPHA) * smoothGz;

  // Debounced digital buttons (suppressed during BOOT_SETTLE_MS)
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

  // Intentional snap gestures
  int gesture = 0; // 1=DoubleFlick, 2=SnapLeft, 3=SnapRight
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