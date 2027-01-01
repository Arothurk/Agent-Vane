// SPDX-License-Identifier: Apache-2.0
/*
 * Token Dial v0.4 UI state + settings model (pure C11, no heap, no hardware).
 *
 * All Chinese strings below use only characters present in
 * av_ui_cjk_strings.txt (the curated CJK glyph subset).
 */
#include "av_ui_state.h"

#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>

/* ------------------------------------------------------------------------- */
/* Helpers                                                                   */
/* ------------------------------------------------------------------------- */
static int clamp_int(int v, int lo, int hi)
{
    if (v < lo) {
        return lo;
    }
    if (v > hi) {
        return hi;
    }
    return v;
}

static int wrap_int(int v, int delta, int count)
{
    int m = v % count;
    if (m < 0) {
        m += count;
    }
    m = (m + delta) % count;
    if (m < 0) {
        m += count;
    }
    return m;
}

static int norm_mod(int v, int count)
{
    int m = v % count;
    if (m < 0) {
        m += count;
    }
    return m;
}

static void clear_buf(char *buf, size_t cap)
{
    if (buf && cap > 0) {
        buf[0] = '\0';
    }
}

static void set_buf(char *buf, size_t cap, const char *src)
{
    if (!buf || cap == 0) {
        return;
    }
    if (!src) {
        buf[0] = '\0';
        return;
    }
    snprintf(buf, cap, "%s", src);
}

static const char *bool_text(bool v, bool zh)
{
    if (zh) {
        return v ? "开" : "关";
    }
    return v ? "ON" : "OFF";
}

static const char *tone_text(int tone, bool zh)
{
    int t = norm_mod(tone, 2);
    if (zh) {
        return (t == 0) ? "接力" : "柔和";
    }
    return (t == 0) ? "RELAY" : "SOFT";
}

static const char *strength_text(int strength, bool zh)
{
    int s = norm_mod(strength, 2);
    if (zh) {
        return (s == 0) ? "轻" : "标准";
    }
    return (s == 0) ? "LIGHT" : "STANDARD";
}

static const char *accent_text(int theme)
{
    static const char *const names[5] = {
        "SIGNAL", "CYAN", "AMBER", "VIOLET", "CORAL"
    };
    return names[norm_mod(theme, 5)];
}

static const char *lens_text(int lens)
{
    static const char *const names[3] = { "5H", "WK", "30D" };
    return names[norm_mod(lens, 3)];
}

static int battery_demo_norm(av_ui_battery_demo_t demo)
{
    int v = (int)demo;
    if (v < 0 || v > (int)AV_BATT_DEMO_4) {
        return (int)AV_BATT_DEMO_USB;
    }
    return v;
}

static int power_norm(av_ui_power_t power)
{
    int v = (int)power;
    if (v < 0 || v > (int)AV_POWER_SLEEP) {
        return (int)AV_POWER_ACTIVE;
    }
    return v;
}

/* ------------------------------------------------------------------------- */
/* State init / queries                                                      */
/* ------------------------------------------------------------------------- */
void av_ui_state_init(av_ui_state_t *ui)
{
    if (!ui) {
        return;
    }
    ui->screen = AV_UI_MAIN;
    ui->tab = AV_TAB_PULSE;
    ui->hub_row = 0;
    ui->subpage = AV_SUB_DISPLAY;
    ui->sub_row = 0;
    ui->lang = AV_LANG_EN;
    ui->power = AV_POWER_ACTIVE;
    ui->battery_demo = AV_BATT_DEMO_USB;
    ui->large_type = false;
    ui->reduce_motion = false;
    ui->aod_enabled = false;
    ui->brightness = 60;
    ui->sound_on = false;
    ui->sound_volume = 35;
    ui->sound_tone = 0;
    ui->adaptive_chime = false;
    ui->haptics_on = true;
    ui->haptics_strength = 1;
    ui->dnd = true;
    ui->face_dnd = true;
    ui->accent_theme = 0;
    ui->show_30d = true;
    ui->default_lens = 0;
    ui->live = false;
    ui->stale = false;
    ui->lens = 0;
    ui->agent_selected = 0;
    ui->agent_count = 0;
    ui->agent_running = 0;
}

