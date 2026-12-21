// SPDX-License-Identifier: Apache-2.0
/* Private glyph-table layout shared by av_font.c and the generated
 * av_font_data_*.c tables. All data is immutable and lives in flash. */
#pragma once

#include <stdint.h>

/* Glyph table index layout (matches tools/build_firmware_fonts.py):
 *   0..94   ASCII U+0020..U+007E (index = codepoint - 0x20)
 *   95..102 extra symbols in the order listed below.
 *
 * AV_FACE_CJK uses the same 0..102 prefix, followed by every remaining
 * non-ASCII codepoint from av_ui_cjk_strings.txt in ascending order. The
 * sorted av_font_cjk_codepoints[] table maps those codepoints to indices
 * AV_FONT_GLYPH_COUNT + i (binary searched by av_font.c). */
enum {
    AV_FONT_GLYPH_COUNT = 103,
    AV_GLYPH_MIDDLE_DOT = 95,    /* U+00B7 */
    AV_GLYPH_EN_DASH = 96,       /* U+2013 */
    AV_GLYPH_EM_DASH = 97,       /* U+2014 */
    AV_GLYPH_RIGHT_ARROW = 98,   /* U+2192 */
    AV_GLYPH_LEFT_ARROW = 99,    /* U+2190 */
    AV_GLYPH_APPROX = 100,       /* U+2248 */
    AV_GLYPH_BLACK_CIRCLE = 101, /* U+25CF */
    AV_GLYPH_BULLET = 102        /* U+2022 */
};

/* One rasterized glyph, tightly cropped to its non-zero alpha bounds.
 *
 * bits    PackBits stream expanding to width*height bytes of 8-bit alpha in
 *         row-major order. Token c: if c < 128, copy the next c+1 bytes
 *         literally; if c >= 128, repeat the next byte 257-c times (2..129).
 *         NULL for glyphs with width == 0 or height == 0 (space).
 * advance Pen advance in whole pixels (including side bearings).
 * width   Tight mask width in pixels.
 * height  Tight mask height in pixels.
 * x_off   Left edge of the mask relative to the pen origin.
 * y_off   Top edge of the mask relative to the baseline (negative = above).
 *
 * The generator asserts every field fits these integer ranges. */
typedef struct {
    const uint8_t *bits;
    uint8_t advance;
    uint8_t width;
    uint8_t height;
    int8_t x_off;
    int8_t y_off;
} av_glyph_t;

/* Metrics and glyphs for one face at one pixel size. */
typedef struct {
    int16_t px;
    int16_t line_height; /* ascent + descent of the face's line box */
    int16_t ascent;      /* baseline offset from the top of the line box */
    int16_t cap_height;  /* ink height of uppercase 'H' in pixels */
    const av_glyph_t *glyphs; /* AV_FONT_GLYPH_COUNT entries */
} av_font_size_t;

/* Sorted (ascending px) size table for a face. */
typedef struct {
    const av_font_size_t *sizes;
    int count;
} av_font_face_tables_t;

extern const av_font_face_tables_t av_font_data_display;
extern const av_font_face_tables_t av_font_data_display_bold;
extern const av_font_face_tables_t av_font_data_mono;
extern const av_font_face_tables_t av_font_data_cjk;

/* AV_FACE_CJK additional glyph index: sorted non-ASCII codepoints beyond the
 * fixed 103-glyph prefix (ASCII + eight symbols). Glyph index = 103 + i. */
extern const uint32_t av_font_cjk_codepoints[];
extern const uint16_t av_font_cjk_codepoint_count;
