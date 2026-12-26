// SPDX-License-Identifier: Apache-2.0
/* Token Dial v2.6 NIGHT DIAL standby pure model rules.
 *
 * Header-only integer helpers shared by av_power_view.c (rendering/brightness)
 * and app_game_runtime.c (idle state machine), plus host model tests. No
 * wall-clock/RTC calls: local time comes only from AVL1 observed_second_of_day
 * (+ elapsed seconds) and wraps modulo one day.
 */
#pragma once

#include <stdbool.h>
#include <stdint.h>

enum {
    AV_STANDBY_HZ = 30,
    AV_STANDBY_SECONDS_PER_DAY = 86400,
    AV_STANDBY_DAY_START_S = 8 * 3600,
    AV_STANDBY_NIGHT_START_S = 22 * 3600,
    /* 60 s idle -> FULL/DIM; 60 + 240 s -> LITE when enabled, else SLEEP. */
    AV_STANDBY_IDLE_DIM_TICKS = 60 * AV_STANDBY_HZ,
    AV_STANDBY_IDLE_LATE_TICKS = (60 + 240) * AV_STANDBY_HZ,
    /* STALE age limits: clock stays extrapolated <=120 s; auto standby <=30m. */
    AV_STANDBY_STALE_CLOCK_GRACE_S = 120,
    AV_STANDBY_STALE_SLEEP_S = 30 * 60,
    /* 2 px pixel shift cycle every 10 minutes (burn-in protection). */
    AV_STANDBY_SHIFT_STEP_S = 600,
    AV_STANDBY_SHIFT_FALLBACK_TICKS = AV_STANDBY_HZ * AV_STANDBY_SHIFT_STEP_S,
    /* Power values mirror av_ui_power_t (asserted in av_power_view.c). */
    AV_STANDBY_POWER_ACTIVE = 0,
    AV_STANDBY_POWER_AOD = 1,
    AV_STANDBY_POWER_DIM = 2,
    AV_STANDBY_POWER_SLEEP = 3
};

/* Local second-of-day after `elapsed_seconds`; -1 when never observed. */
static inline int av_standby_sod_after(int observed_sod, int elapsed_seconds)
{
    if (observed_sod < 0 || observed_sod >= AV_STANDBY_SECONDS_PER_DAY) {
        return -1;
    }
    if (elapsed_seconds < 0) {
        elapsed_seconds = 0;
    }
    return (observed_sod + elapsed_seconds) % AV_STANDBY_SECONDS_PER_DAY;
}

/* Clock is drawn for LIVE/in-grace STALE with a known observed time. */
static inline bool av_standby_clock_visible(bool stale, int age_seconds,
                                            int observed_sod)
{
    if (observed_sod < 0 || observed_sod >= AV_STANDBY_SECONDS_PER_DAY) {
        return false;
    }
    if (stale && age_seconds > AV_STANDBY_STALE_CLOCK_GRACE_S) {
        return false;
    }
    return true;
}

/* Night dimming/glyph only with dnd on, valid clock and [22:00, 08:00). */
static inline bool av_standby_night_active(bool dnd, bool clock_valid, int sod)
{
    if (!dnd || !clock_valid || sod < 0 ||
        sod >= AV_STANDBY_SECONDS_PER_DAY) {
        return false;
    }
    return sod >= AV_STANDBY_NIGHT_START_S || sod < AV_STANDBY_DAY_START_S;
}

/* Four-phase shift; uses local clock when valid, else fixed-tick fallback. */
static inline int av_standby_shift_phase(bool clock_valid, int sod,
                                         uint32_t tick)
{
    if (clock_valid && sod >= 0 && sod < AV_STANDBY_SECONDS_PER_DAY) {
        return (sod / AV_STANDBY_SHIFT_STEP_S) % 4;
    }
    return (int)((tick / (uint32_t)AV_STANDBY_SHIFT_FALLBACK_TICKS) % 4u);
}

static inline void av_standby_shift_offset(int phase, int *ox, int *oy)
{
    switch (phase & 3) {
    case 1:
        *ox = 2;
        *oy = 0;
        break;
    case 2:
        *ox = 2;
        *oy = 2;
        break;
    case 3:
        *ox = 0;
        *oy = 2;
        break;
    case 0:
    default:
        *ox = 0;
        *oy = 0;
        break;
    }
}

/* Effective CO5300 0x51 target (%) for a power state. Never writes prefs. */
static inline int av_standby_brightness_pct(int power, int user_brightness,
                                            bool night)
{
    if (user_brightness < 0) {
        user_brightness = 0;
    } else if (user_brightness > 100) {
        user_brightness = 100;
    }
    switch (power) {
    case AV_STANDBY_POWER_SLEEP:
        return 0;
    case AV_STANDBY_POWER_DIM: {
        int cap = night ? 20 : 30;
        return user_brightness < cap ? user_brightness : cap;
    }
    case AV_STANDBY_POWER_AOD:
        return night ? 15 : 20;
    case AV_STANDBY_POWER_ACTIVE:
    default:
        return user_brightness;
    }
}

/* Automatic standby is allowed only with real, non-expired data. */
static inline bool av_standby_data_usable(bool demo, bool unpaired,
                                          int hero_pct, bool stale,
                                          int age_seconds)
{
    if (demo || unpaired || hero_pct < 0) {
        return false;
    }
    if (stale && age_seconds > AV_STANDBY_STALE_SLEEP_S) {
        return false;
    }
    return true;
}

/* Next power state for the idle timer: 60 s -> DIM (or SLEEP without usable
 * data); +240 s -> LITE when aod_enabled, else SLEEP. Manual previews stay. */
static inline int av_standby_auto_target(int cur_power, bool auto_standby,
                                         bool aod_enabled, bool data_usable,
                                         bool boot_active, bool busy,
                                         uint32_t idle_ticks)
{
    if (boot_active || busy) {
        return cur_power;
    }
    if (cur_power == AV_STANDBY_POWER_ACTIVE) {
        if (idle_ticks < (uint32_t)AV_STANDBY_IDLE_DIM_TICKS) {
            return cur_power;
        }
        if (!data_usable) {
            return AV_STANDBY_POWER_SLEEP;
        }
        return AV_STANDBY_POWER_DIM;
    }
    if (!auto_standby) {
        return cur_power;
    }
    if (!data_usable) {
        return AV_STANDBY_POWER_SLEEP;
    }
    if (cur_power == AV_STANDBY_POWER_DIM &&
        idle_ticks >= (uint32_t)AV_STANDBY_IDLE_LATE_TICKS) {
        return aod_enabled ? AV_STANDBY_POWER_AOD : AV_STANDBY_POWER_SLEEP;
    }
    return cur_power;
}

/* STALE label minutes: 0 -> "STALE", N -> "STALE Nm". */
static inline int av_standby_stale_minutes(int age_seconds)
{
    if (age_seconds <= 0) {
        return 0;
    }
    return age_seconds / 60;
}

static inline int av_standby_lens(int default_lens, bool show_30d,
                                  bool has_extra)
{
    int lens = default_lens;
    if (lens < 0 || lens > 2) {
        lens = 0;
    }
    if (lens == 2 && (!show_30d || !has_extra)) {
        lens = 0;
    }
    return lens;
}

static inline int av_standby_clock_minute(int sod)
{
    if (sod < 0 || sod >= AV_STANDBY_SECONDS_PER_DAY) {
        return -1;
    }
    return sod / 60;
}