int av_ui_setting_count(av_ui_subpage_t page)
{
    switch (page) {
    case AV_SUB_DISPLAY:
        return 6;
    case AV_SUB_SOUND:
        return 4;
    case AV_SUB_HAPTICS:
        return 2;
    case AV_SUB_FOCUS:
        return 3;
    case AV_SUB_SYSTEM:
        return 5;
    case AV_SUB_PAIR:
        return 2;
    case AV_SUB_COUNT:
    default:
        return 0;
    }
}

/* ------------------------------------------------------------------------- */
/* Settings adjust                                                           */
/* ------------------------------------------------------------------------- */
/* direction == 0 is a no-op; > 0 steps forward, < 0 steps backward. */
void av_ui_setting_adjust(av_ui_state_t *ui, av_ui_subpage_t page, int row, int direction)
{
    if (!ui || direction == 0) {
        return;
    }
    int count = av_ui_setting_count(page);
    if (row < 0 || row >= count) {
        return;
    }
    int delta = (direction > 0) ? 1 : -1;

    switch (page) {
    case AV_SUB_DISPLAY:
        switch (row) {
        case 0:
            ui->brightness = clamp_int(ui->brightness + delta * 10, 20, 100);
            break;
        case 1:
            ui->large_type = !ui->large_type;
            break;
        case 2:
            ui->reduce_motion = !ui->reduce_motion;
            break;
        case 3:
            ui->aod_enabled = !ui->aod_enabled;
            break;
        case 4:
            ui->accent_theme = wrap_int(ui->accent_theme, delta, 5);
            break;
        case 5:
            ui->show_30d = !ui->show_30d;
            break;
        default:
            break;
        }
        break;
    case AV_SUB_SOUND:
        switch (row) {
        case 0:
            ui->sound_on = !ui->sound_on;
            break;
        case 1:
            ui->sound_volume = clamp_int(ui->sound_volume + delta * 5, 20, 100);
            break;
        case 2:
            ui->sound_tone = wrap_int(ui->sound_tone, delta, 2);
            break;
        case 3:
            ui->adaptive_chime = !ui->adaptive_chime;
            break;
        default:
            break;
        }
        break;
    case AV_SUB_HAPTICS:
        switch (row) {
        case 0:
            ui->haptics_on = !ui->haptics_on;
            break;
        case 1:
            ui->haptics_strength = wrap_int(ui->haptics_strength, delta, 2);
            break;
        default:
            break;
        }
        break;
    case AV_SUB_FOCUS:
        switch (row) {
        case 0:
            ui->dnd = !ui->dnd;
            break;
        case 1:
            ui->face_dnd = !ui->face_dnd;
            break;
        case 2:
        default:
            /* Quiet-hours row is read-only. */
            break;
        }
        break;
    case AV_SUB_SYSTEM:
        switch (row) {
        case 0:
            ui->lang = (av_ui_lang_t)wrap_int((int)ui->lang, delta, 2);
            break;
        case 1:
            ui->battery_demo = (av_ui_battery_demo_t)wrap_int((int)ui->battery_demo, delta, 4);
            break;
        case 2:
            ui->power = (av_ui_power_t)wrap_int((int)ui->power, delta, 4);
            break;
        case 3:
            ui->default_lens = wrap_int(ui->default_lens, delta, 3);
            break;
        case 4:
        default:
            /* About row is read-only. */
            break;
        }
        break;
    case AV_SUB_PAIR:
    case AV_SUB_COUNT:
    default:
        /* Pair rows are read-only. */
        break;
    }
}

