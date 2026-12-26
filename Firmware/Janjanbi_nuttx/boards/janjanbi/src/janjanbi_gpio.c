/* Power latch and button, as /dev/latch and /dev/button.
 * SPDX-License-Identifier: Apache-2.0
 *
 * NuttX's example GPIO code drives its outputs low at start-up. That would
 * switch this board off, so the latch is handled here instead.
 */

#include <nuttx/config.h>

#include <errno.h>
#include <stdbool.h>

#include <nuttx/ioexpander/gpio.h>

#include <arch/board/board.h>
#include <arch/chip/gpio_sig_map.h>

#include "espressif/esp_gpio.h"
#include "janjanbi.h"

static int latch_read(struct gpio_dev_s *dev, bool *value)
{
  *value = esp_gpioread(JANJANBI_PIN_LATCH);
  return 0;
}

static int latch_write(struct gpio_dev_s *dev, bool value)
{
  esp_gpiowrite(JANJANBI_PIN_LATCH, value);
  return 0;
}

static int button_read(struct gpio_dev_s *dev, bool *value)
{
  *value = esp_gpioread(JANJANBI_PIN_BUTTON);
  return 0;
}

/* Changing either pin's type could cut the power or hide the button. */

static int fixed_pintype(struct gpio_dev_s *dev, enum gpio_pintype_e type)
{
  return -EPERM;
}

static const struct gpio_operations_s g_latch_ops =
{
  .go_read       = latch_read,
  .go_write      = latch_write,
  .go_setpintype = fixed_pintype,
};

static const struct gpio_operations_s g_button_ops =
{
  .go_read       = button_read,
  .go_setpintype = fixed_pintype,
};

static struct gpio_dev_s g_latch =
{
  .gp_pintype = GPIO_OUTPUT_PIN,
  .gp_ops     = &g_latch_ops,
};

static struct gpio_dev_s g_button =
{
  .gp_pintype = GPIO_INPUT_PIN,
  .gp_ops     = &g_button_ops,
};

void janjanbi_latch_early(void)
{
  /* Set the level first, then enable the output: no low pulse. */

  esp_gpiowrite(JANJANBI_PIN_LATCH, true);
  esp_gpio_matrix_out(JANJANBI_PIN_LATCH, SIG_GPIO_OUT_IDX, false, false);
  esp_configgpio(JANJANBI_PIN_LATCH, INPUT | OUTPUT);

  /* R1 and R3 set the level. An internal pull-down would hide a press. */

  esp_configgpio(JANJANBI_PIN_BUTTON, INPUT);
}

int janjanbi_gpio_init(void)
{
  int ret = gpio_pin_register_byname(&g_latch, "latch");
  int ret2 = gpio_pin_register_byname(&g_button, "button");

  return ret < 0 ? ret : ret2;
}
