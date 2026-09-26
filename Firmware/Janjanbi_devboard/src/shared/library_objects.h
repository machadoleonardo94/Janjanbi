#if !defined(PROJECT_GLOBAL_OBJECTS)
#define PROJECT_GLOBAL_OBJECTS

#include "shared/dependencies.h"
#include "pinout.h"

//* ---------------------- GLOBAL OBJECT INSTANCES ----------------------

#define NUM_LEDS 96

Adafruit_NeoPixel strip(NUM_LEDS, strip_out, NEO_GRB + NEO_KHZ800);

Preferences preferences;

#endif // PROJECT_GLOBAL_OBJECTS
