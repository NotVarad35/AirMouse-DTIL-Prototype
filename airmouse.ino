#include <Wire.h>

const int PAUSE_PIN = 18; // Optional SPDT switch to GND
const int BTN_LEFT  = 19; // Optional Left click / button to GND
const int BTN_RIGHT = 23; // Optional Right click to GND

const int   DEADZONE     = 260;
const float SENSITIVITY  = 320.0;
const long  FLICK_THRESH = 22000;

byte mpuAddr = 0;
long baseGx = 0, baseGy = 0, baseGz = 0;
unsigned long lastFlick = 0, lastCooldown = 0;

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
  delay(200);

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
  delay(100);

  // Calibrate resting drift (keep sensor still for 0.4s)
  int16_t gx, gy, gz;
  for (int i = 0; i < 200; i++) {
    readGyro(gx, gy, gz);
    baseGx += gx;
    baseGy += gy;
    baseGz += gz;
    delay(2);
  }
  baseGx /= 200;
  baseGy /= 200;
  baseGz /= 200;
  Serial.println("READY");
}

void loop() {
  if (mpuAddr == 0) {
    Serial.println("ERR:NO_MPU");
    delay(1000);
    return;
  }

  if (digitalRead(PAUSE_PIN) == LOW) {
    delay(20);
    return;
  }

  int16_t rawGx, rawGy, rawGz;
  readGyro(rawGx, rawGy, rawGz);

  long gx = rawGx - baseGx;
  long gy = rawGy - baseGy;
  long gz = rawGz - baseGz;

  int left  = (digitalRead(BTN_LEFT) == LOW) ? 1 : 0;
  int right = (digitalRead(BTN_RIGHT) == LOW) ? 1 : 0;
  int gesture = 0; // 1=DoubleFlick, 2=SnapLeft, 3=SnapRight

  if (right == 1 && (millis() - lastCooldown > 600)) {
    if (gz > FLICK_THRESH)       { gesture = 2; lastCooldown = millis(); }
    else if (gz < -FLICK_THRESH) { gesture = 3; lastCooldown = millis(); }
  } else if (right == 0 && (millis() - lastCooldown > 1500)) {
    if (abs(gz) > FLICK_THRESH && (millis() - lastFlick > 150)) {
      if (millis() - lastFlick < 600) {
        gesture = 1;
        lastCooldown = millis();
      }
      lastFlick = millis();
    }
  }

  int dx = (abs(gz) > DEADZONE) ? (int)(-gz / SENSITIVITY) : 0;
  int dy = (abs(gx) > DEADZONE) ? (int)(gx / SENSITIVITY) : 0;

  Serial.print(dx); Serial.print(',');
  Serial.print(dy); Serial.print(',');
  Serial.print(left); Serial.print(',');
  Serial.print(right); Serial.print(',');
  Serial.println(gesture);

  delay(8);
}