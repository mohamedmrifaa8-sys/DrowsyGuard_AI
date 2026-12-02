#include <SoftwareSerial.h>
#include <Wire.h>
#include <Servo.h>
#include <math.h>

// =====================================
// BLUETOOTH HC-06 - ORIGINAL CONNECTION
// D10 = RX
// D11 = TX
// =====================================
SoftwareSerial bt(10, 11);

// =====================================
// L298N MOTOR DRIVER
// =====================================
const byte in1 = 2;
const byte in2 = 3;
const byte in3 = 4;
const byte in4 = 5;

// =====================================
// HC-SR04
// =====================================
const byte TRIG = 6;
const byte ECHO = 7;

// =====================================
// SERVO SG90
// =====================================
const byte SERVO_PIN = 9;
Servo myServo;

const byte SERVO_LEFT = 150;
const byte SERVO_RIGHT = 30;
const byte SERVO_CENTER = 90;

// =====================================
// LEDs AND BUZZER
// =====================================
const byte GREEN_LED = A0;
const byte WHITE_LED = A1;
const byte RED_LED = A2;
const byte BUZZER = A3;

// true  = ACTIVE buzzer (makes sound by itself when powered)
// false = PASSIVE buzzer (needs tone)
// If you hear nothing at STOP, flip this value.
const bool BUZZER_ACTIVE = false;

// =====================================
// MPU6050
// =====================================
const byte MPU = 0x68;

// =====================================
// SETTINGS
// =====================================
const int STOP_CM = 20;

const unsigned long COMMAND_TIMEOUT = 600;
const unsigned long CAMERA_TIMEOUT = 2000;
const unsigned long TILT_INTERVAL = 500;
const unsigned long DIST_INTERVAL = 60;

const unsigned long SERVO_SETTLE_TIME = 350;
const unsigned long CENTER_SETTLE_TIME = 250;
const unsigned long TURN_TIME = 450;

// =====================================
// GLOBAL VARIABLES
// =====================================
char want = 'S';
char cur = 'S';
char alertState = 'N';
char appliedAlert = '?';   // last alert state actually applied to LEDs/buzzer

char resumeCommand = 'S';
char turnCommand = 'S';

unsigned long lastCmd = 0;
unsigned long lastDist = 0;
unsigned long lastTilt = 0;
unsigned long lastAlertRx = 0;
unsigned long stateTime = 0;

byte closeCount = 0;

bool blocked = false;
bool scanning = false;

int leftDistance = 999;
int rightDistance = 999;

enum AvoidState {
  NORMAL,
  SCAN_LEFT,
  SCAN_RIGHT,
  CENTER_SERVO,
  TURNING
};

AvoidState avoidState = NORMAL;


// =====================================
// MOTOR CONTROL
// =====================================
void setPins(byte a, byte b, byte c, byte d) {
  digitalWrite(in1, a);
  digitalWrite(in2, b);
  digitalWrite(in3, c);
  digitalWrite(in4, d);
}

void drive(char command) {

  if (command == 'L') {
    setPins(LOW, HIGH, HIGH, LOW);
  }
  else if (command == 'R') {
    setPins(HIGH, LOW, LOW, HIGH);
  }
  else if (command == 'F') {
    setPins(LOW, HIGH, LOW, HIGH);
  }
  else if (command == 'B') {
    setPins(HIGH, LOW, HIGH, LOW);
  }
  else {
    setPins(LOW, LOW, LOW, LOW);
  }
}


// =====================================
// ULTRASONIC SENSOR
// =====================================
int readCm() {

  digitalWrite(TRIG, LOW);
  delayMicroseconds(2);

  digitalWrite(TRIG, HIGH);
  delayMicroseconds(10);

  digitalWrite(TRIG, LOW);

  unsigned long duration = pulseIn(ECHO, HIGH, 8000);

  if (duration == 0) {
    return 999;
  }

  return duration / 58;
}


// =====================================
// BLUETOOTH RECEIVE
// ORIGINAL COMMANDS PRESERVED
// =====================================
void readBluetooth() {

  while (bt.available()) {

    char c = bt.read();

    // Movement commands
    if (c == 'L' || c == 'R' ||
        c == 'F' || c == 'B' || c == 'S') {

      want = c;
      lastCmd = millis();

      if (scanning) {
        resumeCommand = c;
      }
    }

    // Camera alert commands
    else if (c == '0' || c == '1' ||
             c == '2' || c == '3' || c == 'N') {

      alertState = c;
      lastAlertRx = millis();
    }
  }
}


