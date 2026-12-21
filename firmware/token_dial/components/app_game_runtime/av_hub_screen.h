// SPDX-License-Identifier: Apache-2.0
/* v0.4 COMMAND DECK hub + 6 settings subpages. */
#pragma once

#include <stdint.h>
#include "av_ui_state.h"

#ifdef __cplusplus
extern "C" {
#endif

/* 6-row Hub; selected row comes from ui->hub_row (clamped 0..5). */
void av_hub_draw_ui(const av_ui_state_t *ui, uint32_t tick);

/* Settings subpage ui->subpage with selected row ui->sub_row; values/labels
 * come from av_ui_setting_text(). */
void av_subpage_draw_ui(const av_ui_state_t *ui, uint32_t tick);

#ifdef __cplusplus
}
#endif
