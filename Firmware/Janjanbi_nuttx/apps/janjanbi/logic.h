/* Decisions only: no hardware and no NuttX, so tests/ can run it anywhere.
 * SPDX-License-Identifier: Apache-2.0
 */

#ifndef JANJANBI_LOGIC_H
#define JANJANBI_LOGIC_H

#include <stdbool.h>
#include <stdint.h>

#define DEBOUNCE_MS        30
#define HOLD_MS            3000

/* Supply voltage in mV. Starting values, to be tuned on the first board. */

#define BATTERY_BOGUS_MV   2500  /* Below this the reading is not a battery */
#define BATTERY_EMPTY_MV   3500
#define BATTERY_LOW_MV     3600
#define BATTERY_OK_MV      3800
#define BATTERY_PERIOD_MS  100
#define BATTERY_EMPTY_N    100   /* Readings in a row: 10 s */

/* Strip current in mA. Fuse F3 holds 1500 mA. */

#define STRIP_MAX_MA       1200
#define STRIP_DEFAULT_MA   1000
#define STRIP_LOW_MA       300   /* While the battery is low */

enum button_event
{
  BUTTON_NONE,
  BUTTON_PRESS,
  BUTTON_HOLD,
  BUTTON_RELEASE
};

struct button
{
  bool raw;
  bool pressed;                  /* Debounced */
  bool armed;                    /* Released since the last power-on */
  bool held;                     /* Hold already reported */
  uint32_t changed_ms;
  uint32_t pressed_ms;
};

struct battery
{
  uint32_t avg16;                /* Average in mV x 16, 0 = no reading */
  uint16_t empty_count;
  bool low;
};

enum power_state
{
  POWER_ON,
  POWER_STOPPING,                /* Outputs off, button still held */
  POWER_OFF                      /* Latch low; only USB keeps the chip on */
};

void button_init(struct button *b);
enum button_event button_update(struct button *b, bool raw, uint32_t now_ms);

void battery_init(struct battery *b);
bool battery_update(struct battery *b, uint32_t pin_mv);  /* True = empty */
uint32_t battery_mv(const struct battery *b);

enum power_state power_step(enum power_state state, struct button *b,
                            enum button_event event, bool off_request);

uint32_t strip_limit(uint32_t *pixels, uint32_t count, uint32_t max_ma);

#endif
