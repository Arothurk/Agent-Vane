// SPDX-License-Identifier: Apache-2.0
/* v0.8 ABOUT / gesture guide screen. */
#pragma once

#include <stdint.h>
#include "av_ui_state.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Full 480x480 screen: version, privacy line, gesture cheat sheet, back hint.
 * Self-clears background; allocation-free; respects ui->lang/reduce_motion. */
void av_about_draw(const av_ui_state_t *ui, uint32_t tick);

#ifdef __cplusplus
}
#endif
