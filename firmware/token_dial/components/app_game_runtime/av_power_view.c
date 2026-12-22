// SPDX-License-Identifier: Apache-2.0
/*
 * Token Dial v0.5 power preview screens (DIM / AOD / SLEEP).
 *
 * DIM  : draws the normal main dial with power forced to ACTIVE, then lays a
 *        full-screen black veil (alpha 165) on top. The engine's DrawRectangle
 *        and DrawPixel both blend by Color.a, so the dial stays readable at
 *        roughly one third brightness without touching main-screen code.
 * AOD  : pure black background, a restrained 300-degree ring (center 240/240,
 *        radius 84, stroke 8) plus a tiny "5H" label and remaining percentage.
 *        Solid arc + end cap for live states, bead chain for stale/offline
 *        (ash) and unpaired (sync), full 300-degree ring for OVER. All colors
 *        use the theme tokens dimmed through Color.a; no text other than
 *        "5H", digits, "%" and "--". v0.5 adds a very faint breathing halo at
 *        the signal cap (fixed and slightly weaker when reduce_motion is on)
 *        and drops the old cardinal dots so the preview stays minimal.
 * SLEEP: pure black framebuffer, nothing drawn.
 *
 * Allocation-free: only a small stack copy of av_ui_state_t / av_game_view_t
 * (both well under 128 bytes). Every call clears or repaints the full screen.
 */
#include <math.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "av_draw.h"
#include "av_font.h"
#include "av_main_screen.h"
#include "av_power_view.h"
#include "av_theme.h"

/* ------------------------------------------------------------------------- */
/* Constants                                                                 */
/* ------------------------------------------------------------------------- */
enum {
    PW_DIM_OVERLAY_ALPHA = 165,      /* 150..175: ~35% residual brightness */
    PW_AOD_CX = 240,
    PW_AOD_CY = 240,
    PW_AOD_RING_R = 84,
    PW_AOD_RING_W = 8,
    PW_AOD_LABEL_PX = 12,
    PW_AOD_LABEL_TRACKING = 2,
    PW_AOD_LABEL_CAP_TOP = 213,
    PW_AOD_DIGIT_PX = 40,
    PW_AOD_DIGIT_CAP_TOP = 242,
    PW_AOD_PCT_PX = 18,
    PW_AOD_PCT_GAP = 3
};

/* Restrained AOD alphas applied to the theme colors (on pure black). */
enum {
    PW_A_TRACK = 140,
    PW_A_TRACK_DIM = 110,
    PW_A_ARC = 155,
    PW_A_ARC_STATE = 165,
    PW_A_ARC_OVER = 180,
    PW_A_CAP = 170,
    PW_A_CAP_BONE = 175,
    PW_A_DIGIT = 180,
    PW_A_DIGIT_OVER = 190,
    PW_A_DIGIT_DIM = 195,
    PW_A_PERCENT = 170,
    PW_A_PERCENT_DIM = 165,
    PW_A_LABEL = 190,
    PW_A_LABEL_DIM = 150,
    PW_A_BEAD = 165
};

#define PW_RING_START_DEG 120.0f
#define PW_RING_SWEEP_DEG 300.0f
#define PW_AOD_CAP_R 3.2f
/* Round-capped bead chain: 30 beads over the 300-degree sweep (pitch 10 deg,
 * ~6 px clear gap at radius 84 with an 8 px stroke). */
#define PW_AOD_BEAD_DASH_DEG 0.2f
#define PW_AOD_BEAD_GAP_DEG 9.8f
/* v0.5 AOD cap halo: barely-there signal glow; breathing alpha stays well
 * below the main dial cap so the always-on preview remains low-power. */
#define PW_AOD_GLOW_BASE 30u
#define PW_AOD_GLOW_HALO 14.0f
#define PW_AOD_GLOW_PERIOD 96u
#define PW_DEG2RAD 0.01745329251994329577f

/* ------------------------------------------------------------------------- */
/* Helpers                                                                   */
/* ------------------------------------------------------------------------- */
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

static Color pw_alpha(Color c, unsigned alpha)
{
    if (alpha > 255u) {
        alpha = 255u;
    }
    c.a = (unsigned char)alpha;
    return c;
}

static int pw_cap_pad(av_font_face_t face, int px)
{
    int lh = av_font_line_height(face, px);
    int ch = av_font_cap_height(face, px);
    int pad = (lh - ch) / 2;
    return pad < 0 ? 0 : pad;
}

/* y_top that places the glyph cap top at cap_top (same convention as main). */
static int pw_y_top_for_cap_top(av_font_face_t face, int px, int cap_top)
{
    return cap_top - pw_cap_pad(face, px);
}

