#include "HX711.h"
#include <AccelStepper.h>
#include <TMCStepper.h>

// --- LOAD CELL WIRING (LOCKED) ---
const int LOADCELL_DOUT_PIN = 33;
const int LOADCELL_SCK_PIN = 32;

// --- STEPPER WIRING (CUSTOM RIGHT SIDE) ---
const int DIR_PIN = 4;
const int STEP_PIN = 16;
const int EN_PIN = 21;

// --- UART WIRING (CUSTOM SERIAL PINS) ---
const int UART_RX = 17; // Direct wire to TMC2209 USART
const int UART_TX = 19; // Wire through 1kΩ resistor to TMC2209 USART
#define SERIAL_PORT Serial2
const uint8_t DRIVER_ADDRESS = 0b00; // Default address
const float R_SENSE = 0.11f; // Standard sense resistor

HX711 scale;
AccelStepper stepper(AccelStepper::DRIVER, STEP_PIN, DIR_PIN);
TMC2209Stepper driver(&SERIAL_PORT, R_SENSE, DRIVER_ADDRESS);

// --- STATE VARIABLES ---
String inputString = "";
bool stringComplete = false;
float targetForce = 0.0;
float actualForce = 0.0;
bool isManualMode = true; // Start in safe manual mode (PID loop asleep)

// --- PID CONSTANTS ---
float Kp = 0.0;  // Proportional
float Ki = 0.0;   // Integral
float Kd = 0.0;   // Derivative

// --- FILTERING CONSTANTS ---
float filteredForce = 0.0;
float forceAlpha = 0.2; // 20% new reading, 80% historical trend

float integralError = 0;
float lastError = 0;
unsigned long lastTime = 0;
unsigned long lastCommTime = 0;

int PULL_DIRECTION = 1; // Change to -1 if motor spins backwards
float MAX_SPEED = 2000.0; 

void setup() {
  Serial.begin(115200);
  
  // 1. INITIALIZE LOAD CELL
  scale.begin(LOADCELL_DOUT_PIN, LOADCELL_SCK_PIN);
  scale.set_scale(2239.58f); 
  scale.tare(); 
  
  // 2. INITIALIZE UART FOR TMC2209
  SERIAL_PORT.begin(115200, SERIAL_8N1, UART_RX, UART_TX);
  driver.begin();
  
  // --- NEW DIAGNOSTIC CHECK ---
  Serial.println("Pinging TMC2209...");
  uint8_t result = driver.test_connection();
  if (result == 0) {
    Serial.println("-> TMC2209 UART: SUCCESS (Driver is talking!)");
  } else {
    Serial.print("-> TMC2209 UART: FAILED (Error Code: ");
    Serial.print(result);
    Serial.println(")");
  }
  
  driver.toff(5); 
  driver.rms_current(1000); 
  driver.microsteps(16);   
  driver.en_spreadCycle(true); // <--- FIXED: Set to TRUE for maximum holding torque
  driver.pwm_autoscale(true);
  
  // 3. INITIALIZE STEPPER
  pinMode(EN_PIN, OUTPUT);
  digitalWrite(EN_PIN, LOW); // Hardware enable
  stepper.setMaxSpeed(MAX_SPEED);
  stepper.setSpeed(0);
  
  lastTime = millis();
  Serial.println("ESP32 Ready. Hardware Loop Armed.");
}

