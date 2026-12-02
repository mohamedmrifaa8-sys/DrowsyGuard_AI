#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <SoftwareSerial.h>
#include "MAX30105.h"
#include <stdlib.h>
#include <string.h>
#include <math.h>

// =====================================
// 1. OLED DISPLAY
// =====================================

#define SCREEN_WIDTH 128
#define SCREEN_HEIGHT 64

Adafruit_SSD1306 display(
  SCREEN_WIDTH,
  SCREEN_HEIGHT,
  &Wire,
  -1,
  400000UL,
  400000UL
);

// =====================================
// 2. BLUETOOTH HC-05
// =====================================

SoftwareSerial bt(10, 11);

// D10 = RX
// D11 = TX

// =====================================
// 3. JOYSTICK
// =====================================

const int joyX = A0;
const int joyY = A1;

char movement = 'S';

int joyCenterX = 512;
int joyCenterY = 512;

char candidateMovement = 'S';
byte movementCount = 0;

const int JOY_THRESHOLD = 170;
const byte JOY_STABLE_COUNT = 3;

// =====================================
// 4. CAMERA COMMUNICATION
// =====================================

// ESP32-CAM GPIO13 TX -> Nano D0 RX

char alertState = 'N';

bool pendingD = false;

unsigned long lastPyRx = 0;
unsigned long lastAlertSend = 0;

const unsigned long PY_TIMEOUT = 5000;

// =====================================
// 5. HEART SENSOR MAX30102
// =====================================

MAX30105 sensor;

bool sensorOK = false;

float irBaseline = 0;
float filteredSignal = 0;
float previousSignal = 0;
float signalAmplitude = 0;
float threshold = 0;

int bpm = 0;
long lastIR = 0;

int warmupCount = 0;

bool signalInitialized = false;
bool beatArmed = false;

unsigned long lastPeakTime = 0;
unsigned long lastSample = 0;

const unsigned long SAMPLE_INTERVAL = 10;

const int WARMUP_SAMPLES = 30;

const float BASELINE_FAST = 0.20;
const float BASELINE_ALPHA = 0.02;
const float FILTER_ALPHA = 0.30;

// =====================================
// 6. BLUETOOTH DATA
// =====================================

float pitch = 0;
float roll = 0;

char btBuffer[32];
byte btIndex = 0;

// =====================================
// 7. GENERAL TIMERS
// =====================================

unsigned long lastSend = 0;
unsigned long lastDisplay = 0;

// =====================================
// 8. RESET HEART RATE
// =====================================

void resetHeartRate() {

  bpm = 0;
  lastPeakTime = 0;

  signalInitialized = false;
  beatArmed = false;

  irBaseline = 0;
  filteredSignal = 0;
  previousSignal = 0;

  signalAmplitude = 0;
  threshold = 0;

  warmupCount = 0;
}

// =====================================
// 9. JOYSTICK CALIBRATION
// =====================================

void calibrateJoystick() {

  long sumX = 0;
  long sumY = 0;

  movement = 'S';

  candidateMovement = 'S';

  movementCount = 0;

  // Keep joystick centered during calibration

  delay(1000);

  for (int i = 0; i < 50; i++) {

    sumX += analogRead(joyX);
    sumY += analogRead(joyY);

    delay(5);
  }

  joyCenterX = sumX / 50;
  joyCenterY = sumY / 50;

  movement = 'S';

  candidateMovement = 'S';

  movementCount = 0;
}

// =====================================
// 10. CAMERA STATE UPDATE
// =====================================

void setCameraState(char state) {

  if (state == 'n') state = 'N';

  if (state == '0' ||
      state == '1' ||
      state == '2' ||
      state == '3' ||
      state == 'N') {

    if (alertState != state) {

      alertState = state;

      lastAlertSend = 0;
    }

    lastPyRx = millis();
  }
}

// =====================================
// 11. READ CAMERA
// =====================================

void readCamera() {

  while (Serial.available() > 0) {

    char c = Serial.read();

    if (c == '\r' || c == '\n' ||
        c == ' ' || c == '\t') {
      continue;
    }

    if (pendingD) {

      pendingD = false;

      if (c == '0') {
        setCameraState('0');
      }
      else if (c == '1') {
        setCameraState('1');
      }
      else if (c == '2') {
        setCameraState('2');
      }
      else if (c == '3') {
        setCameraState('3');
      }
      else if (c == 'N' || c == 'n') {
        setCameraState('N');
      }

      continue;
    }

    if (c == 'D' || c == 'd') {

      pendingD = true;

      continue;
    }

    setCameraState(c);
  }

  // Camera timeout

  if (millis() - lastPyRx > PY_TIMEOUT) {

    if (alertState != 'N') {

      alertState = 'N';

      lastAlertSend = 0;
    }
  }
}

