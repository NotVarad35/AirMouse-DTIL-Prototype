// ================================================================
// Wearable Air-Mouse streamer  (ESP32 Dev Module + MPU6050)
//
// This firmware only STREAMS raw sensor data. All cursor math,
// calibration and clicking happens in airmouse.py on the PC.
//
// Serial: 115200 baud, one line per frame, 9 integers:
//   ax,ay,az,gx,gy,gz,flex,btnR,paused
//   ax..az : raw accel counts (+-2 g  -> 16384 LSB/g)
//   gx..gz : raw gyro counts  (+-500 dps -> 65.5 LSB/dps)
//   flex   : analogRead(34), 0..4095 (average of 4 reads)
//   btnR   : 1 = right button held (debounced)
//   paused : 1 = pause switch ON (GPIO18 LOW)
// Lines that start with "ERR" are diagnostics.
//
// Pins: SDA=21 SCL=22 | PAUSE=18 (LOW = paused) | BTN_R=23 | FLEX=34
// No external libraries needed. Tools > Board > "ESP32 Dev Module".
// ================================================================
#include <Wire.h>

const int SDA_PIN   = 21;
const int SCL_PIN   = 22;
const int PAUSE_PIN = 18;   // SPDT switch to GND, INPUT_PULLUP, LOW = paused
const int BTN_RIGHT = 23;   // tactile button to GND, INPUT_PULLUP
const int FLEX_PIN  = 34;   // flex divider + 10k pull-down (ADC1, input only)

const unsigned long FRAME_US  = 8000;  // 125 Hz fixed frame period
const uint8_t       STABLE_N  = 3;     // 3 equal reads in a row (24 ms) = debounced

// MPU6050 registers
const uint8_t REG_SMPLRT_DIV   = 0x19;
const uint8_t REG_CONFIG       = 0x1A;  // DLPF
const uint8_t REG_GYRO_CONFIG  = 0x1B;
const uint8_t REG_ACCEL_CONFIG = 0x1C;
const uint8_t REG_ACCEL_XOUT_H = 0x3B;
const uint8_t REG_PWR_MGMT_1   = 0x6B;
const uint8_t REG_WHO_AM_I     = 0x75;

uint8_t mpuAddr = 0;

// debounce state
bool    pauseStable = false, btnStable = false;
uint8_t pauseCnt = 0, btnCnt = 0;
unsigned long nextFrame = 0;
uint16_t i2cFails = 0;

// ---------------------------------------------------------------
bool writeReg(uint8_t reg, uint8_t val) {
  Wire.beginTransmission(mpuAddr);
  Wire.write(reg);
  Wire.write(val);
  return Wire.endTransmission(true) == 0;
}

bool initMPU() {
  // Full reset, then wake with the gyro-X PLL as clock (more stable than the
  // internal 8 MHz RC oscillator, which is what PWR_MGMT_1 = 0x00 selects).
  if (!writeReg(REG_PWR_MGMT_1, 0x80)) return false;   // DEVICE_RESET
  delay(100);
  if (!writeReg(REG_PWR_MGMT_1, 0x01)) return false;   // SLEEP=0, CLKSEL=1 (PLL X gyro)
  delay(10);
  bool ok = true;
  ok &= writeReg(REG_SMPLRT_DIV,   0x00);  // 1 kHz internal rate (DLPF on); we read the latest sample
  ok &= writeReg(REG_CONFIG,       0x03);  // DLPF ~44 Hz gyro / 42 Hz accel
  ok &= writeReg(REG_GYRO_CONFIG,  0x08);  // +-500 dps -> 65.5 LSB/dps
  ok &= writeReg(REG_ACCEL_CONFIG, 0x00);  // +-2 g    -> 16384 LSB/g
  delay(50);
  return ok;
}

// Burst read 14 bytes from 0x3B: AX AY AZ TEMP GX GY GZ (each = high byte, low byte).
// IMPORTANT: every Wire.read() is its own statement. Writing
//   Wire.read() << 8 | Wire.read()
// in one expression is unspecified-order in C++ and can swap the bytes.
bool readMPU(int16_t &ax, int16_t &ay, int16_t &az,
             int16_t &gx, int16_t &gy, int16_t &gz) {
  Wire.beginTransmission(mpuAddr);
  Wire.write(REG_ACCEL_XOUT_H);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom(mpuAddr, (byte)14, (byte)true) != 14) return false;  // same call signature your old sketch compiled with

  int16_t w[7];
  for (int i = 0; i < 7; i++) {
    int hi = Wire.read();
    int lo = Wire.read();
    if (hi < 0 || lo < 0) return false;
    w[i] = (int16_t)((hi << 8) | lo);
  }
  // w[3] is TEMPERATURE. It must be consumed, not used as gyro X.
  ax = w[0]; ay = w[1]; az = w[2];
  gx = w[4]; gy = w[5]; gz = w[6];

  // Floating / dead bus guard (all zeros or all 0xFFFF)
  if (ax == 0 && ay == 0 && az == 0) return false;
  if (ax == -1 && ay == -1 && az == -1 && gx == -1) return false;
  return true;
}

