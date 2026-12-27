#include "HX711.h"

const int LOADCELL_DOUT_PIN = 33; // Matches PCB schematic (HX711 DO/RX -> ESP32 GPIO 33)
const int LOADCELL_SCK_PIN = 32;  // Matches PCB schematic (HX711 CK/TX -> ESP32 GPIO 32)

HX711 scale;

void setup() {
  Serial.begin(115200);
  scale.begin(LOADCELL_DOUT_PIN, LOADCELL_SCK_PIN);
  
  scale.set_scale(1.0); 
  scale.tare();         
  
  Serial.println("-> Scale zeroed. Place your EXACT known weight on the machine.");
}

void loop() {
  
  Serial.print("Raw Electrical Value: ");
  Serial.println(scale.get_units(10)); 
  delay(1000);
}