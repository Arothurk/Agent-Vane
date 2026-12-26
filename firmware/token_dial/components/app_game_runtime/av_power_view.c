// SPDX-License-Identifier: Apache-2.0
/*
 * Token Dial v2.6 NIGHT DIAL standby screens (FULL / LITE / SLEEP).
 *
 * One restrained instrument: pure black canvas, a single 300-degree open ring
 * centered at (240,236) R=96 (stroke 6 px FULL, 5 px LITE), window label +
 * local clock + remaining % inside, WK/30D and RESET rows below in FULL.
 * State honesty: LIVE solid arc + accent cap; STALE ash bead ring + ~NN% with
 * extrapolated clock until 120 s then centered %; DEMO/UNPAIRED only appear as
 * explicit manual previews (no live ring, no fake clock). Idle runtime keeps
 * DEMO/UNPAIRED/expired STALE out of automatic standby (goes to SLEEP).
 *
 * Zero animation: no halo, no breathing, no fade; the whole content group
 * shifts on a deterministic 2 px / 10 min four-phase cycle for burn-in
 * protection. Every colour comes from av_theme.h / av_accent_color or
 * av_with_alpha; text uses whole colours (BONE/ASH/DIM_BONE/semantic).
 */
#include <math.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "av_draw.h"
#include "av_font.h"
#include "av_power_view.h"
#include "av_standby_model.h"
#include "av_theme.h"

#define PW_DEG2RAD (3.14159265358979323846f / 180.0f)
#define PW_UTF8_MIDDOT "\xC2\xB7"
#define PW_UTF8_EMDASH "\xE2\x80\x94"
#define PW_UTF8_APPROX "~"

/* Ring geometry shared by FULL and LITE. */
enum {
    PW_CX = 240,
    PW_CY = 236,
    PW_R = 96,
    PW_W_FULL = 6,
    PW_W_LITE = 5,
    PW_W_BEAD = 4,
    PW_SHIFT_PX = 2,
    PW_LABEL_CAP_TOP = 168,
    PW_CLOCK_CAP_TOP = 198,
    PW_VALUE_CAP_TOP = 250,
    PW_VALUE_SOLO_CAP_TOP = 212,
    PW_TOP_CAP_TOP = 88,
    PW_WK_CAP_TOP = 356,
    PW_RESET_CAP_TOP = 386,
    PW_TRACK_ALPHA_FULL = 200,
    PW_TRACK_ALPHA_LITE = 140,
    PW_BEAD_DASH_DEG_X10 = 58, /* 5.8 deg ~ 9.7 px at R96 */
    PW_BEAD_GAP_DEG_X10 = 48   /* 4.8 deg ~ 8.0 px at R96 */
};

typedef enum {
    PW_MODE_NONE = 0,
    PW_MODE_FULL,
    PW_MODE_LITE,
    PW_MODE_SLEEP
} pw_mode_t;

typedef enum {
    PW_KIND_LIVE = 0,
    PW_KIND_STALE,
    PW_KIND_DEMO,
    PW_KIND_UNPAIRED
} pw_kind_t;

typedef enum {
    PW_LIVE_NORMAL = 0,
    PW_LIVE_PACE,
    PW_LIVE_WARN80,
    PW_LIVE_CRIT95,
    PW_LIVE_OVER
} pw_live_t;

typedef struct {
    pw_mode_t mode;
    pw_kind_t kind;
    pw_live_t live;
    int provider;
    int lens;
    int hero_pct;
    int week_pct;
    int extra_pct;
    bool has_extra;
    bool show_30d;
    char reset_clock[8];
    char week_reset_clock[16];
    int clock_sod;
    int clock_minute;
    bool clock_valid;
    bool clock_eligible;
    int stale_min;
    bool night;
    int shift_phase;
    int ox;
    int oy;
    int accent_theme;
} pw_scene_t;

_Static_assert((int)AV_POWER_ACTIVE == (int)AV_STANDBY_POWER_ACTIVE,
               "standby power enum mismatch (ACTIVE)");
_Static_assert((int)AV_POWER_AOD == (int)AV_STANDBY_POWER_AOD,
               "standby power enum mismatch (AOD)");
_Static_assert((int)AV_POWER_DIM == (int)AV_STANDBY_POWER_DIM,
               "standby power enum mismatch (DIM)");