// =====================================
// BUZZER HELPERS
// =====================================
void buzzerOn() {
  if (BUZZER_ACTIVE) {
    digitalWrite(BUZZER, HIGH);
  }
  else {
    tone(BUZZER, 2000);
  }
}

void buzzerOff() {
  if (BUZZER_ACTIVE) {
    digitalWrite(BUZZER, LOW);
  }
  else {
    noTone(BUZZER);
    digitalWrite(BUZZER, LOW);
  }
}


// =====================================
// CAMERA LED AND BUZZER
//   0 = NORMAL  -> green LED only
//   1 / 3 = WARNING -> red LED only (no buzzer)
//   2 = STOP    -> red LED + continuous buzzer
//   N = no camera data -> white LED only
//
// IMPORTANT: outputs are changed ONLY when the state changes.
// Calling tone() on every loop restarts the timer each time,
// so the buzzer never gets to make any sound.
// =====================================
void updateAlert() {

  // Camera communication timeout
  if (millis() - lastAlertRx > CAMERA_TIMEOUT) {
    alertState = 'N';
  }

  // Treat state '3' same as warning
  char effective = (alertState == '3') ? '1' : alertState;

  // Nothing changed -> do nothing (keeps the buzzer running)
  if (effective == appliedAlert) {
    return;
  }

  appliedAlert = effective;

  digitalWrite(GREEN_LED, LOW);
  digitalWrite(WHITE_LED, LOW);
  digitalWrite(RED_LED, LOW);

  if (effective == '0') {

    digitalWrite(GREEN_LED, HIGH);
    buzzerOff();
  }
  else if (effective == '1') {

    digitalWrite(RED_LED, HIGH);
    buzzerOff();
  }
  else if (effective == '2') {

    digitalWrite(RED_LED, HIGH);
    buzzerOn();
  }
  else {

    digitalWrite(WHITE_LED, HIGH);
    buzzerOff();
  }
}


// =====================================
// MPU6050
// =====================================
bool readMPU(int &pitch, int &roll) {

  Wire.beginTransmission(MPU);
  Wire.write(0x3B);

  if (Wire.endTransmission(false) != 0) {
    return false;
  }

  if (Wire.requestFrom((uint8_t)MPU, (uint8_t)6) != 6) {
    return false;
  }

  int16_t ax = (int16_t)((Wire.read() << 8) | Wire.read());
  int16_t ay = (int16_t)((Wire.read() << 8) | Wire.read());
  int16_t az = (int16_t)((Wire.read() << 8) | Wire.read());

  float x = ax;
  float y = ay;
  float z = az;

  pitch = atan2(x, sqrt(y * y + z * z))
          * 180.0 / PI;

  roll = atan2(y, sqrt(x * x + z * z))
         * 180.0 / PI;

  return true;
}


// =====================================
// SEND MPU DATA
// ORIGINAL FORMAT PRESERVED
// =====================================
void sendTilt() {

  if (millis() - lastTilt < TILT_INTERVAL) {
    return;
  }

  lastTilt = millis();

  int pitch, roll;

  if (readMPU(pitch, roll)) {

    bt.print('T');
    bt.print(pitch);
    bt.print(',');
    bt.println(roll);
  }
}


// =====================================
// START OBSTACLE SCAN
// =====================================
void startObstacleScan() {

  resumeCommand = want;

  drive('S');
  cur = 'S';

  scanning = true;

  closeCount = 0;
  blocked = false;

  leftDistance = 999;
  rightDistance = 999;

  myServo.attach(SERVO_PIN);
  myServo.write(SERVO_LEFT);

  stateTime = millis();
  avoidState = SCAN_LEFT;
}