/* Safe empty view matching av_game_view(NULL): unpaired, "--", demo sample. */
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
    view.overage_pct = 0;
    view.reset_seconds = 0;
    view.age_minutes = 0;
    view.battery_soc = 82;
    view.on_battery = false;
    view.charging = false;
    memcpy(view.reset_clock, "--:--", 6);
    memcpy(view.week_reset_clock, "--:--", 6);
    return view;
}

/* ------------------------------------------------------------------------- */
/* AOD state classification + style tokens                                   */
/* ------------------------------------------------------------------------- */
typedef enum {
    PW_ST_NORMAL = 0,
    PW_ST_PACE,
    PW_ST_WARN80,
    PW_ST_CRIT95,
    PW_ST_OVER,
    PW_ST_STALE,
    PW_ST_OFFLINE,
    PW_ST_UNPAIRED
} pw_state_t;

typedef struct {
    Color track;
    Color arc;
    Color cap;
    Color digit;
    Color percent;
    Color label;
    bool dashed;
    bool full_ring;
    bool show_cap;
    bool show_percent;
} pw_aod_style_t;

/* Mirrors av_main_screen.c classification so colors/shapes never disagree. */
static pw_state_t pw_classify_view(const av_game_view_t *view)
{
    if (view->phase == AV_PHASE_UNPAIRED || view->hero_left_pct < 0) {
        return PW_ST_UNPAIRED;
    }
    switch (view->phase) {
    case AV_PHASE_NORMAL:
    case AV_PHASE_DEMO:
        return PW_ST_NORMAL;
    case AV_PHASE_PACE:
        return PW_ST_PACE;
    case AV_PHASE_WARN80:
        return PW_ST_WARN80;
    case AV_PHASE_CRIT95:
        return PW_ST_CRIT95;
    case AV_PHASE_OVER:
        return PW_ST_OVER;
    case AV_PHASE_STALE:
        return PW_ST_STALE;
    case AV_PHASE_OFFLINE:
        return PW_ST_OFFLINE;
    default:
        return PW_ST_UNPAIRED;
    }
}

static pw_aod_style_t pw_aod_style_for(pw_state_t state)
{
    const Color track = pw_alpha(AV_COL_TRACK, PW_A_TRACK);
    const Color track_dim = pw_alpha(AV_COL_TRACK, PW_A_TRACK_DIM);

    switch (state) {
    case PW_ST_PACE:
        return (pw_aod_style_t){
            .track = track,
            .arc = pw_alpha(AV_COL_BONE, PW_A_ARC),
            .cap = pw_alpha(AV_COL_SIGNAL, PW_A_CAP),
            .digit = pw_alpha(AV_COL_BONE, PW_A_DIGIT),
            .percent = pw_alpha(AV_COL_CAUTION, PW_A_PERCENT),
            .label = pw_alpha(AV_COL_ASH, PW_A_LABEL),
            .show_cap = true,
            .show_percent = true
        };
    case PW_ST_WARN80:
        return (pw_aod_style_t){
            .track = track,
            .arc = pw_alpha(AV_COL_CAUTION, PW_A_ARC_STATE),
            .cap = pw_alpha(AV_COL_BONE, PW_A_CAP_BONE),
            .digit = pw_alpha(AV_COL_BONE, PW_A_DIGIT),
            .percent = pw_alpha(AV_COL_CAUTION, PW_A_PERCENT),
            .label = pw_alpha(AV_COL_ASH, PW_A_LABEL),
            .show_cap = true,
            .show_percent = true
        };
    case PW_ST_CRIT95:
        return (pw_aod_style_t){
            .track = track,
            .arc = pw_alpha(AV_COL_CRITICAL, PW_A_ARC_STATE),
            .cap = pw_alpha(AV_COL_BONE, PW_A_CAP_BONE),
            .digit = pw_alpha(AV_COL_BONE, PW_A_DIGIT),
            .percent = pw_alpha(AV_COL_CRITICAL, PW_A_PERCENT),
            .label = pw_alpha(AV_COL_ASH, PW_A_LABEL),
            .show_cap = true,
            .show_percent = true
        };
    case PW_ST_OVER:
        return (pw_aod_style_t){
            .track = track,
            .arc = pw_alpha(AV_COL_OVER, PW_A_ARC_OVER),
            .cap = pw_alpha(AV_COL_OVER, PW_A_ARC_OVER),
            .digit = pw_alpha(AV_COL_OVER, PW_A_DIGIT_OVER),
            .percent = pw_alpha(AV_COL_OVER, PW_A_PERCENT),
            .label = pw_alpha(AV_COL_ASH, PW_A_PERCENT),
            .full_ring = true,
            .show_cap = false,
            .show_percent = true
        };
    case PW_ST_STALE:
    case PW_ST_OFFLINE:
        return (pw_aod_style_t){
            .track = track_dim,
            .arc = pw_alpha(AV_COL_ASH, PW_A_BEAD),
            .cap = pw_alpha(AV_COL_ASH, PW_A_BEAD),
            .digit = pw_alpha(AV_COL_DIM_BONE, PW_A_DIGIT_DIM),
            .percent = pw_alpha(AV_COL_DIM_BONE, PW_A_PERCENT_DIM),
            .label = pw_alpha(AV_COL_ASH, PW_A_LABEL_DIM),
            .dashed = true,
            .show_cap = false,
            .show_percent = true
        };
    case PW_ST_UNPAIRED:
        return (pw_aod_style_t){
            .track = track_dim,
            .arc = pw_alpha(AV_COL_SYNC, PW_A_BEAD),
            .cap = pw_alpha(AV_COL_SYNC, PW_A_BEAD),
            .digit = pw_alpha(AV_COL_ASH, PW_A_DIGIT_DIM),
            .percent = pw_alpha(AV_COL_ASH, PW_A_PERCENT_DIM),
            .label = pw_alpha(AV_COL_ASH, PW_A_LABEL_DIM),
            .dashed = true,
            .show_cap = false,
            .show_percent = false
        };
    case PW_ST_NORMAL:
    default:
        return (pw_aod_style_t){
            .track = track,
            .arc = pw_alpha(AV_COL_BONE, PW_A_ARC),
            .cap = pw_alpha(AV_COL_SIGNAL, PW_A_CAP),
            .digit = pw_alpha(AV_COL_BONE, PW_A_DIGIT),
            .percent = pw_alpha(AV_COL_SIGNAL, PW_A_PERCENT),
            .label = pw_alpha(AV_COL_ASH, PW_A_LABEL),
            .show_cap = true,
            .show_percent = true
        };
    }
}

