#if !defined(SERVICE_LED_SCRIPTS)
#define SERVICE_LED_SCRIPTS

#include "shared/dependencies.h"

void update_strip();

void update_strip()
{
    if (millis() - led_strip.update_time < 50)
        return;
    led_strip.update_time = millis();

    /*

    for (int i = 0; i < lenght; i++)
    {
        strip.setPixelColor(i, strip.Color(led_strip.red, led_strip.green, led_strip.blue)); // Purple
    }
    for (int i = lenght; i < NUM_LEDS; i++)
    {
        strip.setPixelColor(i, strip.Color(0, 0, 0)); // Off
    }
    strip.show();
    */
    static int led_brightness[NUM_LEDS + 1] = {0}; // Double size to do some shenanigans

    //* Sine wave brightness
    float sin1 = sin(((millis() * (2 * PI)) / 1500.0));

    for (int i = NUM_LEDS; i > 0; i--)
    {
        led_brightness[i] = led_brightness[i - 1];
        strip.setPixelColor(i, strip.Color(led_brightness[i], 0, 0));
    }
    if (sin1 * 15 + 10 > 0)
        led_brightness[0] = (sin1 * 15) + 10; // Calculate brightness based on sine wave (0-30 range)
    strip.setPixelColor(0, strip.Color(led_brightness[0], 0, 0));

    strip.show();
}
#endif // SERVICE_LED_SCRIPTS