_Static_assert((int)AV_POWER_SLEEP == (int)AV_STANDBY_POWER_SLEEP,
               "standby power enum mismatch (SLEEP)");

static int pw_clamp_int(int v, int lo, int hi)
{
    if (v < lo) {
        return lo;
    }
    if (v > hi) {
        return hi;
    }
    return v;
}

/* Safe empty view matching av_game_view(NULL): unpaired, no data. */
static av_game_view_t pw_safe_view(void)
{
    av_game_view_t view;
    memset(&view, 0, sizeof(view));
    view.provider = AV_PROVIDER_CLAUDE;
    view.phase = AV_PHASE_UNPAIRED;
    view.demo = true;
    view.hero_left_pct = -1;
    view.week_left_pct = 0;
    view.eta_minutes = -1;
    view.extra_left_pct = -1;
    view.observed_second_of_day = -1;
    memcpy(view.reset_clock, "--:--", 6);
    memcpy(view.week_reset_clock, "--:--", 6);
    return view;
}

static const char *pw_window_label(int lens)
{
    switch (lens) {
    case 1:
        return "WK";
    case 2:
        return "30D";
    case 0:
    default:
        return "5H";
    }
}

static pw_mode_t pw_mode_for_power(av_ui_power_t power)
{
    switch (power) {
    case AV_POWER_DIM:
        return PW_MODE_FULL;
    case AV_POWER_AOD:
        return PW_MODE_LITE;
    case AV_POWER_SLEEP:
        return PW_MODE_SLEEP;
    case AV_POWER_ACTIVE:
    default:
        return PW_MODE_NONE;
    }
}

static void pw_build_scene(const av_ui_state_t *ui,
                           const av_game_view_t *view, uint32_t tick,
                           pw_scene_t *s)
{
    memset(s, 0, sizeof(*s));
    if (!ui) {
        s->mode = PW_MODE_NONE;
        return;
    }
    av_game_view_t safe = pw_safe_view();
    const av_game_view_t *v = view ? view : &safe;

    s->mode = pw_mode_for_power(ui->power);
    s->accent_theme = ui->accent_theme;
    s->provider = (int)v->provider;
    if (s->provider < 0 || s->provider >= (int)AV_PROVIDER_COUNT) {
        s->provider = 0;
    }
    s->hero_pct = v->hero_left_pct;
    s->week_pct = pw_clamp_int(v->week_left_pct, 0, 100);
    s->extra_pct = v->extra_left_pct;
    s->has_extra = v->extra_left_pct >= 0;
    s->show_30d = ui->show_30d;
    s->lens = av_standby_lens(ui->default_lens, ui->show_30d, s->has_extra);
    memcpy(s->reset_clock, v->reset_clock, sizeof(s->reset_clock));
    s->reset_clock[sizeof(s->reset_clock) - 1] = '\0';
    memcpy(s->week_reset_clock, v->week_reset_clock,
           sizeof(s->week_reset_clock));
    s->week_reset_clock[sizeof(s->week_reset_clock) - 1] = '\0';

    /* Honest state classification (mirrors resolve_view flags). */
    if (ui->stale) {
        s->kind = PW_KIND_STALE;
    } else if (ui->live) {
        if (v->demo || v->phase == AV_PHASE_DEMO) {
            s->kind = PW_KIND_DEMO;
        } else if (v->phase == AV_PHASE_UNPAIRED || v->hero_left_pct < 0) {
            s->kind = PW_KIND_UNPAIRED;
        } else if (v->phase == AV_PHASE_STALE ||
                   v->phase == AV_PHASE_OFFLINE) {
            s->kind = PW_KIND_STALE;
        } else {
            s->kind = PW_KIND_LIVE;
        }
    } else if (v->phase == AV_PHASE_UNPAIRED || v->hero_left_pct < 0) {
        s->kind = PW_KIND_UNPAIRED;
    } else {
        s->kind = PW_KIND_DEMO;
    }

    switch (v->phase) {
    case AV_PHASE_PACE:
        s->live = PW_LIVE_PACE;
        break;
    case AV_PHASE_WARN80:
        s->live = PW_LIVE_WARN80;
        break;
    case AV_PHASE_CRIT95:
        s->live = PW_LIVE_CRIT95;
        break;
    case AV_PHASE_OVER:
        s->live = PW_LIVE_OVER;
        break;
    case AV_PHASE_NORMAL:
    default:
        s->live = PW_LIVE_NORMAL;
        break;
    }

    s->clock_eligible = (s->kind == PW_KIND_LIVE || s->kind == PW_KIND_STALE);
    s->clock_sod = av_standby_sod_after(v->observed_second_of_day,
                                        v->age_seconds);
    s->clock_valid =
        s->clock_eligible &&
        av_standby_clock_visible(s->kind == PW_KIND_STALE, v->age_seconds,
                                 v->observed_second_of_day);
    s->clock_minute =
        s->clock_valid ? av_standby_clock_minute(s->clock_sod) : -1;
    s->stale_min =
        (s->kind == PW_KIND_STALE) ? av_standby_stale_minutes(v->age_seconds)
                                   : 0;
    s->night = s->clock_eligible &&
               av_standby_night_active(ui->dnd, s->clock_valid,
                                       s->clock_sod);
    s->shift_phase = av_standby_shift_phase(s->clock_valid, s->clock_sod,
                                            tick);
    av_standby_shift_offset(s->shift_phase, &s->ox, &s->oy);
}

