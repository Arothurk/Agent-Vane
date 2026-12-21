// SPDX-License-Identifier: Apache-2.0
/* v0.4 preview screens for DIM / AOD / SLEEP power modes. */
#pragma once

#include <stdint.h>
#include "../app_game/include/app_game.h"
#include "av_ui_state.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Called when ui->power != AV_POWER_ACTIVE. DIM dims the main dial,
 * AOD draws the minimal 300-degree / 5H / percentage view,
 * SLEEP keeps the AMOLED black. */
void av_power_draw(const av_ui_state_t *ui, const av_game_view_t *view, uint32_t tick);

#ifdef __cplusplus
}
#endif