// =====================================
// OBSTACLE AVOIDANCE
// =====================================
void updateObstacleAvoidance() {

  switch (avoidState) {

    // SCAN LEFT
    case SCAN_LEFT:

      if (millis() - stateTime >= SERVO_SETTLE_TIME) {

        leftDistance = readCm();

        myServo.write(SERVO_RIGHT);

        stateTime = millis();
        avoidState = SCAN_RIGHT;
      }

      break;


    // SCAN RIGHT
    case SCAN_RIGHT:

      if (millis() - stateTime >= SERVO_SETTLE_TIME) {

        rightDistance = readCm();

        myServo.write(SERVO_CENTER);

        stateTime = millis();
        avoidState = CENTER_SERVO;
      }

      break;


    // CENTER SERVO
    case CENTER_SERVO:

      if (millis() - stateTime >= CENTER_SETTLE_TIME) {

        myServo.detach();

        bool leftClear = leftDistance > STOP_CM;
        bool rightClear = rightDistance > STOP_CM;

        // Select the side with more free space
        if (leftClear && rightClear) {

          if (leftDistance >= rightDistance) {
            turnCommand = 'L';
          }
          else {
            turnCommand = 'R';
          }
        }
        else if (leftClear) {
          turnCommand = 'L';
        }
        else if (rightClear) {
          turnCommand = 'R';
        }
        else {
          turnCommand = 'S';
        }

        if (turnCommand != 'S') {

          drive(turnCommand);
          cur = turnCommand;

          stateTime = millis();
          avoidState = TURNING;
        }
        else {

          drive('S');
          cur = 'S';

          want = 'S';
          resumeCommand = 'S';

          scanning = false;
          avoidState = NORMAL;
        }
      }

      break;


    // TURN
    case TURNING:

      if (millis() - stateTime >= TURN_TIME) {

        drive('S');
        cur = 'S';

        scanning = false;
        avoidState = NORMAL;

        closeCount = 0;
        blocked = false;

        if (millis() - lastCmd <= COMMAND_TIMEOUT) {
          want = resumeCommand;
        }
        else {
          want = 'S';
        }
      }

      break;


    default:
      break;
  }
}


// =====================================
// SETUP
// =====================================
void setup() {

  // Bluetooth - unchanged
  bt.begin(9600);

  pinMode(in1, OUTPUT);
  pinMode(in2, OUTPUT);
  pinMode(in3, OUTPUT);
  pinMode(in4, OUTPUT);

  pinMode(TRIG, OUTPUT);
  pinMode(ECHO, INPUT);

  pinMode(GREEN_LED, OUTPUT);
  pinMode(WHITE_LED, OUTPUT);
  pinMode(RED_LED, OUTPUT);
  pinMode(BUZZER, OUTPUT);

  drive('S');

  digitalWrite(TRIG, LOW);

  // Servo initialization
  myServo.attach(SERVO_PIN);
  myServo.write(SERVO_CENTER);

  delay(500);

  myServo.detach();

  // MPU initialization
  Wire.begin();

  Wire.beginTransmission(MPU);
  Wire.write(0x6B);
  Wire.write(0);
  Wire.endTransmission();

  lastCmd = millis();
  lastAlertRx = millis();

  updateAlert();
}


// =====================================
// MAIN LOOP
// =====================================
void loop() {

  // 1. Bluetooth receive
  readBluetooth();

  // 2. Camera alert system
  updateAlert();

  // 3. MPU data
  sendTilt();

  // 4. Movement timeout
  if (millis() - lastCmd > COMMAND_TIMEOUT) {

    want = 'S';

    if (scanning) {
      resumeCommand = 'S';
    }
  }

  // 5. Obstacle scan
  if (scanning) {

    drive('S');
    cur = 'S';

    updateObstacleAvoidance();

    return;
  }

  // 6. Detect obstacle while moving FORWARD
  if (want == 'F' &&
      millis() - lastDist >= DIST_INTERVAL) {

    lastDist = millis();

    int distance = readCm();

    if (distance <= STOP_CM) {

      if (closeCount < 2) {
        closeCount++;
      }
    }
    else {
      closeCount = 0;
    }

    blocked = closeCount >= 2;

    if (blocked) {
      startObstacleScan();
      return;
    }
  }

  // 7. Reset obstacle counter
  if (want != 'F') {

    closeCount = 0;
    blocked = false;
  }

  // 8. Apply movement
  if (want != cur) {

    cur = want;
    drive(want);
  }
}