/* ------------------------------------------------------------------------- */
/* Typography / colour helpers                                               */
/* ------------------------------------------------------------------------- */
static int pw_cap_pad(av_font_face_t face, int px)
{
    int lh = av_font_line_height(face, px);
    int ch = av_font_cap_height(face, px);
    int pad = (lh - ch) / 2;
    return pad < 0 ? 0 : pad;
}

static int pw_y_cap_top(av_font_face_t face, int px, int cap_top)
{
    return cap_top - pw_cap_pad(face, px);
}

static Color pw_live_color(pw_live_t live)
{
    switch (live) {
    case PW_LIVE_WARN80:
        return AV_COL_CAUTION;
    case PW_LIVE_CRIT95:
        return AV_COL_CRITICAL;
    case PW_LIVE_OVER:
        return AV_COL_OVER;
    case PW_LIVE_NORMAL:
    case PW_LIVE_PACE:
    default:
        return AV_COL_BONE;
    }
}

static bool pw_clock_str_valid(const char *s)
{
    if (!s || !s[0]) {
        return false;
    }
    size_t n = strlen(s);
    if (n > 15u) {
        return false;
    }
    bool digit = false;
    for (size_t i = 0; i < n; ++i) {
        unsigned char c = (unsigned char)s[i];
        if (c < 0x20u || c > 0x7eu) {
            return false;
        }
        if (c >= '0' && c <= '9') {
            digit = true;
        }
    }
    return digit;
}

static void pw_format_value(char *out, size_t cap, int pct, bool tilde)
{
    int v = pw_clamp_int(pct, 0, 100);
    if (tilde) {
        snprintf(out, cap, PW_UTF8_APPROX "%d%%", v);
    } else {
        snprintf(out, cap, "%d%%", v);
    }
}

/* ------------------------------------------------------------------------- */
/* Vector bits                                                               */
/* ------------------------------------------------------------------------- */
static void pw_polar(const pw_scene_t *s, float deg, float radius, float *x,
                     float *y)
{
    float a = deg * PW_DEG2RAD;
    *x = (float)(PW_CX + s->ox) + cosf(a) * radius;
    *y = (float)(PW_CY + s->oy) + sinf(a) * radius;
}

/* 14x12 speaker + slash glyph for quiet hours (ASH). */
static void pw_draw_dnd_glyph(float x, float cy)
{
    float top = cy - 6.0f;
    av_draw_rect_aa(x + 1.0f, top + 4.0f, 4.0f, 4.0f, AV_COL_ASH);
    av_draw_line_aa(x + 5.0f, top + 4.0f, x + 9.0f, top + 1.0f, 1.6f,
                    AV_COL_ASH);
    av_draw_line_aa(x + 9.0f, top + 1.0f, x + 9.0f, top + 11.0f, 1.6f,
                    AV_COL_ASH);
    av_draw_line_aa(x + 9.0f, top + 11.0f, x + 5.0f, top + 8.0f, 1.6f,
                    AV_COL_ASH);
    av_draw_line_aa(x + 0.5f, top + 11.5f, x + 13.5f, top + 0.5f, 3.2f,
                    AV_COL_VOID);
    av_draw_line_aa(x + 0.5f, top + 11.5f, x + 13.5f, top + 0.5f, 1.4f,
                    AV_COL_ASH);
}

