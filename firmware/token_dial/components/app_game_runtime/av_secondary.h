// SPDX-License-Identifier: Apache-2.0
/* Secondary screens: PULSE detail and COMMAND DECK hub. */
#pragma once

#include <stdint.h>
#include "../app_game/include/app_game.h"

#ifdef __cplusplus
extern "C" {
#endif

enum { AV_HUB_ROWS = 6 };

void av_pulse_draw(const av_game_view_t *view, uint32_t tick);
void av_hub_draw(int selected_row, uint32_t tick);

#ifdef __cplusplus
}
#endif