/* ------------------------------------------------------------------------- */
/* AOD drawing                                                               */
/* ------------------------------------------------------------------------- */
static unsigned pw_aod_glow_alpha(bool reduce_motion, uint32_t tick, unsigned base)
{
    if (reduce_motion) {
        return base > 6u ? base - 6u : base;
    }
    float phase = (float)(tick % PW_AOD_GLOW_PERIOD) / (float)PW_AOD_GLOW_PERIOD;
    float wave = sinf(phase * 6.28318530717958647692f);
    int a = (int)base + (int)(wave * 5.0f);
    if (a < 16) {
        a = 16;
    }
    if (a > 48) {
        a = 48;
    }
    return (unsigned)a;
}

static void pw_draw_aod(const av_ui_state_t *ui, const av_game_view_t *view,
                        uint32_t tick)
{
    ClearBackground(AV_COL_VOID);

    const pw_state_t state = pw_classify_view(view);
    const pw_aod_style_t style = pw_aod_style_for(state);
    const float cx = (float)PW_AOD_CX;
    const float cy = (float)PW_AOD_CY;
    const float r = (float)PW_AOD_RING_R;
    const float w = (float)PW_AOD_RING_W;

    /* Ring: dim 300-degree track under either a solid arc or a bead chain. */
    av_draw_ring_arc(cx, cy, r, w, PW_RING_START_DEG, PW_RING_SWEEP_DEG,
                     style.track);

    if (style.dashed) {
        av_draw_ring_dashed(cx, cy, r, w, PW_RING_START_DEG, PW_RING_SWEEP_DEG,
                            PW_AOD_BEAD_DASH_DEG, PW_AOD_BEAD_GAP_DEG, style.arc);
    } else {
        float sweep;
        if (style.full_ring) {
            sweep = PW_RING_SWEEP_DEG;
        } else {
            int pct = pw_clamp_int(view->hero_left_pct, 0, 100);
            sweep = (float)pct * (PW_RING_SWEEP_DEG / 100.0f);
        }
        if (sweep > 0.05f) {
            av_draw_ring_arc(cx, cy, r, w, PW_RING_START_DEG, sweep, style.arc);
            if (style.show_cap) {
                float angle = (PW_RING_START_DEG + sweep) * PW_DEG2RAD;
                float ex = cx + r * (float)cosf(angle);
                float ey = cy + r * (float)sinf(angle);
                Color glow_base = style.cap;
                if (state == PW_ST_WARN80 || state == PW_ST_CRIT95) {
                    glow_base = style.arc;
                } else if (state == PW_ST_PACE) {
                    glow_base = AV_COL_SIGNAL;
                }
                Color glow = pw_alpha(glow_base,
                                      pw_aod_glow_alpha(ui->reduce_motion, tick,
                                                        PW_AOD_GLOW_BASE));
                av_draw_circle_glow(ex, ey, PW_AOD_CAP_R, PW_AOD_GLOW_HALO, glow);
                av_draw_disc(ex, ey, PW_AOD_CAP_R, style.cap);
            }
        }
    }

    /* Text: tiny "5H" label above the remaining percentage. */
    const bool has_value =
        (state != PW_ST_UNPAIRED) && (view->hero_left_pct >= 0);
    char num_text[8];
    if (has_value) {
        int hp = pw_clamp_int(view->hero_left_pct, 0, 100);
        snprintf(num_text, sizeof(num_text), "%d", hp);
    } else {
        snprintf(num_text, sizeof(num_text), "--");
    }

    const int y_label = pw_y_top_for_cap_top(AV_FACE_MONO, PW_AOD_LABEL_PX,
                                             PW_AOD_LABEL_CAP_TOP);
    av_text_draw_centered(AV_FACE_MONO, PW_AOD_LABEL_PX, PW_AOD_LABEL_TRACKING,
                          "5H", PW_AOD_CX, y_label, style.label);

    const bool show_percent = style.show_percent && has_value;
    int num_w = av_text_measure(AV_FACE_DISPLAY_BOLD, PW_AOD_DIGIT_PX, 0,
                                num_text);
    int pct_w = show_percent
                    ? av_text_measure(AV_FACE_DISPLAY_BOLD, PW_AOD_PCT_PX, 0, "%")
                    : 0;
    int gap = show_percent ? PW_AOD_PCT_GAP : 0;
    int x_num = PW_AOD_CX - (num_w + gap + pct_w) / 2;
    int y_digits = pw_y_top_for_cap_top(AV_FACE_DISPLAY_BOLD, PW_AOD_DIGIT_PX,
                                        PW_AOD_DIGIT_CAP_TOP);
    av_text_draw(AV_FACE_DISPLAY_BOLD, PW_AOD_DIGIT_PX, 0, num_text,
                 x_num, y_digits, style.digit);

    if (show_percent) {
        int digit_ch = av_font_cap_height(AV_FACE_DISPLAY_BOLD, PW_AOD_DIGIT_PX);
        int pct_ch = av_font_cap_height(AV_FACE_DISPLAY_BOLD, PW_AOD_PCT_PX);
        int pct_cap_top = PW_AOD_DIGIT_CAP_TOP + digit_ch - pct_ch;
        int y_pct = pw_y_top_for_cap_top(AV_FACE_DISPLAY_BOLD, PW_AOD_PCT_PX,
                                         pct_cap_top);
        av_text_draw(AV_FACE_DISPLAY_BOLD, PW_AOD_PCT_PX, 0, "%",
                     x_num + num_w + PW_AOD_PCT_GAP, y_pct, style.percent);
    }
}

