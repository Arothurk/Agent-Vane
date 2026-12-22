// SPDX-License-Identifier: Apache-2.0
/* v0.9 COMMAND DECK 2x3 hub + dynamic (2..6 row) settings subpages +
 * direct-touch hit tests and control adjust semantics. */
#pragma once

#include <stdint.h>
#include "av_ui_state.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Hub 2x3 tile grid; selected tile comes from ui->hub_row (clamped 0..5).
 * Selection/icon accents follow av_accent_color(ui->accent_theme). */
void av_hub_draw_ui(const av_ui_state_t *ui, uint32_t tick);

/* Settings subpage ui->subpage with selected row ui->sub_row; values/labels
 * come from av_ui_setting_text(). Supports 2..6 rows (DISPLAY 6, SYSTEM 5)
 * with the v0.9 fixed layout contract; row controls reflect hit_adjust(). */
void av_subpage_draw_ui(const av_ui_state_t *ui, uint32_t tick);

/* v0.9 direct-touch hit tests (480x480 integer coordinates):
 * av_hub_hit_row: 2x3 tile rects (200x98, 8 px gaps) + 2 px tolerance;
 *   returns tile index 0..5 or -1. Expanded zones never overlap.
 * av_subpage_hit_row: setting row cards x=28..452 from the same fixed layout
 *   helper used by av_subpage_draw_ui(), half-open rects expanded by a 2 px
 *   touch tolerance on every side (hit x [26,454), y [ry-2, ry+h+2));
 *   returns row 0..av_ui_setting_count(page)-1 or -1 when outside a row.
 *   Fixed layouts: 6 rows y0=112 h=48 gap=6; 5 rows y0=120 h=54 gap=8;
 *   4 rows y0=121 h=70 gap=10; 3 rows y0=136 h=84 gap=14;
 *   2 rows y0=169 h=98 gap=18.
 * av_subpage_hit_adjust: direct-control semantics for a tap:
 *   -2 = no row (ignored),
 *    0 = select-only row (About, Quiet hours, Pair device rows),
 *   +1 = toggle rows (any x) / numeric+enum rows with x >= 300,
 *   -1 = numeric+enum rows with 250 <= x < 300.
 *   Numeric/enum rows with x < 250 select only (0). */
int av_hub_hit_row(int x, int y);
int av_subpage_hit_row(int x, int y, av_ui_subpage_t page);
int av_subpage_hit_adjust(int x, int y, av_ui_subpage_t page);

#ifdef __cplusplus
}
#endif
