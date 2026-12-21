// SPDX-License-Identifier: Apache-2.0
/* v0.4 DETAIL screen: PULSE / LEDGER / LOG tabs. */
#pragma once

#include <stdint.h>
#include "../app_game/include/app_game.h"
#include "av_ui_state.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Clears background, draws top bar, tab strip (PULSE / LEDGER / LOG), active
 * tab content and contextual hint. Allocation-free. */
void av_detail_draw(const av_ui_state_t *ui, const av_game_view_t *view, uint32_t tick);

#ifdef __cplusplus
}
#endif
