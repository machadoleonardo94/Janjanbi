/* Janjanbi board: ESP32-C3 SuperMini pins.
 * SPDX-License-Identifier: Apache-2.0
 */

#ifndef __BOARDS_JANJANBI_INCLUDE_BOARD_H
#define __BOARDS_JANJANBI_INCLUDE_BOARD_H

#define JANJANBI_PIN_BATTERY  0   /* ADC1 channel 0, supply voltage / 4 */
#define JANJANBI_PIN_STRIP    1   /* WS2812 data */
#define JANJANBI_PIN_BUTTON   3   /* High = pressed. Never enable a pull */
#define JANJANBI_PIN_LATCH    4   /* High = the board stays powered */

/* Later milestones; these pins are set in defconfig when used:
 * I2S data 5, bit clock 6, word clock 10; I2C SDA 7, SCL 8.
 */

#endif
