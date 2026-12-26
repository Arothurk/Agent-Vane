// SPDX-License-Identifier: Apache-2.0
/* Token Dial v2.6 NIGHT DIAL standby renderer (FULL / LITE / SLEEP).
 *
 * FULL (DIM) : 300-degree ring (240,236 R96 w6), clock, remaining %, WK/30D
 *              row and reset row, honest LIVE/STALE/DEMO/UNPAIRED states.
 * LITE (AOD) : same geometry at w5 with dimmer track; no WK/30D or reset row.
 * SLEEP      : pure black framebuffer (runtime presents one entry frame then
 *              stops submitting frames).
 * No breathing halo, no glow animation, no voice overlay, no fade.
 */
#pragma once

#include <stdbool.h>
#include <stdint.h>

#include "../app_game/include/app_game.h"
#include "av_ui_state.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Render the current standby frame (clears to VOID for SLEEP/unknown). */
void av_power_draw(const av_ui_state_t *ui, const av_game_view_t *view,
                   uint32_t tick);

/* Two-level frame gate keys for the runtime:
 * immediate_key changes on mode/state/clock-minute/night/shift/lens/labels;
 * values_key changes only when displayed percentages change (deferred while
 * the last standby frame is younger than 60 s). */
void av_power_frame_keys(const av_ui_state_t *ui, const av_game_view_t *view,
                         uint32_t tick, uint32_t *immediate_key,
                         uint32_t *values_key);

/* Effective CO5300 0x51 brightness target (%) for ui->power:
 * ACTIVE user, DIM min(user, 30) / night 20, LITE 20 / night 15, SLEEP 0. */
int av_power_brightness_target(const av_ui_state_t *ui,
                               const av_game_view_t *view);

#ifdef __cplusplus
}
#endif