// same value 3 reads in a row before the output changes
void debounce(bool raw, bool &stable, uint8_t &cnt) {
  if (raw == stable) { cnt = 0; return; }
  if (++cnt >= STABLE_N) { stable = raw; cnt = 0; }
}

int readFlex() {
  int s = 0;
  for (int i = 0; i < 4; i++) s += analogRead(FLEX_PIN);
  return s / 4;
}

// ---------------------------------------------------------------
void setup() {
  Serial.begin(115200);
  pinMode(PAUSE_PIN, INPUT_PULLUP);
  pinMode(BTN_RIGHT, INPUT_PULLUP);

  Wire.begin(SDA_PIN, SCL_PIN);
  Wire.setClock(400000);
  Wire.setTimeOut(30);   // ms: never hang forever on a flexing/loose wire
  delay(300);

  for (uint8_t a = 0x68; a <= 0x69; a++) {
    Wire.beginTransmission(a);
    if (Wire.endTransmission() == 0) { mpuAddr = a; break; }
  }
  if (mpuAddr == 0) {
    while (true) {
      Serial.println("ERR:NO_MPU (check 3V3/GND/SDA=21/SCL=22)");
      delay(1000);
    }
  }
  if (!initMPU()) {
    while (true) {
      Serial.println("ERR:MPU_INIT_FAILED");
      delay(1000);
    }
  }

  // diagnostic only: genuine MPU6050 = 0x68 (some clones answer 0x70/0x72/0x98)
  Wire.beginTransmission(mpuAddr);
  Wire.write(REG_WHO_AM_I);
  Wire.endTransmission(false);
  Wire.requestFrom(mpuAddr, (byte)1, (byte)true);
  int who = Wire.available() ? Wire.read() : -1;
  Serial.print("INFO:MPU addr=0x");
  Serial.print(mpuAddr, HEX);
  Serial.print(" WHO_AM_I=0x");
  Serial.println(who, HEX);

  // start debounce state from the real pin levels
  pauseStable = (digitalRead(PAUSE_PIN) == LOW);
  btnStable   = (digitalRead(BTN_RIGHT) == LOW);
  nextFrame = micros() + FRAME_US;
}

void loop() {
  // fixed-rate pacing (no drift, unlike delay(6) + variable read time)
  long wait = (long)(nextFrame - micros());
  if (wait > 0) {
    if (wait > 1500) delay((wait - 1000) / 1000);
    while ((long)(nextFrame - micros()) > 0) { }
  }
  nextFrame += FRAME_US;
  if ((long)(micros() - nextFrame) > (long)(FRAME_US * 4)) nextFrame = micros() + FRAME_US;  // fell behind: resync

  debounce(digitalRead(PAUSE_PIN) == LOW, pauseStable, pauseCnt);
  debounce(digitalRead(BTN_RIGHT) == LOW, btnStable, btnCnt);

  char line[96];
  int n;

  if (pauseStable) {
    // paused = 1 in the LAST field (the old firmware sent 0 here, so the PC never saw the pause)
    n = snprintf(line, sizeof(line), "0,0,0,0,0,0,0,0,1\n");
    Serial.write((const uint8_t *)line, n);
    return;
  }

  int16_t ax, ay, az, gx, gy, gz;
  if (!readMPU(ax, ay, az, gx, gy, gz)) {
    // skip the frame (never send zeros as motion); try to recover after ~0.4 s of failures
    if (++i2cFails == 50) {
      Serial.println("ERR:I2C_READ (loose SDA/SCL/3V3/GND?) - re-initialising MPU");
      initMPU();
      i2cFails = 0;
    }
    return;
  }
  i2cFails = 0;

  n = snprintf(line, sizeof(line), "%d,%d,%d,%d,%d,%d,%d,%d,0\n",
               ax, ay, az, gx, gy, gz, readFlex(), btnStable ? 1 : 0);
  Serial.write((const uint8_t *)line, n);   // one write, fits the 256-byte TX buffer: never blocks
}
