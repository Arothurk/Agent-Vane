// SPDX-License-Identifier: Apache-2.0
/* v0.8 COMMAND DECK 2x3 hub + 6 settings subpages + direct-touch hit tests. */
#pragma once

#include <stdint.h>
#include "av_ui_state.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Hub 2x3 tile grid; selected tile comes from ui->hub_row (clamped 0..5). */
void av_hub_draw_ui(const av_ui_state_t *ui, uint32_t tick);

/* Settings subpage ui->subpage with selected row ui->sub_row; values/labels
 * come from av_ui_setting_text(). */
void av_subpage_draw_ui(const av_ui_state_t *ui, uint32_t tick);

/* v0.8 direct-touch hit tests (480x480 integer coordinates).
 * av_hub_hit_row: 2x3 tile rects (200x98, 8 px gaps) + 2 px tolerance;
 *   returns tile index 0..5 or -1. Expanded zones never overlap.
 * av_subpage_hit_row: setting row rects from the same layout helper used by
 *   av_subpage_draw_ui() + 2 px tolerance; returns row
 *   0..av_ui_setting_count(page)-1 or -1. */
int av_hub_hit_row(int x, int y);
int av_subpage_hit_row(int x, int y, av_ui_subpage_t page);

#ifdef __cplusplus
}
#endif