/* ------------------------------------------------------------------------- */
/* Public entry                                                              */
/* ------------------------------------------------------------------------- */
void av_power_draw(const av_ui_state_t *ui, const av_game_view_t *view,
                   uint32_t tick)
{
    /* NULL ui falls back to ACTIVE: power preview owns no frame, keep black. */
    if (!ui) {
        ClearBackground(AV_COL_VOID);
        return;
    }

    switch (ui->power) {
    case AV_POWER_DIM: {
        av_game_view_t safe_view = pw_safe_view();
        const av_game_view_t *v = view ? view : &safe_view;
        av_ui_state_t dim_ui = *ui;
        dim_ui.power = AV_POWER_ACTIVE;
        av_main_screen_draw_ui(&dim_ui, v, tick);
        DrawRectangle(0, 0, AV_SCREEN_W, AV_SCREEN_H,
                      (Color){ 0, 0, 0, PW_DIM_OVERLAY_ALPHA });
        return;
    }
    case AV_POWER_AOD: {
        av_game_view_t safe_view = pw_safe_view();
        const av_game_view_t *v = view ? view : &safe_view;
        pw_draw_aod(ui, v, tick);
        return;
    }
    case AV_POWER_SLEEP:
        ClearBackground(AV_COL_VOID);
        return;
    case AV_POWER_ACTIVE:
    default:
        /* ACTIVE is not a preview state; unknown values also clear to black. */
        ClearBackground(AV_COL_VOID);
        return;
    }
}
