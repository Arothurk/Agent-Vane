// SPDX-License-Identifier: Apache-2.0
/* Main RUNWAY dial screen (v0.3 crisp renderer with 260 ms arc transition). */
#pragma once

#include <stdint.h>
#include "../app_game/include/app_game.h"
#include "av_ui_state.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Reset animation state; next draw snaps directly to the view value. */
void av_main_screen_reset(void);

/* tick is the 30 Hz monotonic runtime update counter. Allocation-free. */
void av_main_screen_draw(const av_game_view_t *view, uint32_t tick);

/* v0.4 ui-aware main dial: language, large type, low-battery demo,
 * reduce-motion, card/glow polish. Uses the same animation state. */
void av_main_screen_draw_ui(const av_ui_state_t *ui, const av_game_view_t *view,
                            uint32_t tick);

#ifdef __cplusplus
}
#endif
