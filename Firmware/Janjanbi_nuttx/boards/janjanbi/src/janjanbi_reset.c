/* Used by the "reboot" command.
 * SPDX-License-Identifier: Apache-2.0
 */

#include <nuttx/config.h>

#include <nuttx/arch.h>
#include <nuttx/board.h>

#include "espressif/esp_systemreset.h"

#ifdef CONFIG_BOARDCTL_RESET
int board_reset(int status)
{
  up_systemreset();
  return 0;
}
#endif
