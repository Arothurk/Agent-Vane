// SPDX-License-Identifier: Apache-2.0
/* v0.8 DETAIL screen: PULSE / LEDGER / LOG tabs with direct-touch hit tests. */
#pragma once

#include <stdbool.h>
#include <stdint.h>
#include "../app_game/include/app_game.h"
#include "av_ui_state.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Clears background, draws top bar (back chevron + brand + LIVE/DEMO), tab
 * strip (PULSE / LEDGER / LOG), active tab content and contextual hint.
 * Allocation-free. */
void av_detail_draw(const av_ui_state_t *ui, const av_game_view_t *view, uint32_t tick);

/* v2.0 drag-preview layer: same as av_detail_draw without clearing the
 * framebuffer. */
void av_detail_draw_layer(const av_ui_state_t *ui, const av_game_view_t *view,
                          uint32_t tick);

/* v2.7 cache split: static base omits the breathing LIVE dot; the overlay
 * restores it on cached blits. */
void av_detail_draw_layer_base(const av_ui_state_t *ui,
                               const av_game_view_t *view, uint32_t tick);
void av_detail_draw_live_overlay(const av_ui_state_t *ui,
                                 const av_game_view_t *view, uint32_t tick);

/* v0.8 direct-touch hit tests (480x480 integer coordinates, >=4 px tolerance
 * around the drawn tab strip / PULSE window cards). Return -1 when outside. */
int av_detail_hit_tab(int x, int y);     /* 0=PULSE, 1=LEDGER, 2=LOG, -1 */
int av_detail_hit_window(int x, int y);  /* 0=5H, 1=WK, 2=30D, -1 */

/* v1.0 DETAIL bottom-left back pill (fixed hot zone x in [24,116],
 * y in [430,460)). Implemented in av_detail_screen.c; runtime checks this
 * before tabs/windows so the pill wins over overlapping card hit padding. */
bool av_detail_hit_back_pill(int x, int y);

#ifdef __cplusplus
}
#endif
