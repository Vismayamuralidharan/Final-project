#include <WiFi.h>
#include <HTTPClient.h>
#include <ESP32Servo.h>

const char* ssid = "Firmware";
const char* password = "Solutions@12345";
const char* serverURL = "http://esskay-012024.live/plant/get_relay_status.php";

#define RELAY_FORWARD 22
#define RELAY_LEFT    21
#define RELAY_RIGHT   19
#define RELAY_STOP    18

int weed=4;
// ---------- WATER MOTOR ----------
#define WATER_RELAY   23

// ---------- SERVO ----------
#define SERVO_PIN 5  // Servo signal pin
Servo myServo;

int servoAngle = 0;
bool servoDir = true;
unsigned long lastServoMove = 0;
const int servoDelay = 25;   // speed

String lastValue = "";

// -------- CRITICAL: Non-Blocking Timing States --------
enum ControlState {
    IDLE,
    WATER_SPRAY,
    WEED_MOTOR,
    VEHICLE_MOVE,
    SERVO_MOVING,
    SERVO_MOVING_BACK
};

ControlState currentState = IDLE;
unsigned long stateStartTime = 0;
const unsigned long WATER_TIMEOUT = 5000;    // 5 seconds
const unsigned long WEED_TIMEOUT = 2000;     // 2 seconds
const unsigned long MOVE_TIMEOUT = 500;      // 500ms movement
const unsigned long SERVO_TIMEOUT = 1000;    // 1 second to sweep

// ---------------- SYSTEM STATUS ----------------
bool detectionSystemActive = false;
unsigned long lastHeartbeat = 0;
const unsigned long HEARTBEAT_TIMEOUT = 30000; // 30 seconds timeout

bool isHeartbeatSignal(String value) {
  value.trim();
  value.toLowerCase();
  return value == "heartbeat" || value == "active" || value == "ready";
}

// CRITICAL: Non-blocking state machine handler
void updateControlState() {
    unsigned long elapsed = millis() - stateStartTime;
    
    switch(currentState) {
        case WATER_SPRAY:
            if (elapsed >= WATER_TIMEOUT) {
                digitalWrite(WATER_RELAY, LOW);
                currentState = IDLE;
                Serial.println("Water spray complete");
            }
            break;
            
        case WEED_MOTOR:
            if (elapsed >= WEED_TIMEOUT) {
                digitalWrite(weed, LOW);
                currentState = IDLE;
                Serial.println("Weed motor complete");
            }
            break;
            
        case VEHICLE_MOVE:
            if (elapsed >= MOVE_TIMEOUT) {
                vehicleStop();
                currentState = IDLE;
                Serial.println("Vehicle movement complete");
            }
            break;
            
        case SERVO_MOVING:
            if (elapsed >= SERVO_TIMEOUT) {
                myServo.write(90);
                currentState = SERVO_MOVING_BACK;
                stateStartTime = millis();
            }
            break;
            
        case SERVO_MOVING_BACK:
            if (elapsed >= SERVO_TIMEOUT) {
                myServo.write(0);
                currentState = IDLE;
                Serial.println("Servo sweep complete");
            }
            break;
            
        default:
            break;
    }
}

// ---------------- VEHICLE ----------------
void vehicleStop() {
  digitalWrite(RELAY_FORWARD, LOW);
  digitalWrite(RELAY_LEFT, LOW);
  digitalWrite(RELAY_RIGHT, LOW);
  digitalWrite(RELAY_STOP, LOW);
}

void forward() {
  digitalWrite(RELAY_FORWARD, LOW);
  digitalWrite(RELAY_LEFT, HIGH);
  digitalWrite(RELAY_RIGHT, LOW);
  digitalWrite(RELAY_STOP, HIGH);
}

void left() {
  digitalWrite(RELAY_FORWARD, HIGH);
  digitalWrite(RELAY_LEFT, LOW);
  digitalWrite(RELAY_RIGHT, LOW);
  digitalWrite(RELAY_STOP, HIGH);
}

void right() {
  digitalWrite(RELAY_FORWARD, LOW);
  digitalWrite(RELAY_LEFT, HIGH);
  digitalWrite(RELAY_RIGHT, HIGH);
  digitalWrite(RELAY_STOP, HIGH);
}

