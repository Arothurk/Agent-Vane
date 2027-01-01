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

/* True while the 260 ms arc transition is still advancing (legacy helper). */
bool av_main_screen_animating(void);

/* v2.7: bounded by the 8-tick sweep window; runtime uses this predicate so an
 * interrupted MAIN sweep cannot stall idle redraws on any screen. */
bool av_main_screen_animating_at(uint32_t tick);

/* Complete a due sweep (from_pct := to_pct); returns true on transition. */
bool av_main_screen_anim_finish_if_due(uint32_t tick);

/* tick is the 30 Hz monotonic runtime update counter. Allocation-free. */
void av_main_screen_draw(const av_game_view_t *view, uint32_t tick);

/* v0.4 ui-aware main dial: language, large type, low-battery demo,
 * reduce-motion, card/glow polish. Uses the same animation state. */
void av_main_screen_draw_ui(const av_ui_state_t *ui, const av_game_view_t *view,
                            uint32_t tick);

/* v2.0 drag-preview layer: draws without clearing the framebuffer and, when
 * animate is false, reads the arc animation without mutating its state (used
 * for the adjacent lens layer during a carousel drag). */
void av_main_screen_draw_ui_layer(const av_ui_state_t *ui,
                                  const av_game_view_t *view,
                                  uint32_t tick, bool animate);

/* v2.7 cache split: base layer omits the dynamic LIVE dot and ring cap so a
 * static PSRAM snapshot can be blitted, then the live overlay is drawn on top
 * every frame at 10 Hz without a full vector redraw. */
void av_main_screen_draw_ui_layer_base(const av_ui_state_t *ui,
                                       const av_game_view_t *view,
                                       uint32_t tick, bool animate);
void av_main_screen_draw_live_overlay(const av_ui_state_t *ui,
                                      const av_game_view_t *view,
                                      uint32_t tick, bool follow_animation);

#ifdef __cplusplus
}
#endif
