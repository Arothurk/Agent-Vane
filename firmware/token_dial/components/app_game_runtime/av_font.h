// SPDX-License-Identifier: Apache-2.0
/* Crisp OFL typography for Token Dial (Rajdhani + JetBrains Mono). */
#pragma once

#include <stdint.h>
#include "raylib_lite_raylib.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef enum {
    AV_FACE_DISPLAY = 0,      /* Rajdhani SemiBold */
    AV_FACE_DISPLAY_BOLD = 1, /* Rajdhani Bold */
    AV_FACE_MONO = 2,         /* JetBrains Mono Medium */
    AV_FACE_CJK = 3           /* Noto Sans SC (ASCII + symbols + curated CJK subset) */
} av_font_face_t;

/* All functions are pure lookups over static glyph data (no allocation).
 * y_top is the top of the line box returned by av_font_line_height().
 * tracking adds extra pixels between glyphs (0..3 typical). */
int av_font_line_height(av_font_face_t face, int px);
int av_font_cap_height(av_font_face_t face, int px);
int av_text_measure(av_font_face_t face, int px, int tracking, const char *text);

void av_text_draw(av_font_face_t face, int px, int tracking,
                  const char *text, int x, int y_top, Color color);

void av_text_draw_centered(av_font_face_t face, int px, int tracking,
                           const char *text, int center_x, int y_top, Color color);

void av_text_draw_right(av_font_face_t face, int px, int tracking,
                        const char *text, int right_x, int y_top, Color color);

#ifdef __cplusplus
}
#endif
