/* Start-up entry points called by NuttX.
 * SPDX-License-Identifier: Apache-2.0
 */

#include <nuttx/config.h>

#include "janjanbi.h"

/* Runs before any driver. The user is still holding the button here, so
 * keep the power on before doing anything else.
 */

void esp_board_initialize(void)
{
  janjanbi_latch_early();
}

#ifdef CONFIG_BOARD_LATE_INITIALIZE
void board_late_initialize(void)
{
  janjanbi_bringup();
}
#endif
