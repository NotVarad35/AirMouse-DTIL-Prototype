/*
  all_components_test.ino - bench test firmware for every part of the air mouse.

  Pair it with all_components_test.py on the PC. This sketch does NOT move the
  cursor. It only reports what each part is doing, 10 times per second:

    MPU-6050     found? address, WHO_AM_I, accel, gyro, temperature
    Flex sensor  raw ADC value on GPIO 34 (the PC script turns it into ohms)
    Button       GPIO 23, INPUT_PULLUP, pressed = LOW
    Pause switch GPIO 18, INPUT_PULLUP, LOW = lever toward the GND pin

  Serial output, 115200 baud, one line per report:
    D,ok,addr,who,ax,ay,az,gx,gy,gz,temp_x100,flex,btn,btn_edges,sw,sw_edges
  plus INFO / ERR / SCAN lines when something needs attention.

  Upload with: Board = ESP32 Dev Module. Close the Serial Monitor before running
  the Python script, only one program can use the COM port.
*/
#include <Wire.h>

static const int SDA_PIN  = 21;
static const int SCL_PIN  = 22;
static const int FLEX_PIN = 34;
static const int BTN_PIN  = 23;
static const int SW_PIN   = 18;

static const uint32_t I2C_HZ    = 100000;  // slow and safe for jumper wires; raise later if you want
static const uint32_t REPORT_MS = 100;
static const uint32_t RETRY_MS  = 1000;

static uint8_t mpuAddr   = 0;   // 0 = not found
static uint8_t whoAmI    = 0;
static uint8_t failCount = 0;

struct Deb {
  uint8_t  pin;
  bool     stable;   // debounced state, true = LOW (pressed / toward GND)
  bool     last;
  uint8_t  n;
  uint32_t edges;    // every debounced change counts as one edge
};

static Deb btn = {BTN_PIN, false, false, 0, 0};
static Deb sw  = {SW_PIN,  false, false, 0, 0};

static void debInit(Deb &d) {
  bool r = (digitalRead(d.pin) == LOW);
  d.stable = r;
  d.last = r;
  d.n = 0;
  d.edges = 0;
}

static void debUpdate(Deb &d) {
  bool r = (digitalRead(d.pin) == LOW);
  if (r == d.last) {
    if (d.n < 5) d.n++;
    if (d.n >= 5 && d.stable != r) {
      d.stable = r;
      d.edges++;
    }
  } else {
    d.last = r;
    d.n = 0;
  }
}

static bool writeReg(uint8_t reg, uint8_t val) {
  Wire.beginTransmission(mpuAddr);
  Wire.write(reg);
  Wire.write(val);
  return Wire.endTransmission() == 0;
}

static bool readRegs(uint8_t reg, uint8_t *buf, uint8_t n) {
  Wire.beginTransmission(mpuAddr);
  Wire.write(reg);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom((uint8_t)mpuAddr, (uint8_t)n) != n) return false;
  for (uint8_t i = 0; i < n; i++) buf[i] = Wire.read();
  return true;
}

static void scanBus() {
  Serial.print("SCAN:");
  int found = 0;
  for (uint8_t a = 1; a < 127; a++) {
    Wire.beginTransmission(a);
    if (Wire.endTransmission() == 0) {
      Serial.print(found ? ",0x" : "0x");
      Serial.print(a, HEX);
      found++;
    }
  }
  if (!found) Serial.print("none");
  Serial.println();
}