// =====================================
// 12. SEND CAMERA ALERT TO CAR
// =====================================

void sendAlert() {

  if (lastAlertSend == 0 ||
      millis() - lastAlertSend >= 500) {

    lastAlertSend = millis();

    bt.write(alertState);
  }
}

// =====================================
// 13. READ BLUETOOTH
// =====================================

void readBluetooth() {

  while (bt.available() > 0) {

    char c = bt.read();

    if (c == '\n' || c == '\r') {

      if (btIndex > 0) {

        btBuffer[btIndex] = '\0';

        if (btBuffer[0] == 'T') {

          char *comma = strchr(
            btBuffer, ','
          );

          if (comma != NULL) {

            *comma = '\0';

            pitch = atof(btBuffer + 1);

            roll = atof(comma + 1);
          }
        }

        btIndex = 0;
      }
    }

    else if (btIndex < sizeof(btBuffer) - 1) {

      btBuffer[btIndex++] = c;
    }

    else {

      btIndex = 0;
    }
  }
}

// =====================================
// 14. READ JOYSTICK - IMPROVED
// =====================================

void readJoystick() {

  long sumX = 0;
  long sumY = 0;

  // Read multiple samples

  for (int i = 0; i < 8; i++) {

    sumX += analogRead(joyX);
    sumY += analogRead(joyY);
  }

  int x = sumX / 8;
  int y = sumY / 8;

  // Difference from calibrated center

  int dx = x - joyCenterX;
  int dy = y - joyCenterY;

  char newMovement = 'S';

  // Direction detection
  // Original direction mapping preserved

  if (dy < -JOY_THRESHOLD) {

    newMovement = 'L';
  }

  else if (dy > JOY_THRESHOLD) {

    newMovement = 'R';
  }

  else if (dx < -JOY_THRESHOLD) {

    newMovement = 'F';
  }

  else if (dx > JOY_THRESHOLD) {

    newMovement = 'B';
  }

  else {

    newMovement = 'S';
  }

  // Stability filter

  if (newMovement == candidateMovement) {

    if (movementCount < JOY_STABLE_COUNT) {

      movementCount++;
    }
  }

  else {

    candidateMovement = newMovement;

    movementCount = 1;
  }

  // Update only after stable readings

  if (movementCount >= JOY_STABLE_COUNT) {

    movement = candidateMovement;
  }
}

// =====================================
// 15. SEND MOVEMENT
// =====================================

void sendMovement() {

  if (millis() - lastSend >= 40) {

    lastSend = millis();

    bt.println(movement);
  }
}

// =====================================
// 16. READ HEART RATE
// =====================================

void readHeartRate() {

  if (!sensorOK) return;

  unsigned long now = millis();

  if (now - lastSample < SAMPLE_INTERVAL)
    return;

  lastSample = now;

  long irValue = sensor.getIR();

  lastIR = irValue;

  if (irValue < 50000) {

    resetHeartRate();

    return;
  }

  if (!signalInitialized) {

    irBaseline = irValue;

    filteredSignal = 0;
    previousSignal = 0;

    signalAmplitude = 0;

    warmupCount = 0;

    signalInitialized = true;

    return;
  }

  float alpha =
    (warmupCount < WARMUP_SAMPLES)
    ? BASELINE_FAST
    : BASELINE_ALPHA;

  irBaseline +=
    alpha * (irValue - irBaseline);

  float acSignal = irValue - irBaseline;

  filteredSignal +=
    FILTER_ALPHA *
    (acSignal - filteredSignal);

  if (warmupCount < WARMUP_SAMPLES) {

    warmupCount++;

    signalAmplitude = 0;

    previousSignal = filteredSignal;

    return;
  }

  float currentAmplitude =
    fabs(filteredSignal);

  if (currentAmplitude > signalAmplitude) {

    signalAmplitude +=
      0.35 *
      (currentAmplitude - signalAmplitude);
  }

  else {

    signalAmplitude *= 0.98;
  }

  threshold = signalAmplitude * 0.35;

  if (threshold < 15)
    threshold = 15;

  if (filteredSignal < -threshold)
    beatArmed = true;

  if (beatArmed &&
      previousSignal <= threshold &&
      filteredSignal > threshold) {

    if (lastPeakTime == 0 ||
        now - lastPeakTime >= 300) {

      if (lastPeakTime != 0) {

        unsigned long interval =
          now - lastPeakTime;

        if (interval >= 300 &&
            interval <= 2000) {

          int newBPM =
            60000UL / interval;

          if (newBPM >= 40 &&
              newBPM <= 200) {

            if (bpm == 0) {

              bpm = newBPM;
            }

            else {

              bpm =
                (bpm * 2 + newBPM) / 3;
            }
          }
        }
      }

      lastPeakTime = now;

      beatArmed = false;
    }
  }

  previousSignal = filteredSignal;

  if (lastPeakTime > 0 &&
      now - lastPeakTime > 3000) {

    bpm = 0;

    lastPeakTime = 0;

    beatArmed = false;
  }
}

