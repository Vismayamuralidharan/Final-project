#define RELAY_PIN 3

void setup() {
  Serial.begin(9600);
  pinMode(RELAY_PIN, OUTPUT);
 
  digitalWrite(RELAY_PIN, LOW); // Relay OFF initially
  Serial.println("Send 1 = ON, 0 = OFF");
}

void loop() {
  if (Serial.available()) {
    char cmd = Serial.read();

    if (cmd == '1') {
      digitalWrite(RELAY_PIN, HIGH);  // HIGH = Relay ON (spray)
      Serial.println("Relay ON");
    }
    else if (cmd == '0') {
      digitalWrite(RELAY_PIN, LOW);   // LOW = Relay OFF (no spray)
      Serial.println("Relay OFF");
    }
  }
}