/* Top-left provider + window, right-aligned status (+ DND glyph). */
static void pw_draw_top_row(const pw_scene_t *s)
{
    const int ox = s->ox;
    const int oy = s->oy;
    const int y = pw_y_cap_top(AV_FACE_MONO, 12, PW_TOP_CAP_TOP + oy);
    const int right_x = 376 + ox;
    const int row_cy = y + av_font_line_height(AV_FACE_MONO, 12) / 2;

    char left[48];
    snprintf(left, sizeof(left), "%s " PW_UTF8_MIDDOT " %s",
             av_source_label((av_provider_t)s->provider),
             pw_window_label(s->lens));
    av_text_draw(AV_FACE_MONO, 12, 1, left, 104 + ox, y, AV_COL_ASH);

    char status[24];
    Color st_col = AV_COL_BONE;
    bool dot_solid = false;
    bool dot_ring = false;
    Color dot_col = AV_COL_SIGNAL;
    float dot_r = 3.0f;
    float dot_stroke = 0.0f;
    float gap = 6.0f;
    switch (s->kind) {
    case PW_KIND_LIVE:
        snprintf(status, sizeof(status), "LIVE");
        st_col = AV_COL_BONE;
        dot_solid = true;
        dot_col = AV_COL_SIGNAL;
        dot_r = 3.0f;
        break;
    case PW_KIND_STALE:
        if (s->stale_min > 0) {
            snprintf(status, sizeof(status), "STALE %dm", s->stale_min);
        } else {
            snprintf(status, sizeof(status), "STALE");
        }
        st_col = AV_COL_ASH;
        dot_ring = true;
        dot_col = AV_COL_ASH;
        dot_r = 2.5f;
        dot_stroke = 1.5f;
        break;
    case PW_KIND_DEMO:
        snprintf(status, sizeof(status), "DEMO");
        st_col = AV_COL_SYNC;
        dot_ring = true;
        dot_col = AV_COL_SYNC;
        dot_r = 3.0f;
        dot_stroke = 1.5f;
        break;
    case PW_KIND_UNPAIRED:
    default:
        snprintf(status, sizeof(status), "UNPAIRED");
        st_col = AV_COL_SYNC;
        dot_ring = true;
        dot_col = AV_COL_SYNC;
        dot_r = 3.0f;
        dot_stroke = 1.5f;
        break;
    }
    int tw = av_text_measure(AV_FACE_MONO, 12, 1, status);
    int text_x = right_x - tw;
    av_text_draw(AV_FACE_MONO, 12, 1, status, text_x, y, st_col);

    float dot_cx = (float)text_x - gap - dot_r;
    if (dot_solid) {
        av_draw_disc(dot_cx, (float)row_cy, dot_r, dot_col);
    } else if (dot_ring) {
        av_draw_ring_arc(dot_cx, (float)row_cy, dot_r,
                         dot_stroke > 0.0f ? dot_stroke : 1.5f, 0.0f, 360.0f,
                         dot_col);
    }
    float status_left = dot_cx - dot_r -
                        (dot_solid ? 0.0f : dot_stroke * 0.5f);
    if (s->night) {
        float glyph_right = status_left - 12.0f;
        pw_draw_dnd_glyph(glyph_right - 14.0f, (float)row_cy);
    }
}