static bool detectMpu() {
  mpuAddr = 0;
  for (uint8_t a = 0x68; a <= 0x69; a++) {
    Wire.beginTransmission(a);
    if (Wire.endTransmission() == 0) {
      mpuAddr = a;
      break;
    }
  }
  if (!mpuAddr) return false;

  if (!readRegs(0x75, &whoAmI, 1)) {   // WHO_AM_I
    mpuAddr = 0;
    return false;
  }

  bool ok = writeReg(0x6B, 0x80);      // PWR_MGMT_1: reset
  delay(100);
  ok = writeReg(0x6B, 0x01) && ok;     // wake up, X-gyro clock
  delay(10);
  ok = writeReg(0x19, 0x00) && ok;     // SMPLRT_DIV
  ok = writeReg(0x1A, 0x03) && ok;     // CONFIG: 44 Hz low-pass
  ok = writeReg(0x1B, 0x08) && ok;     // GYRO_CONFIG: +-500 dps (65.5 LSB per dps)
  ok = writeReg(0x1C, 0x00) && ok;     // ACCEL_CONFIG: +-2 g (16384 LSB per g)
  delay(50);

  if (!ok) {
    Serial.println("ERR:MPU_INIT_FAILED");
    mpuAddr = 0;
    return false;
  }
  failCount = 0;
  Serial.print("INFO:MPU found at 0x");
  Serial.print(mpuAddr, HEX);
  Serial.print(" WHO_AM_I=0x");
  Serial.println(whoAmI, HEX);
  return true;
}

static int readFlex() {
  long s = 0;
  for (int i = 0; i < 8; i++) s += analogRead(FLEX_PIN);
  return (int)(s / 8);
}

void setup() {
  Serial.begin(115200);
  pinMode(BTN_PIN, INPUT_PULLUP);
  pinMode(SW_PIN, INPUT_PULLUP);
  pinMode(FLEX_PIN, INPUT);
  analogReadResolution(12);

  Wire.begin(SDA_PIN, SCL_PIN);
  Wire.setClock(I2C_HZ);
  Wire.setTimeOut(30);
  delay(300);

  debInit(btn);
  debInit(sw);

  Serial.println("INFO:all_components_test ready");
  if (!detectMpu()) {
    Serial.println("ERR:NO_MPU (check 3V3/GND, SDA=21, SCL=22)");
    scanBus();
  }
}

void loop() {
  static uint32_t lastReport = 0;
  static uint32_t lastRetry  = 0;
  uint32_t now = millis();

  debUpdate(btn);
  debUpdate(sw);

  if (!mpuAddr && now - lastRetry >= RETRY_MS) {
    lastRetry = now;
    if (!detectMpu()) {
      Serial.println("ERR:NO_MPU (check 3V3/GND, SDA=21, SCL=22)");
      scanBus();
    }
  }

  if (now - lastReport >= REPORT_MS) {
    lastReport = now;

    int16_t ax = 0, ay = 0, az = 0, gx = 0, gy = 0, gz = 0;
    long tempX100 = 0;
    int ok = 0;

    if (mpuAddr) {
      uint8_t b[14];
      if (readRegs(0x3B, b, 14)) {
        ax = (int16_t)((b[0] << 8) | b[1]);
        ay = (int16_t)((b[2] << 8) | b[3]);
        az = (int16_t)((b[4] << 8) | b[5]);
        int16_t t = (int16_t)((b[6] << 8) | b[7]);
        gx = (int16_t)((b[8] << 8) | b[9]);
        gy = (int16_t)((b[10] << 8) | b[11]);
        gz = (int16_t)((b[12] << 8) | b[13]);
        tempX100 = (long)t * 100 / 340 + 3653;   // degrees C x 100
        ok = 1;
        failCount = 0;
      } else if (++failCount >= 5) {
        Serial.println("ERR:I2C_READ (lost the MPU, retrying)");
        mpuAddr = 0;
        failCount = 0;
      }
    }

    int flex = readFlex();

    Serial.printf("D,%d,%u,%u,%d,%d,%d,%d,%d,%d,%ld,%d,%d,%lu,%d,%lu\n",
                  ok, (unsigned)mpuAddr, (unsigned)whoAmI,
                  (int)ax, (int)ay, (int)az, (int)gx, (int)gy, (int)gz,
                  tempX100, flex,
                  btn.stable ? 1 : 0, (unsigned long)btn.edges,
                  sw.stable ? 1 : 0, (unsigned long)sw.edges);
  }

  delay(1);
}