void loop() {
  // 1. NON-BLOCKING STEPPER RUN (Must run as fast as possible)
  stepper.runSpeed(); 

  // 2. READ FORCE & CALCULATE PID (Isolated Block)
  if (scale.is_ready()) {
    actualForce = scale.get_units(1); 
    
    // Smooth out the stepper motor vibrations and load cell noise
     filteredForce = (forceAlpha * actualForce) + ((1.0-forceAlpha) * filteredForce);
    
    // ==========================================
    // --- THE SAFETY WATCHDOG ---
    // ==========================================
    bool triggerSafetyHalt = false;
    
    // 1. Force Ceiling 
    if (filteredForce > 1900.0 || filteredForce < -1900.0) {
      triggerSafetyHalt = true;
      Serial.println("FATAL ERROR: OVER-LOAD DETECTED (>1900N). SYSTEM HALTED.");
    }

    // 1.5 Jogging Pre-Tension Catch 
    if (isManualMode && stepper.speed() != 0.0) {
      if (filteredForce > 3.0 || filteredForce < -3.0) {
        stepper.setSpeed(0);
        Serial.println("ACK_STOP: PRE-TENSION REACHED (3N). READY FOR PYTHON.");
      }
    }
    
    // 2. Virtual Endstop
    long currentPos = stepper.currentPosition();
    if (currentPos > 50000 || currentPos < -300000) { 
      triggerSafetyHalt = true;
      Serial.println("FATAL ERROR: VIRTUAL ENDSTOP HIT (Out of Bounds). SYSTEM HALTED.");
    }
    
    // 3. Deadman's Switch
    if (!isManualMode && (millis() - lastCommTime > 5000)) {
      triggerSafetyHalt = true;
      Serial.println("FATAL ERROR: USB COMMS LOST. DEADMAN SWITCH TRIPPED. SYSTEM HALTED.");
    }
    
    // --- EXECUTE EMERGENCY HALT ---
    if (triggerSafetyHalt) {
      stepper.setSpeed(0);
      targetForce = 0.0;
      isManualMode = true; 
    }
    // ==========================================

    unsigned long now = millis();
    float dt = (now - lastTime) / 1000.0; 
    if (dt <= 0.0) dt = 0.001;
    
    if (!isManualMode) {
      float error = targetForce - filteredForce; 
      
      if (targetForce <= 0.1) {
        error = 0;
        integralError = 0;
      }
      
      // ====================================================
      // --- THE ULTIMATE ANTI-WINDUP: ACTIVE ZONE ---
      // ====================================================
      // Ki HANYA aktif jika gaya sudah berada dalam jarak 15 Newton dari target.
      // Selama mesin masih mengejar target dari jauh, memori Integral dibekukan (NOL).
      if (abs(error) <= 15.0) {
        integralError += (error * dt);
        
        // Safety clamp mikro untuk mencegah ledakan memori di dalam zona aktif
        if (integralError > 500.0) integralError = 500.0;
        if (integralError < -500.0) integralError = -500.0;
      } else {
        integralError = 0.0; // HAPUS SEMUA HUTANG SAAT SEDANG RAMP-UP!
      }
      // ====================================================

      float derivativeError = (error - lastError) / dt;
      
      float calculatedSpeed = (Kp * error) + (Ki * integralError) + (Kd * derivativeError);
      
      if (calculatedSpeed > MAX_SPEED) calculatedSpeed = MAX_SPEED;
      if (calculatedSpeed < -MAX_SPEED) calculatedSpeed = -MAX_SPEED;
      
      stepper.setSpeed(calculatedSpeed * PULL_DIRECTION);
      
      lastError = error;
    }
    
    lastTime = now;
    
    Serial.print("F:");
    Serial.println(filteredForce);
    
    if (isManualMode && stepper.speed() != 0.0) {
      Serial.print("DEBUG_POS: ");
      Serial.println(stepper.currentPosition());
    }
  } // <--- FIXED: The scale.is_ready() block closes here!

  // 3. LISTEN FOR TARGET FORCE FROM PYTHON (Independent Block)
  while (Serial.available()) {
    char inChar = (char)Serial.read();
    if (inChar == '\n') {
      stringComplete = true;
    } else {
      inputString += inChar;
    }
  }

  // 4. PROCESS INCOMING COMMANDS
  if (stringComplete) {
    if (inputString.startsWith("T:")) {
      targetForce = inputString.substring(2).toFloat();
      isManualMode = false; 
      lastCommTime = millis(); 
      Serial.print("ACK_TARGET:");
      Serial.println(targetForce);
    }
    else if (inputString.startsWith("PING")) { // <--- FIXED: Added Heartbeat
      lastCommTime = millis(); // Python sends "PING" every second to keep deadman switch alive
    }
    else if (inputString.startsWith("PID:")) {
      String values = inputString.substring(4); 
      int firstComma = values.indexOf(',');
      int secondComma = values.indexOf(',', firstComma + 1);

      if (firstComma > 0 && secondComma > firstComma) {
        Kp = values.substring(0, firstComma).toFloat();
        Ki = values.substring(firstComma + 1, secondComma).toFloat();
        Kd = values.substring(secondComma + 1).toFloat();
        
        integralError = 0; 
        
        Serial.print("ACK_PID:"); 
        Serial.print(Kp); Serial.print(","); Serial.println(Ki);
      }
    }
    else if (inputString.startsWith("J:U")) { 
      isManualMode = true;  
      targetForce = 0.0;
      stepper.setSpeed(-1500.0*PULL_DIRECTION); 
      Serial.println("ACK_JOG:UP");
    }
    else if (inputString.startsWith("J:D")) { 
      isManualMode = true;  
      targetForce = 0.0;
       stepper.setSpeed(1500.0*PULL_DIRECTION); 
      Serial.println("ACK_JOG:DOWN");
    }
    else if (inputString.startsWith("STOP")) { 
      isManualMode = true;  
      targetForce = 0.0;
      stepper.setSpeed(0); 
      Serial.println("ACK_STOP");
    }
    else if (inputString.startsWith("SET_ZERO")) { 
     stepper.setCurrentPosition(0); 
     Serial.println("ACK_ZERO: NEW TOP HOME POSITION LOCKED.");
    }
    
    inputString = "";
    stringComplete = false;
  }
}
