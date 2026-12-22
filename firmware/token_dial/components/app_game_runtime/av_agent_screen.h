// SPDX-License-Identifier: Apache-2.0
/* Token Dial v1.0 AGENT DECK screen (AV_UI_AGENTS) + direct-touch hit tests. */
#pragma once

#include <stdbool.h>
#include <stdint.h>

#include "av_ui_state.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Full 480x480 screen: clears background to VOID, draws the shared top bar
 * (back chevron, "AGENT DECK // OPENCODE", fixed-semantic LIVE/DEMO),
 * "N ACTIVE · M SESSIONS" subtitle, up to four session cards from
 * av_agent_snapshot() (or the centered empty state), bottom hint and the
 * STOP capsule when count > 0. Selection comes from the authoritative
 * av_agent_selected(); ui supplies live / accent_theme / reduce_motion.
 * NULL ui renders defaults. Allocation-free, every ink pixel stays inside
 * [24,456] x [20,460]. */
void av_agent_screen_draw_ui(const av_ui_state_t *ui, uint32_t tick);

/* Direct-touch hit tests (480x480 integer coordinates, half-open rects):
 *   av_agent_hit_row: card i occupies x in [28,452), y in
 *     [88 + i*82, 88 + i*82 + 76), expanded by 2 px on every side
 *     (x in [26,454), y in [row_y-2, row_y+78)); returns 0..3 or -1.
 *     Returns -1 when count == 0 or the position falls in a gap/dead band or
 *     on a row >= count.
 *   av_agent_hit_stop: true when count > 0 and (x,y) is inside the STOP
 *     capsule rect x in [356,452], y in [424,454] expanded by 3 px:
 *     x in [353,455), y in [421,457). */
int av_agent_hit_row(int x, int y);
bool av_agent_hit_stop(int x, int y);

#ifdef __cplusplus
}
#endif
