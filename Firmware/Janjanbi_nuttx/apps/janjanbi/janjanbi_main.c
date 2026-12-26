/* Janjanbi application.
 * SPDX-License-Identifier: Apache-2.0
 *
 * NuttX starts this program first. It starts the control task, then becomes
 * the command line on USB. The same program is the "janjanbi" command there.
 *
 * The control task must never print: with no PC on the USB port, printing
 * blocks once the buffer is full and the button would stop working.
 */

#include <nuttx/config.h>

#include <fcntl.h>
#include <sched.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <time.h>
#include <unistd.h>

#include <nuttx/analog/adc.h>
#include <nuttx/analog/ioctl.h>
#include <nuttx/ioexpander/gpio.h>

#include "logic.h"

#define LEDS           CONFIG_WS2812_LED_COUNT
#define TICK_US        10000
#define FRAME_MS       50
#define MODE_WAVE      0xffffffffu

int nsh_main(int argc, char *argv[]);

/* Written by commands, read by the control task */

static volatile bool g_started;
static volatile bool g_off_request;
static volatile uint32_t g_max_ma = STRIP_DEFAULT_MA;
static volatile uint32_t g_colour = MODE_WAVE;   /* Or 0x00RRGGBB */

/* Written by the control task, read by commands */

static volatile enum power_state g_state = POWER_ON;
static volatile uint32_t g_supply_mv;
static volatile uint32_t g_strip_ma;
static volatile bool g_low;

/* The Arduino firmware's red wave: 10 + 15 sin(), 1.5 s long */

static const uint8_t g_wave[30] =
{
  10, 13, 16, 18, 21, 22, 24, 24, 24, 24, 22, 21, 18, 16, 13,
  10,  6,  3,  1,  0,  0,  0,  0,  0,  0,  0,  0,  1,  3,  6
};

static uint32_t now_ms(void)
{
  struct timespec ts;

  clock_gettime(CLOCK_MONOTONIC, &ts);
  return (uint32_t)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
}

static void strip_draw(int fd, uint32_t step, bool lit)
{
  static uint32_t pixels[LEDS];
  uint32_t max_ma = g_max_ma;
  uint32_t colour = g_colour;
  uint32_t i;

  if (g_low && max_ma > STRIP_LOW_MA)
    {
      max_ma = STRIP_LOW_MA;
    }

  for (i = 0; i < LEDS; i++)
    {
      if (!lit)
        {
          pixels[i] = 0;
        }
      else if (colour == MODE_WAVE)
        {
          pixels[i] = (uint32_t)g_wave[(step + 30 - i % 30) % 30] << 16;
        }
      else
        {
          pixels[i] = colour;
        }
    }

  g_strip_ma = strip_limit(pixels, LEDS, max_ma);

  /* Always the whole strip from the start: the driver miscounts the
   * position of partial updates.
   */

  if (fd >= 0)
    {
      lseek(fd, 0, SEEK_SET);
      write(fd, pixels, sizeof(pixels));
    }
}

/* Pin voltage in mV, or 0 when there is no reading */

static uint32_t battery_read(int fd)
{
  struct adc_msg_s msg;

  if (fd < 0 || ioctl(fd, ANIOC_TRIGGER, 0) < 0 ||
      read(fd, &msg, sizeof(msg)) != sizeof(msg) || msg.am_data < 0)
    {
      return 0;
    }

  return msg.am_data;
}

static int control_task(int argc, char *argv[])
{
  int latch = open("/dev/latch", O_RDWR);
  int button_fd = open("/dev/button", O_RDONLY);
  int leds = open("/dev/leds0", O_WRONLY);
  int adc = open("/dev/adc0", O_RDONLY | O_NONBLOCK);
  enum power_state state = POWER_ON;
  struct button button;
  struct battery battery;
  uint32_t frame_at = now_ms();
  uint32_t battery_at = frame_at;
  uint32_t step = 0;

  button_init(&button);
  battery_init(&battery);

  for (; ; )
    {
      uint32_t now = now_ms();
      enum button_event event = BUTTON_NONE;
      enum power_state next;
      bool raw = false;
      bool off = g_off_request;

      g_off_request = false;

      if (button_fd >= 0 &&
          ioctl(button_fd, GPIOC_READ, (unsigned long)(uintptr_t)&raw) >= 0)
        {
          event = button_update(&button, raw, now);
        }

      /* The divider reads 0 while the latch is low */

      if (state == POWER_ON && now - battery_at >= BATTERY_PERIOD_MS)
        {
          battery_at = now;
          off |= battery_update(&battery, battery_read(adc));
          g_supply_mv = battery_mv(&battery);
          g_low = battery.low;
        }

      next = power_step(state, &button, event, off);
      if (next != state)
        {
          state = next;
          g_state = next;

          if (next == POWER_ON)
            {
              ioctl(latch, GPIOC_WRITE, 1);
              battery_init(&battery);
              g_low = false;
            }

          strip_draw(leds, step, next == POWER_ON);

          if (next == POWER_OFF)
            {
              ioctl(latch, GPIOC_WRITE, 0);   /* On battery it ends here */
            }
        }
      else if (state == POWER_ON && now - frame_at >= FRAME_MS)
        {
          frame_at = now;
          strip_draw(leds, ++step, true);
        }

      usleep(TICK_US);
    }

  return 0;
}

static int usage(void)
{
  printf("janjanbi status            show power, voltage and strip current\n"
         "janjanbi wave              moving red wave\n"
         "janjanbi color <r> <g> <b> one colour, 0 to 255 each\n"
         "janjanbi limit <mA>        strip current limit, at most %d\n"
         "janjanbi off               switch off\n", STRIP_MAX_MA);
  return 1;
}

/* Returns -1 unless the text is a whole number from 0 to max */

static long number(const char *text, long max)
{
  char *end;
  long value = strtol(text, &end, 10);

  return end == text || *end != '\0' || value < 0 || value > max ? -1 : value;
}

static int command(int argc, char *argv[])
{
  static const char * const names[] =
  {
    "on", "stopping", "off"
  };

  if (argc == 2 && strcmp(argv[1], "status") == 0)
    {
      printf("power: %s\nsupply: %lu mV%s\nstrip: about %lu mA, limit %lu\n",
             names[g_state], (unsigned long)g_supply_mv,
             g_low ? " (low)" : "", (unsigned long)g_strip_ma,
             (unsigned long)g_max_ma);
      return 0;
    }

  if (argc == 2 && strcmp(argv[1], "wave") == 0)
    {
      g_colour = MODE_WAVE;
      return 0;
    }

  if (argc == 2 && strcmp(argv[1], "off") == 0)
    {
      g_off_request = true;
      return 0;
    }

  if (argc == 3 && strcmp(argv[1], "limit") == 0)
    {
      long ma = number(argv[2], STRIP_MAX_MA);

      if (ma >= 0)
        {
          g_max_ma = ma;
          return 0;
        }
    }

  if (argc == 5 && strcmp(argv[1], "color") == 0)
    {
      long r = number(argv[2], 255);
      long g = number(argv[3], 255);
      long b = number(argv[4], 255);

      if (r >= 0 && g >= 0 && b >= 0)
        {
          g_colour = (uint32_t)(r << 16 | g << 8 | b);
          return 0;
        }
    }

  return usage();
}

int main(int argc, char *argv[])
{
  if (g_started)
    {
      return command(argc, argv);
    }

  g_started = true;
  task_create("control", 120, 3072, control_task, NULL);
  return nsh_main(1, argv);
}