/* ------------------------------------------------------------------------- */
/* Localized row label + value                                               */
/* ------------------------------------------------------------------------- */
void av_ui_setting_text(const av_ui_state_t *ui, av_ui_subpage_t page, int row,
                        char *label, size_t label_cap,
                        char *value, size_t value_cap)
{
    clear_buf(label, label_cap);
    clear_buf(value, value_cap);

    int count = av_ui_setting_count(page);
    if (row < 0 || row >= count) {
        return;
    }

    av_ui_state_t fallback;
    if (!ui) {
        av_ui_state_init(&fallback);
        ui = &fallback;
    }
    bool zh = (ui->lang == AV_LANG_ZH);

    const char *lbl = "";
    const char *val = "";
    char tmp[32];
    tmp[0] = '\0';

    switch (page) {
    case AV_SUB_DISPLAY:
        switch (row) {
        case 0:
            lbl = zh ? "亮度" : "Brightness";
            snprintf(tmp, sizeof(tmp), "%d%%", clamp_int(ui->brightness, 20, 100));
            val = tmp;
            break;
        case 1:
            lbl = zh ? "大字模式" : "Large type";
            val = bool_text(ui->large_type, zh);
            break;
        case 2:
            lbl = zh ? "减弱动效" : "Reduce motion";
            val = bool_text(ui->reduce_motion, zh);
            break;
        case 3:
            lbl = zh ? "息屏显示" : "AOD";
            val = bool_text(ui->aod_enabled, zh);
            break;
        case 4:
            lbl = zh ? "强调色" : "Accent";
            val = accent_text(ui->accent_theme);
            break;
        case 5:
            lbl = zh ? "30D 窗口" : "30D window";
            val = bool_text(ui->show_30d, zh);
            break;
        default:
            break;
        }
        break;
    case AV_SUB_SOUND:
        switch (row) {
        case 0:
            lbl = zh ? "声音" : "Sound";
            val = bool_text(ui->sound_on, zh);
            break;
        case 1:
            lbl = zh ? "音量" : "Volume";
            snprintf(tmp, sizeof(tmp), "%d%%", clamp_int(ui->sound_volume, 20, 100));
            val = tmp;
            break;
        case 2:
            lbl = zh ? "提示音" : "Tone";
            val = tone_text(ui->sound_tone, zh);
            break;
        case 3:
            lbl = zh ? "自适应提示" : "Adaptive chime";
            val = bool_text(ui->adaptive_chime, zh);
            break;
        default:
            break;
        }
        break;
    case AV_SUB_HAPTICS:
        switch (row) {
        case 0:
            lbl = zh ? "触觉反馈" : "Haptics";
            val = bool_text(ui->haptics_on, zh);
            break;
        case 1:
            lbl = zh ? "强度" : "Strength";
            val = strength_text(ui->haptics_strength, zh);
            break;
        default:
            break;
        }
        break;
    case AV_SUB_FOCUS:
        switch (row) {
        case 0:
            lbl = zh ? "免打扰" : "Do not disturb";
            val = bool_text(ui->dnd, zh);
            break;
        case 1:
            lbl = zh ? "面朝下免打扰" : "Face-down DND";
            val = bool_text(ui->face_dnd, zh);
            break;
        case 2:
            lbl = zh ? "时段" : "Quiet hours";
            val = "22:00-08:00";
            break;
        default:
            break;
        }
        break;
    case AV_SUB_SYSTEM:
        switch (row) {
        case 0:
            lbl = zh ? "语言" : "Language";
            val = zh ? "中文" : "EN";
            break;
        case 1:
            lbl = zh ? "演示电量" : "Battery demo";
            switch (battery_demo_norm(ui->battery_demo)) {
            case AV_BATT_DEMO_USB:
                val = zh ? "插电" : "PLUGGED";
                break;
            case AV_BATT_DEMO_82:
                val = "82%";
                break;
            case AV_BATT_DEMO_12:
                val = "12%";
                break;
            case AV_BATT_DEMO_4:
                val = "4%";
                break;
            default:
                val = zh ? "插电" : "PLUGGED";
                break;
            }
            break;
        case 2:
            lbl = zh ? "电源模式" : "Power mode";
            switch (power_norm(ui->power)) {
            case AV_POWER_ACTIVE:
                val = zh ? "常亮" : "ACTIVE";
                break;
            case AV_POWER_DIM:
                val = zh ? "微光" : "DIM";
                break;
            case AV_POWER_AOD:
                val = zh ? "息屏显示" : "AOD";
                break;
            case AV_POWER_SLEEP:
                val = zh ? "睡眠" : "SLEEP";
                break;
            default:
                val = zh ? "常亮" : "ACTIVE";
                break;
            }
            break;
        case 3:
            lbl = zh ? "默认窗口" : "Default window";
            val = lens_text(ui->default_lens);
            break;
        case 4:
            lbl = zh ? "关于" : "About";
            val = "TOKEN DIAL v2.7.0";
            break;
        default:
            break;
        }
        break;
    case AV_SUB_PAIR:
        switch (row) {
        case 0:
            lbl = zh ? "配对码" : "Pair code";
            val = "123 456";
            break;
        case 1:
            lbl = zh ? "状态" : "Status";
            val = zh ? "等待配对" : "WAITING";
            break;
        default:
            break;
        }
        break;
    case AV_SUB_COUNT:
    default:
        break;
    }

    set_buf(label, label_cap, lbl);
    set_buf(value, value_cap, val);
}

