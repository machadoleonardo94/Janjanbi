/* Registers the devices the application uses.
 * SPDX-License-Identifier: Apache-2.0
 */

#include <nuttx/config.h>

#include <errno.h>
#include <syslog.h>

#include <nuttx/fs/fs.h>
#include <nuttx/leds/ws2812.h>

#include <arch/board/board.h>

#include "esp_board_adc.h"
#include "espressif/esp_rmt.h"
#include "espressif/esp_ws2812.h"
#include "janjanbi.h"

/* ADC channels 1 to 4 are the strip, a free pin, the button and the latch.
 * Turning one on would take that pin away from its real job.
 */

#if defined(CONFIG_ESPRESSIF_ADC_1_CH1) || \
    defined(CONFIG_ESPRESSIF_ADC_1_CH2) || \
    defined(CONFIG_ESPRESSIF_ADC_1_CH3) || \
    defined(CONFIG_ESPRESSIF_ADC_1_CH4)
#  error "Only ADC1 channel 0 may be enabled on this board"
#endif

/* The system log waits forever on a USB console with no PC attached. */

#ifndef CONFIG_RAMLOG_SYSLOG
#  error "The system log must go to memory on this board"
#endif

static int strip_init(void)
{
  struct rmt_dev_s *rmt = esp_rmt_tx_init(JANJANBI_PIN_STRIP);

  if (rmt == NULL ||
      esp_ws2812_setup("/dev/leds0", rmt, CONFIG_WS2812_LED_COUNT,
                       false) == NULL)
    {
      return -ENODEV;
    }

  return 0;
}

static void check(const char *what, int ret)
{
  if (ret < 0)
    {
      syslog(LOG_ERR, "janjanbi: %s failed: %d\n", what, ret);
    }
}

/* One failed part must not stop the others: the button has to keep working
 * so that the board can still be switched off.
 */

int janjanbi_bringup(void)
{
  check("latch and button", janjanbi_gpio_init());
#ifdef CONFIG_FS_PROCFS
  check("procfs", nx_mount(NULL, "/proc", "procfs", 0, NULL));
#endif
  check("strip", strip_init());
  check("battery", board_adc_init());
  return 0;
}