/* ------------------------------------------------------------------------- */
/* Main dial (ring + interior + secondary rows)                              */
/* ------------------------------------------------------------------------- */
static void pw_draw_ring(const pw_scene_t *s)
{
    const float cx = (float)(PW_CX + s->ox);
    const float cy = (float)(PW_CY + s->oy);
    const float r = (float)PW_R;
    const float w = (float)(s->mode == PW_MODE_FULL ? PW_W_FULL : PW_W_LITE);
    const unsigned track_alpha = (unsigned)(s->mode == PW_MODE_FULL
                                                ? PW_TRACK_ALPHA_FULL
                                                : PW_TRACK_ALPHA_LITE);
    Color track = av_with_alpha(AV_COL_TRACK, track_alpha);
    av_draw_ring_arc(cx, cy, r, w, AV_RING_START_DEG, AV_RING_SWEEP_DEG,
                     track);

    if (s->kind == PW_KIND_LIVE) {
        int pct = pw_clamp_int(s->hero_pct, 0, 100);
        float sweep = (s->live == PW_LIVE_OVER)
                          ? AV_RING_SWEEP_DEG
                          : (float)pct * (AV_RING_SWEEP_DEG / 100.0f);
        Color arc = pw_live_color(s->live);
        if (sweep > 0.05f) {
            av_draw_ring_arc(cx, cy, r, w, AV_RING_START_DEG, sweep, arc);
        }
        if (s->live != PW_LIVE_OVER && sweep > 0.05f) {
            float x, y;
            pw_polar(s, AV_RING_START_DEG + sweep, r, &x, &y);
            Color cap;
            if (s->live == PW_LIVE_WARN80) {
                cap = AV_COL_CAUTION;
            } else if (s->live == PW_LIVE_CRIT95) {
                cap = AV_COL_CRITICAL;
            } else {
                cap = av_accent_color(s->accent_theme);
            }
            av_draw_disc(x, y, 3.5f, cap);
        }
    } else if (s->kind == PW_KIND_STALE || s->kind == PW_KIND_UNPAIRED) {
        Color bead = (s->kind == PW_KIND_STALE) ? AV_COL_ASH : AV_COL_SYNC;
        av_draw_ring_dashed(cx, cy, r, (float)PW_W_BEAD, AV_RING_START_DEG,
                            AV_RING_SWEEP_DEG,
                            (float)PW_BEAD_DASH_DEG_X10 / 10.0f,
                            (float)PW_BEAD_GAP_DEG_X10 / 10.0f, bead);
    }
    /* DEMO preview intentionally draws only the dormant track. */
}

static void pw_draw_secondary_row(const pw_scene_t *s)
{
    if (s->mode != PW_MODE_FULL ||
        (s->kind != PW_KIND_LIVE && s->kind != PW_KIND_STALE)) {
        return;
    }
    const int y = pw_y_cap_top(AV_FACE_MONO, 16, PW_WK_CAP_TOP + s->oy);
    char v1[16];
    char v2[16];
    pw_format_value(v1, sizeof(v1), s->week_pct, s->kind == PW_KIND_STALE);
    Color val_col = (s->kind == PW_KIND_STALE) ? AV_COL_DIM_BONE : AV_COL_BONE;
    const bool add_30d = s->show_30d && s->has_extra;
    if (add_30d) {
        pw_format_value(v2, sizeof(v2), s->extra_pct,
                        s->kind == PW_KIND_STALE);
    }

    const char *segs[5];
    Color cols[5];
    int count = 0;
    segs[count] = "WK ";
    cols[count++] = AV_COL_ASH;
    segs[count] = v1;
    cols[count++] = val_col;
    if (add_30d) {
        segs[count] = "  " PW_UTF8_MIDDOT "  ";
        cols[count++] = AV_COL_ASH;
        segs[count] = "30D ";
        cols[count++] = AV_COL_ASH;
        segs[count] = v2;
        cols[count++] = val_col;
    }
    int widths[5];
    int total = 0;
    for (int i = 0; i < count; ++i) {
        widths[i] = av_text_measure(AV_FACE_MONO, 16, 1, segs[i]);
        total += widths[i];
    }
    int x = PW_CX + s->ox - total / 2;
    for (int i = 0; i < count; ++i) {
        av_text_draw(AV_FACE_MONO, 16, 1, segs[i], x, y, cols[i]);
        x += widths[i];
    }
}

static void pw_draw_reset_row(const pw_scene_t *s)
{
    if (s->mode != PW_MODE_FULL ||
        (s->kind != PW_KIND_LIVE && s->kind != PW_KIND_STALE)) {
        return;
    }
    const char *src = (s->lens == 1) ? s->week_reset_clock : s->reset_clock;
    char text[32];
    if (pw_clock_str_valid(src)) {
        snprintf(text, sizeof(text), "RESET %s", src);
    } else {
        snprintf(text, sizeof(text), "RESET " PW_UTF8_EMDASH);
    }
    int y = pw_y_cap_top(AV_FACE_MONO, 12, PW_RESET_CAP_TOP + s->oy);
    av_text_draw_centered(AV_FACE_MONO, 12, 1, text, PW_CX + s->ox, y,
                          AV_COL_ASH);
}

