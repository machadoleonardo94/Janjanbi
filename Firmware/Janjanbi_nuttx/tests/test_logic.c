/* Runs on any computer: cc -I../apps/janjanbi test_logic.c ../apps/janjanbi/logic.c
 * Returns 0 when all pass, otherwise the line of the first failure.
 * SPDX-License-Identifier: Apache-2.0
 */

#include "logic.h"

#define CHECK(x) do { if (!(x)) return __LINE__; } while (0)

static struct button b;
static enum power_state state;
static uint32_t now;

/* Holds the input for a time in 10 ms steps, as the control task does.
 * Returns the time from the start at which the state changed, or 0.
 */

static uint32_t run(bool raw, uint32_t ms)
{
  uint32_t t;
  uint32_t changed = 0;

  for (t = 10; t <= ms; t += 10)
    {
      enum power_state next;

      now += 10;
      next = power_step(state, &b, button_update(&b, raw, now), false);
      if (next != state && changed == 0)
        {
          changed = t;
        }

      state = next;
    }

  return changed;
}

static int test_power(uint32_t start)
{
  uint32_t t;

  now = start;
  state = POWER_ON;
  button_init(&b);

  /* A long press at power-on must not switch off again */

  run(true, 10000);
  CHECK(state == POWER_ON);
  run(false, 100);

  /* Short presses and bounces do nothing */

  run(true, 2900);
  run(false, 100);
  CHECK(state == POWER_ON);
  run(true, 20);
  run(false, 100);
  CHECK(state == POWER_ON);

  /* A brief dropout does not restart the hold time */

  run(true, 2000);
  run(false, 10);
  t = run(true, 1500);
  CHECK(state == POWER_STOPPING && t > 900 && t < 1100);

  /* Off only after release */

  run(true, 5000);
  CHECK(state == POWER_STOPPING);
  run(false, 100);
  CHECK(state == POWER_OFF);

  /* USB: a new press switches on, and holding it does not switch off */

  run(false, 5000);
  CHECK(state == POWER_OFF);
  run(true, 8000);
  CHECK(state == POWER_ON);
  run(false, 100);
  run(true, 3100);
  CHECK(state == POWER_STOPPING);
  run(false, 100);
  CHECK(state == POWER_OFF);

  /* A request for off works with the button up */

  state = power_step(POWER_ON, &b, BUTTON_NONE, true);
  CHECK(state == POWER_STOPPING);
  run(false, 10);
  CHECK(state == POWER_OFF);
  return 0;
}

static int test_battery(void)
{
  struct battery bat;
  int i;

  battery_init(&bat);
  for (i = 0; i < 1000; i++)
    {
      CHECK(!battery_update(&bat, 925));          /* 3.70 V */
    }

  CHECK(battery_mv(&bat) >= 3690 && battery_mv(&bat) <= 3700 && !bat.low);

  /* A 1 s dip marks low at most; it does not switch off */

  for (i = 0; i < 10; i++)
    {
      CHECK(!battery_update(&bat, 800));
    }

  for (i = 0; i < 100; i++)
    {
      CHECK(!battery_update(&bat, 1000));         /* 4.00 V */
    }

  CHECK(!bat.low);

  /* No reading must never switch off */

  for (i = 0; i < 1000; i++)
    {
      CHECK(!battery_update(&bat, 0));
    }

  /* 3.40 V for long enough does: 10 s plus averaging */

  for (i = 1; i < 1000 && !battery_update(&bat, 850); i++);
  CHECK(bat.low && i >= 100 && i < 130);

  battery_init(&bat);
  for (i = 1; i < 1000 && !battery_update(&bat, 850); i++);
  CHECK(i == 100);
  return 0;
}

static int fill(uint32_t colour, uint32_t max_ma, uint32_t *ma)
{
  static uint32_t px[96];
  int i;

  for (i = 0; i < 96; i++)
    {
      px[i] = colour;
    }

  *ma = strip_limit(px, 96, max_ma);
  return px[0] == colour;
}

static int test_strip(void)
{
  uint32_t ma;
  uint32_t max;

  CHECK(fill(0, 1000, &ma) && ma == 96);
  CHECK(fill(0x180000, 1000, &ma) && ma == 276);   /* Untouched */
  for (max = 0; max <= STRIP_MAX_MA; max += 50)
    {
      fill(0xffffff, max, &ma);
      CHECK(ma <= (max > 96 ? max : 96));
    }

  fill(0xffffff, 1000, &ma);
  CHECK(ma > 900);                                 /* Not dimmed too far */
  return 0;
}

int main(void)
{
  int r = test_power(0);

  r = r ? r : test_power(0xffffc000u);             /* Clock wraps round */
  r = r ? r : test_battery();
  return r ? r : test_strip();
}
