// SPDX-License-Identifier: Apache-2.0
/* Token Dial v0.4 UI state + settings model (pure C, no rendering). */
#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef enum {
    AV_UI_MAIN = 0,
    AV_UI_DETAIL = 1,
    AV_UI_HUB = 2,
    AV_UI_SUBPAGE = 3,
    AV_UI_ABOUT = 4,
    AV_UI_AGENTS = 5
} av_ui_screen_t;

typedef enum {
    AV_TAB_PULSE = 0,
    AV_TAB_LEDGER = 1,
    AV_TAB_LOG = 2,
    AV_TAB_COUNT = 3
} av_ui_tab_t;

typedef enum {
    AV_SUB_DISPLAY = 0,
    AV_SUB_SOUND = 1,
    AV_SUB_HAPTICS = 2,
    AV_SUB_FOCUS = 3,
    AV_SUB_SYSTEM = 4,
    AV_SUB_PAIR = 5,
    AV_SUB_COUNT = 6
} av_ui_subpage_t;

typedef enum {
    AV_LANG_EN = 0,
    AV_LANG_ZH = 1
} av_ui_lang_t;

typedef enum {
    AV_POWER_ACTIVE = 0,
    AV_POWER_AOD = 1,
    AV_POWER_DIM = 2,
    AV_POWER_SLEEP = 3
} av_ui_power_t;

typedef enum {
    AV_BATT_DEMO_USB = 0,
    AV_BATT_DEMO_82 = 1,
    AV_BATT_DEMO_12 = 2,
    AV_BATT_DEMO_4 = 3
} av_ui_battery_demo_t;

typedef struct {
    av_ui_screen_t screen;
    av_ui_tab_t tab;
    int hub_row;                 /* 0..5 */
    av_ui_subpage_t subpage;
    int sub_row;                 /* 0..av_ui_setting_count(subpage)-1 */
    av_ui_lang_t lang;
    av_ui_power_t power;         /* preview mode; ACTIVE = normal */
    av_ui_battery_demo_t battery_demo;
    bool large_type;
    bool reduce_motion;
    bool aod_enabled;
    int brightness;              /* 20..100, step 10 */
    bool sound_on;
    int sound_volume;            /* 20..100, step 5 */
    int sound_tone;              /* 0 RELAY, 1 SOFT */
    bool adaptive_chime;
    bool haptics_on;
    int haptics_strength;        /* 0 LIGHT, 1 STANDARD */
    bool dnd;
    bool face_dnd;
    int accent_theme;            /* 0 SIGNAL, 1 CYAN, 2 AMBER, 3 VIOLET, 4 CORAL */
    bool show_30d;               /* default true; false hides 30D lens/PULSE card */
    int default_lens;            /* 0=5H, 1=WK, 2=30D; applied at boot/reset */
    bool live;                   /* runtime-derived: host snapshot active */
    bool stale;                  /* runtime-derived: showing last live data after timeout */
    int lens;                    /* MAIN window: 0=5H, 1=WK, 2=30D; transient, default 0 */
    int agent_selected;          /* AGENTS selected card 0..3; transient, default 0 */
    uint8_t agent_count;         /* runtime-derived: AGENTS snapshot count 0..4 */
    uint8_t agent_running;       /* runtime-derived: AGENTS running entries 0..4 */
} av_ui_state_t;

/* Defaults: MAIN/PULSE, hub_row=0, DISPLAY row 0, EN, ACTIVE, USB demo,
 * large_type=false, reduce_motion=false, aod=false, brightness=60,
 * sound_on=false, volume=35, tone=RELAY, adaptive=false, haptics_on=true,
 * haptics_strength=STANDARD, dnd=true, face_dnd=true, accent_theme=0,
 * show_30d=true, default_lens=0, live=false, lens=0, agent_selected=0.
 * Transient fields including lens and agent_selected are never persisted in
 * NVS and are excluded from preference comparisons. */
void av_ui_state_init(av_ui_state_t *ui);

int av_ui_setting_count(av_ui_subpage_t page);

/* direction > 0 cycles forward, direction < 0 cycles backward; NULL/read-only
 * rows are safe no-ops. Numeric rows step by 10 (brightness) or 5 (volume)
 * and clamp; toggles/enums wrap. */
void av_ui_setting_adjust(av_ui_state_t *ui, av_ui_subpage_t page, int row, int direction);

/* Localized row label + formatted value into caller buffers (null-terminated,
 * empty string on invalid row). Uses only strings from av_ui_cjk_chars.txt. */
void av_ui_setting_text(const av_ui_state_t *ui, av_ui_subpage_t page, int row,
                        char *label, size_t label_cap,
                        char *value, size_t value_cap);

/* Localized subpage/Hub row label (DISPLAY..PAIR DEVICE). Never NULL. */
const char *av_ui_subpage_title(av_ui_lang_t lang, av_ui_subpage_t page);

/* Localized Hub row summary (right column): AUTO/EXPLICIT values. */
void av_ui_hub_summary(const av_ui_state_t *ui, int row,
                       char *out, size_t out_cap);

/* Derive displayed battery state from the demo selector. */
void av_ui_battery_demo_values(const av_ui_state_t *ui,
                               int *soc, bool *on_battery, bool *charging);

/* If power preview is not ACTIVE, return to ACTIVE and return true. */
bool av_ui_power_wake(av_ui_state_t *ui);

/* Tab labels: PULSE / LEDGER / WEEK (branded, same in both languages). */
const char *av_ui_tab_label(av_ui_tab_t tab);

#ifdef __cplusplus
}
#endif