static void pw_draw_dial_text(const pw_scene_t *s)
{
    const int cx = PW_CX + s->ox;
    const int oy = s->oy;
    av_text_draw_centered(AV_FACE_MONO, 12, 2, pw_window_label(s->lens), cx,
                          pw_y_cap_top(AV_FACE_MONO, 12,
                                       PW_LABEL_CAP_TOP + oy),
                          AV_COL_ASH);

    if (s->kind == PW_KIND_DEMO) {
        char val[16];
        if (s->hero_pct >= 0) {
            pw_format_value(val, sizeof(val), s->hero_pct, false);
        } else {
            snprintf(val, sizeof(val), PW_UTF8_EMDASH);
        }
        av_text_draw_centered(AV_FACE_MONO, 12, 1, "SAMPLE", cx,
                              pw_y_cap_top(AV_FACE_MONO, 12, 186 + oy),
                              AV_COL_ASH);
        av_text_draw_centered(AV_FACE_DISPLAY_BOLD, 48, 0, val, cx,
                              pw_y_cap_top(AV_FACE_DISPLAY_BOLD, 48,
                                           PW_VALUE_SOLO_CAP_TOP + oy),
                              AV_COL_SYNC);
        return;
    }
    if (s->kind == PW_KIND_UNPAIRED) {
        av_text_draw_centered(AV_FACE_DISPLAY_BOLD, 32, 0, "NO DATA", cx,
                              pw_y_cap_top(AV_FACE_DISPLAY_BOLD, 32,
                                           PW_VALUE_SOLO_CAP_TOP + oy),
                              AV_COL_ASH);
        return;
    }

    const bool stale = (s->kind == PW_KIND_STALE);
    const Color val_col =
        stale ? AV_COL_DIM_BONE : pw_live_color(s->live);
    char val[16];
    if (s->hero_pct >= 0) {
        pw_format_value(val, sizeof(val), s->hero_pct, stale);
    } else if (stale) {
        snprintf(val, sizeof(val), "~" PW_UTF8_EMDASH);
    } else {
        snprintf(val, sizeof(val), PW_UTF8_EMDASH);
    }

    if (s->clock_valid && s->clock_minute >= 0) {
        int sod = s->clock_sod < 0 ? 0 : s->clock_sod;
        int hh = (sod / 3600) % 24;
        int mm = (sod / 60) % 60;
        char clock[8];
        snprintf(clock, sizeof(clock), "%02d:%02d", hh, mm);
        av_text_draw_centered(AV_FACE_DISPLAY_BOLD, 64, 0, clock, cx,
                              pw_y_cap_top(AV_FACE_DISPLAY_BOLD, 64,
                                           PW_CLOCK_CAP_TOP + oy),
                              stale ? AV_COL_DIM_BONE : AV_COL_BONE);
        av_text_draw_centered(AV_FACE_DISPLAY_BOLD, 32, 0, val, cx,
                              pw_y_cap_top(AV_FACE_DISPLAY_BOLD, 32,
                                           PW_VALUE_CAP_TOP + oy),
                              val_col);
    } else {
        av_text_draw_centered(AV_FACE_DISPLAY_BOLD, 48, 0, val, cx,
                              pw_y_cap_top(AV_FACE_DISPLAY_BOLD, 48,
                                           PW_VALUE_SOLO_CAP_TOP + oy),
                              val_col);
    }
}

static void pw_draw_demo_hatch(const pw_scene_t *s)
{
    const int x = 128 + s->ox;
    const int y = 76 + s->oy;
    const int w = 224;
    const int h = 4;
    DrawRectangle(x, y, w, h, av_with_alpha(AV_COL_SYNC, 36));
    Color slash = av_with_alpha(AV_COL_SYNC, 220);
    for (int i = 0; i + 4 <= w; i += 10) {
        float x0 = (float)(x + i);
        av_draw_line_aa(x0, (float)(y + h) - 0.5f, x0 + (float)h - 0.5f,
                        (float)y + 0.5f, 1.4f, slash);
    }
}