/* ------------------------------------------------------------------------- */
/* Subpage title / Hub summary                                               */
/* ------------------------------------------------------------------------- */
const char *av_ui_subpage_title(av_ui_lang_t lang, av_ui_subpage_t page)
{
    static const char *const titles_en[AV_SUB_COUNT] = {
        "DISPLAY", "SOUND", "HAPTICS", "FOCUS", "SYSTEM", "PAIR DEVICE"
    };
    static const char *const titles_zh[AV_SUB_COUNT] = {
        "显示", "声音", "触觉", "专注", "系统", "配对设备"
    };
    unsigned idx = (unsigned)page;
    if (idx >= (unsigned)AV_SUB_COUNT) {
        return "";
    }
    return (lang == AV_LANG_ZH) ? titles_zh[idx] : titles_en[idx];
}

void av_ui_hub_summary(const av_ui_state_t *ui, int row,
                       char *out, size_t out_cap)
{
    clear_buf(out, out_cap);
    if (row < 0 || row >= (int)AV_SUB_COUNT) {
        return;
    }

    av_ui_state_t fallback;
    if (!ui) {
        av_ui_state_init(&fallback);
        ui = &fallback;
    }
    bool zh = (ui->lang == AV_LANG_ZH);

    char tmp[40];
    tmp[0] = '\0';
    const char *text = "";

    switch (row) {
    case AV_SUB_DISPLAY:
        snprintf(tmp, sizeof(tmp), zh ? "亮度 %d%%" : "BRIGHT %d%%",
                 clamp_int(ui->brightness, 20, 100));
        text = tmp;
        break;
    case AV_SUB_SOUND:
        if (!ui->sound_on) {
            text = zh ? "关" : "OFF";
        } else {
            snprintf(tmp, sizeof(tmp), zh ? "音量 %d%%" : "VOL %d%%",
                     clamp_int(ui->sound_volume, 20, 100));
            text = tmp;
        }
        break;
    case AV_SUB_HAPTICS:
        if (!ui->haptics_on) {
            text = zh ? "关" : "OFF";
        } else {
            text = strength_text(ui->haptics_strength, zh);
        }
        break;
    case AV_SUB_FOCUS:
        if (ui->dnd) {
            text = "DND 22-08";
        } else {
            text = zh ? "关" : "OFF";
        }
        break;
    case AV_SUB_SYSTEM:
        text = zh ? "中文" : "EN";
        break;
    case AV_SUB_PAIR:
        text = zh ? "等待配对" : "WAITING";
        break;
    default:
        break;
    }

    set_buf(out, out_cap, text);
}

/* ------------------------------------------------------------------------- */
/* Battery demo / power wake / tab labels                                    */
/* ------------------------------------------------------------------------- */
void av_ui_battery_demo_values(const av_ui_state_t *ui,
                               int *soc, bool *on_battery, bool *charging)
{
    int demo = AV_BATT_DEMO_USB;
    if (ui) {
        demo = battery_demo_norm(ui->battery_demo);
    }

    int s = 82;
    bool bat = false;
    switch (demo) {
    case AV_BATT_DEMO_USB:
        s = 82;
        bat = false;
        break;
    case AV_BATT_DEMO_82:
        s = 82;
        bat = true;
        break;
    case AV_BATT_DEMO_12:
        s = 12;
        bat = true;
        break;
    case AV_BATT_DEMO_4:
        s = 4;
        bat = true;
        break;
    default:
        s = 82;
        bat = false;
        break;
    }

    if (soc) {
        *soc = s;
    }
    if (on_battery) {
        *on_battery = bat;
    }
    if (charging) {
        *charging = false;
    }
}

bool av_ui_power_wake(av_ui_state_t *ui)
{
    if (!ui || ui->power == AV_POWER_ACTIVE) {
        return false;
    }
    ui->power = AV_POWER_ACTIVE;
    return true;
}

const char *av_ui_tab_label(av_ui_tab_t tab)
{
    switch (tab) {
    case AV_TAB_PULSE:
        return "PULSE";
    case AV_TAB_LEDGER:
        return "LEDGER";
    case AV_TAB_LOG:
        return "WEEK";
    default:
        return "";
    }
}