// -------- CRITICAL: Validate servo angle --------
void safeServoWrite(int angle) {
    angle = constrain(angle, 0, 180);  // Ensure valid range
    myServo.write(angle);
}

// -------- CRITICAL: Non-blocking servo move --------
void servoAutoMove() {
    currentState = SERVO_MOVING;
    stateStartTime = millis();
    safeServoWrite(0);
}

// -------- CRITICAL: Non-blocking execution handler --------
void executeCommand(String cmd) {
    if (cmd == "2") {
      // Stop vehicle + water spray (non-blocking)
      vehicleStop();
      digitalWrite(WATER_RELAY, HIGH);
      currentState = WATER_SPRAY;
      stateStartTime = millis();
      Serial.println("Vehicle STOP | Water ON (5s)");
    }
    else if (cmd == "1") {
      // Stop vehicle + weed motor (non-blocking)
      vehicleStop();
      digitalWrite(weed, HIGH);
      currentState = WEED_MOTOR;
      stateStartTime = millis();
      Serial.println("Vehicle STOP | Weed Motor ON (2s)");
    }
    else if (cmd == "0") {
      // Vehicle movement sequence (non-blocking)
      forward();
      currentState = VEHICLE_MOVE;
      stateStartTime = millis();
      Serial.println("Vehicle FORWARD (0.5s)");
    }
}

// -------- CRITICAL: Relay feedback verification --------
bool verifyRelay(int pin, int expectedState) {
    delay(10);  // Small delay for relay settle time
    int actual = digitalRead(pin);
    if (actual != expectedState) {
        Serial.printf("ERROR: Relay pin %d expected %d, got %d\n", pin, expectedState, actual);
        return false;
    }
    return true;
}

// ---------------- SETUP ----------------
void setup() {
  Serial.begin(115200);

  pinMode(weed, OUTPUT);

  pinMode(RELAY_FORWARD, OUTPUT);
  pinMode(RELAY_LEFT, OUTPUT);
  pinMode(RELAY_RIGHT, OUTPUT);
  pinMode(RELAY_STOP, OUTPUT);
  pinMode(WATER_RELAY, OUTPUT);

  digitalWrite(WATER_RELAY, LOW);

  digitalWrite(weed, LOW);

  vehicleStop();

  // Init servo
  myServo.attach(SERVO_PIN);
  safeServoWrite(0);

  WiFi.begin(ssid, password);
  Serial.print("Connecting WiFi");

  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }

  Serial.println("\nWiFi Connected");
}

// -------- CRITICAL: Main loop with non-blocking control --------
void loop() {

  String val = get_value1();

  // Check if detection system is active (heartbeat within timeout)
  if (millis() - lastHeartbeat > HEARTBEAT_TIMEOUT) {
    detectionSystemActive = false;
    if (currentState != IDLE) {
        Serial.println("Heartbeat timeout - stopping all operations");
        vehicleStop();
        digitalWrite(WATER_RELAY, LOW);
        digitalWrite(weed, LOW);
        currentState = IDLE;
    }
  }

  // Update current operation state (non-blocking)
  updateControlState();

  // Only execute NEW commands if detection system is active and not busy
  if (detectionSystemActive && currentState == IDLE) {
    executeCommand(val);
  }
  
  // Check for heartbeat signal even if system is inactive
  if (!detectionSystemActive) {
    vehicleStop();
    digitalWrite(WATER_RELAY, LOW);
    digitalWrite(weed, LOW);
    
    if (val == "heartbeat" || isHeartbeatSignal(val)) {
      detectionSystemActive = true;
      lastHeartbeat = millis();
      Serial.println("Detection System Active - Ready for commands");
    } else if (val != "0") {
      Serial.print("Waiting for detection system. Server returned: ");
      Serial.println(val);
    }
  }

  delay(20);   // Small delay only
}

// -------- CRITICAL: HTTP with timeout --------
String get_value1() {
  String payload = "0";

  if (WiFi.status() == WL_CONNECTED) {
    HTTPClient http;
    http.begin(serverURL);
    http.setTimeout(2000);  // CRITICAL: Add timeout

    int code = http.GET();
    if (code > 0) {
      payload = http.getString();
      payload.trim();
    }

    http.end();
  }

  return payload;
}
