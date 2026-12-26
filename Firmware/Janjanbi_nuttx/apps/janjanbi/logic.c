/* SPDX-License-Identifier: Apache-2.0 */

#include "logic.h"

/* Power-on happens with the button held, so assume it is held and ignore it
 * until it has been released once.
 */

void button_init(struct button *b)
{
  b->raw = true;
  b->pressed = true;
  b->armed = false;
  b->held = false;
  b->changed_ms = 0;
  b->pressed_ms = 0;
}

enum button_event button_update(struct button *b, bool raw, uint32_t now_ms)
{
  if (raw != b->raw)
    {
      b->raw = raw;
      b->changed_ms = now_ms;
    }

  if (raw != b->pressed && now_ms - b->changed_ms >= DEBOUNCE_MS)
    {
      bool was_armed = b->armed;

      b->pressed = raw;
      b->held = false;
      if (raw)
        {
          b->pressed_ms = now_ms;
          return was_armed ? BUTTON_PRESS : BUTTON_NONE;
        }

      b->armed = true;
      return was_armed ? BUTTON_RELEASE : BUTTON_NONE;
    }

  if (b->pressed && b->armed && !b->held && now_ms - b->pressed_ms >= HOLD_MS)
    {
      b->held = true;
      return BUTTON_HOLD;
    }

  return BUTTON_NONE;
}

void battery_init(struct battery *b)
{
  b->avg16 = 0;
  b->empty_count = 0;
  b->low = false;
}

uint32_t battery_mv(const struct battery *b)
{
  return b->avg16 / 16;
}

/* Call every BATTERY_PERIOD_MS with the pin voltage. The divider on the
 * board gives a quarter of the supply voltage.
 */

bool battery_update(struct battery *b, uint32_t pin_mv)
{
  uint32_t mv = pin_mv * 4;

  if (mv < BATTERY_BOGUS_MV)
    {
      b->empty_count = 0;
      return false;
    }

  b->avg16 = b->avg16 == 0 ? mv * 16 : b->avg16 - b->avg16 / 8 + mv * 2;
  mv = battery_mv(b);

  if (mv < BATTERY_LOW_MV)
    {
      b->low = true;
    }
  else if (mv > BATTERY_OK_MV)
    {
      b->low = false;
    }

  if (mv >= BATTERY_EMPTY_MV)
    {
      b->empty_count = 0;
      return false;
    }

  if (b->empty_count < BATTERY_EMPTY_N)
    {
      b->empty_count++;
    }

  return b->empty_count >= BATTERY_EMPTY_N;
}

enum power_state power_step(enum power_state state, struct button *b,
                            enum button_event event, bool off_request)
{
  switch (state)
    {
      case POWER_ON:
        return event == BUTTON_HOLD || off_request ? POWER_STOPPING
                                                   : POWER_ON;

      case POWER_STOPPING:

        /* The button itself powers the board while it is held. */

        return b->pressed ? POWER_STOPPING : POWER_OFF;

      default:
        if (event == BUTTON_PRESS)
          {
            b->armed = false;    /* This press must end before a hold counts */
            return POWER_ON;
          }

        return POWER_OFF;
    }
}

/* Dims the whole frame when it would draw more than max_ma. Estimate: 20 mA
 * per colour at full, plus 1 mA for each LED. Pixels are 0x00RRGGBB. Returns
 * the estimate for the resulting frame in mA.
 */

uint32_t strip_limit(uint32_t *pixels, uint32_t count, uint32_t max_ma)
{
  uint32_t sum = 0;
  uint32_t colour_ua;
  uint32_t allowed_ua;
  uint32_t i;

  for (i = 0; i < count; i++)
    {
      uint32_t p = pixels[i];

      sum += (p >> 16 & 0xff) + (p >> 8 & 0xff) + (p & 0xff);
    }

  colour_ua = sum * 4000 / 51;   /* 20000 / 255 */
  allowed_ua = max_ma > count ? (max_ma - count) * 1000 : 0;

  if (colour_ua > allowed_ua)
    {
      uint32_t scale = allowed_ua / (colour_ua / 256 + 1);

      sum = 0;
      for (i = 0; i < count; i++)
        {
          uint32_t p = pixels[i];
          uint32_t r = (p >> 16 & 0xff) * scale / 256;
          uint32_t g = (p >> 8 & 0xff) * scale / 256;
          uint32_t b = (p & 0xff) * scale / 256;

          pixels[i] = r << 16 | g << 8 | b;
          sum += r + g + b;
        }

      colour_ua = sum * 4000 / 51;
    }

  return colour_ua / 1000 + count;
}