// =====================================
// 17. DISPLAY MOVEMENT
// =====================================

void drawMovement() {

  display.setCursor(0, 0);

  display.print(F("MOVE: "));

  switch (movement) {

    case 'L':
      display.print(F("FORWARD"));
      break;

    case 'R':
      display.print(F("BACK"));
      break;

    case 'F':
      display.print(F("LEFT"));
      break;

    case 'B':
      display.print(F("RIGHT"));
      break;

    default:
      display.print(F("STOP"));
      break;
  }
}

// =====================================
// 18. DISPLAY CAMERA STATE
// =====================================

void drawCameraState() {

  display.setCursor(0, 42);

  display.print(F("CAM: "));

  switch (alertState) {

    case '0':
      display.print(F("NORMAL"));
      break;

    case '1':
      display.print(F("DROWSY"));
      break;

    case '2':
      display.print(F("ALERT 2"));
      break;

    case '3':
      display.print(F("ALERT 3"));
      break;

    default:
      display.print(F("NO FACE/LOST"));
      break;
  }
}

// =====================================
// 19. UPDATE OLED
// =====================================

void updateDisplay() {

  if (millis() - lastDisplay < 300)
    return;

  lastDisplay = millis();

  display.clearDisplay();

  display.setTextColor(SSD1306_WHITE);

  display.setTextSize(1);

  drawMovement();

  display.drawLine(
    0, 11, 127, 11, SSD1306_WHITE
  );

  // Heart rate

  display.setCursor(0, 15);

  display.print(F("HEART: "));

  if (sensorOK &&
      lastIR >= 50000 &&
      bpm > 0) {

    display.print(bpm);

    display.println(F(" BPM"));
  }

  else {

    display.println(F("-- BPM"));
  }

  // Pitch

  display.setCursor(0, 28);

  display.print(F("PITCH: "));

  display.print(pitch, 1);

  // Roll

  display.setCursor(68, 28);

  display.print(F("ROLL: "));

  display.print(roll, 1);

  // Camera

  drawCameraState();

  // Sensor status

  display.setCursor(0, 55);

  if (!sensorOK) {

    display.print(F("Sensor ERROR"));
  }

  else if (lastIR < 50000) {

    display.print(F("Place finger steady"));
  }

  else if (bpm == 0) {

    display.print(F("Reading pulse..."));
  }

  else {

    display.print(F("Pulse detected"));
  }

  display.display();
}

// =====================================
// 20. SETUP
// =====================================

void setup() {

  // ESP32-CAM serial communication

  Serial.begin(9600);

  // HC-05

  bt.begin(9600);

  // I2C

  Wire.begin();

  // OLED initialization

  if (!display.begin(
      SSD1306_SWITCHCAPVCC,
      0x3C)) {

    while (true) {
    }
  }

  display.clearDisplay();

  display.setTextColor(SSD1306_WHITE);

  display.setTextSize(1);

  display.setCursor(0, 0);

  display.println(F("Starting Remote..."));

  display.display();

  // Joystick calibration
  // Keep joystick centered!

  calibrateJoystick();

  // MAX30102 initialization

  sensorOK = sensor.begin(
    Wire,
    I2C_SPEED_FAST
  );

  if (sensorOK) {

    sensor.setup(
      60, 1, 2, 100, 411, 4096
    );

    sensor.setPulseAmplitudeRed(0x2A);

    sensor.setPulseAmplitudeIR(0x40);

    sensor.setPulseAmplitudeGreen(0);
  }

  // Ready screen

  display.clearDisplay();

  display.setCursor(0, 0);

  display.println(F("REMOTE READY"));

  display.print(F("MAX30102: "));

  display.println(
    sensorOK ? F("OK") : F("ERROR")
  );

  display.println(F("HC-05: READY"));

  display.println(F("CAMERA: WAITING"));

  display.display();

  lastPyRx = millis();

  delay(500);
}

// =====================================
// 21. MAIN LOOP
// =====================================

void loop() {

  readCamera();

  readBluetooth();

  readJoystick();

  readHeartRate();

  sendMovement();

  sendAlert();

  updateDisplay();
}