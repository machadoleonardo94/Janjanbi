//! Warning: GoHorse Develpment method was used to create this code.
//! It's presented as an "it just works" solution for Arduino users migrating to VSCode
//! and is not intended to be a best practice example of C++ programming.

//* Dependencies
#include "shared/dependencies.h"

//* Devboard with I2S audio (MAX98357A), 6 DOF IMU (LSM6DS3TR-C) and WS2812B Lightstrip output

void setup()
{
  // Initialize serial communication for debugging
  Serial.begin(115200);
  delay(100);

  Serial.println("\n\nESP32-C3 LED Control Started");
  Serial.println("===========================");
  
  pinMode(button, INPUT_PULLDOWN);
  pinMode(latch_enable, OUTPUT);
  digitalWrite(latch_enable, HIGH); // Latch power on
  
  setup_ESP32();

  strip.begin();
  strip.show(); // Initialize all pixels to 'off'
  Serial.println("LED strip initialized");


  Wire.begin(i2c_sda, i2c_scl);
  Serial.printf("I2C initialized (SDA=%d, SCL=%d)\n", i2c_sda, i2c_scl);
 
  //setup_IMU();
  setup_AUDIO();

  //* Play a sample from LittleFS (uploaded with 'pio run -t uploadfs'):
  // audio_play("/effects/chime.wav");
  // audio_set_volume(180);   // 0..255 fixed-point gain

  // setup_WIFI();

}

void loop()
{
  ArduinoOTA.handle();

  update_strip();

  serial_outputs();

  check_power_button();
}