void av_power_draw(const av_ui_state_t *ui, const av_game_view_t *view,
                   uint32_t tick)
{
    pw_scene_t scene;
    pw_build_scene(ui, view, tick, &scene);
    ClearBackground(AV_COL_VOID);
    if (scene.mode == PW_MODE_NONE || scene.mode == PW_MODE_SLEEP) {
        return;
    }
    if (scene.kind == PW_KIND_DEMO) {
        pw_draw_demo_hatch(&scene);
    }
    pw_draw_top_row(&scene);
    pw_draw_ring(&scene);
    pw_draw_dial_text(&scene);
    pw_draw_secondary_row(&scene);
    pw_draw_reset_row(&scene);
}

/* ------------------------------------------------------------------------- */
/* Frame gate keys                                                           */
/* ------------------------------------------------------------------------- */
static uint32_t pw_hash_u32(uint32_t h, uint32_t v)
{
    h ^= v;
    h *= 16777619u;
    return h;
}

static uint32_t pw_hash_int(uint32_t h, int v)
{
    return pw_hash_u32(h, (uint32_t)v);
}

static uint32_t pw_hash_str(uint32_t h, const char *s)
{
    if (s) {
        while (*s) {
            h ^= (uint32_t)(unsigned char)*s++;
            h *= 16777619u;
        }
    }
    h ^= 0xFFu;
    h *= 16777619u;
    return h;
}

void av_power_frame_keys(const av_ui_state_t *ui, const av_game_view_t *view,
                         uint32_t tick, uint32_t *immediate_key,
                         uint32_t *values_key)
{
    uint32_t imm = 2166136261u;
    uint32_t val = 2166136261u;
    pw_scene_t s;
    pw_build_scene(ui, view, tick, &s);

    imm = pw_hash_int(imm, (int)s.mode);
    imm = pw_hash_int(imm, (int)s.kind);
    imm = pw_hash_int(imm, (int)s.live);
    imm = pw_hash_int(imm, s.provider);
    imm = pw_hash_int(imm, s.lens);
    imm = pw_hash_int(imm, s.show_30d ? 1 : 0);
    imm = pw_hash_int(imm, s.has_extra ? 1 : 0);
    imm = pw_hash_int(imm, s.clock_valid ? 1 : 0);
    imm = pw_hash_int(imm, s.clock_valid ? s.clock_minute : -2);
    imm = pw_hash_int(imm, s.kind == PW_KIND_STALE ? s.stale_min : -2);
    imm = pw_hash_int(imm, s.night ? 1 : 0);
    imm = pw_hash_int(imm, s.shift_phase);
    imm = pw_hash_int(imm, s.accent_theme);
    imm = pw_hash_str(imm, s.reset_clock);
    imm = pw_hash_str(imm, s.week_reset_clock);

    val = pw_hash_int(val, s.hero_pct);
    val = pw_hash_int(val, s.week_pct);
    val = pw_hash_int(val, s.has_extra ? s.extra_pct : -2);
    val = pw_hash_int(val, s.lens);

    if (immediate_key) {
        *immediate_key = imm;
    }
    if (values_key) {
        *values_key = val;
    }
}

int av_power_brightness_target(const av_ui_state_t *ui,
                               const av_game_view_t *view)
{
    if (!ui) {
        return 0;
    }
    bool night = false;
    if (view &&
        (ui->power == AV_POWER_DIM || ui->power == AV_POWER_AOD)) {
        /* Derive clock validity from the view itself (not the render-time
         * ui->live/stale mirrors) so a fresh packet applies night dimming in
         * the same update tick; built-in DEMO samples are never "real". */
        const bool real = !view->demo && view->phase != AV_PHASE_DEMO &&
                          view->phase != AV_PHASE_UNPAIRED &&
                          view->hero_left_pct >= 0;
        const bool stale = view->phase == AV_PHASE_STALE ||
                           view->phase == AV_PHASE_OFFLINE;
        const bool clock_valid =
            real && av_standby_clock_visible(stale, view->age_seconds,
                                             view->observed_second_of_day);
        const int sod = av_standby_sod_after(view->observed_second_of_day,
                                             view->age_seconds);
        night = av_standby_night_active(ui->dnd, clock_valid, sod);
    }
    return av_standby_brightness_pct((int)ui->power, ui->brightness, night);
}
