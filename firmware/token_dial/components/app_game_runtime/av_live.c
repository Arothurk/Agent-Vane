// SPDX-License-Identifier: Apache-2.0
/*
 * Token Dial v0.6 live snapshot transport (av_live.h implementation).
 *
 * Device (ESP_PLATFORM): registers the ESP-Iris RPC handler for service
 * 0x2001 / method 1. The RPC task validates and stages packets; the main loop
 * reads views through av_live_get_view() / av_live_age_ticks(). A single
 * short portMUX critical section protects the small static snapshot record
 * (no heap, no logging, no long work under the lock).
 *
 * Host: no IDF or ESP-Iris headers/symbols. av_live_init()/av_live_shutdown()
 * are no-ops; the packet/view logic is identical for host tests.
 *
 * Tick domain: av_live_set_packet() stores the caller tick verbatim (host
 * tests and any direct caller own the tick domain). The RPC handler runs on
 * the Iris worker task and cannot observe the runtime loop's tick, so an
 * RPC-accepted packet is marked "rx pending" and av_live_get_view() /
 * av_live_age_ticks() stamp rx_tick with the first tick seen from the loop.
 * This keeps staleness and the reset countdown in the caller's own 30 Hz tick
 * domain without cross-task clock assumptions (tick wrap-around works because
 * all age math is unsigned modulo 2^32).
 */
#include "av_live.h"

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#if defined(ESP_PLATFORM)
#include "esp_err.h"
#include "esp_iris.h"
#include "freertos/FreeRTOS.h"
#include "nvs.h"
#include "nvs_flash.h"
#endif

/* ------------------------------------------------------------------------- */
/* Protocol constants                                                        */
/* ------------------------------------------------------------------------- */
enum {
    LIVE_VERSION = 1,
    LIVE_PROVIDER_MAX = 2,          /* claude 0, codex 1, opencode 2 */
    LIVE_PHASE_MAX = 8,             /* AV_PHASE_COUNT - 1 */
    LIVE_HERO_MIN = -1,
    LIVE_HERO_MAX = 100,
    LIVE_WEEK_MIN = 0,
    LIVE_WEEK_MAX = 100,
    LIVE_ETA_MIN = -1,
    LIVE_ETA_MAX = 100000,
    LIVE_OVERAGE_MIN = 0,
    LIVE_OVERAGE_MAX = 100,
    LIVE_AGE_MIN = 0,
    LIVE_AGE_MAX = 100000,
    LIVE_RESET_SECONDS_MIN = 0,
    LIVE_RESET_SECONDS_MAX = 10000000,
    LIVE_BATTERY_MIN = 0,
    LIVE_BATTERY_MAX = 100,
    LIVE_TICKS_PER_SECOND = 30,
    LIVE_EXT_MARKER = 0x80,
    LIVE_EXTRA_NONE = 0xFF,
    LIVE_EXTRA_MAX = 100,
    LIVE_SECONDS_PER_HOUR = 3600,
    LIVE_LOCAL_SECOND_MAX = 86399,
    LIVE_LOCAL_SECOND_SHIFT = 2,
    LIVE_LOCAL_SECOND_HIGH_MASK = 0x1FF,
    LIVE_FLAG_LOCAL_SECOND_RESERVED_MASK = 0xF800,
    LIVE_BURN_HISTORY_MAX = 8,
    LIVE_BURN_DT_MIN = 3,
    LIVE_BURN_DT_MAX = 900,
    LIVE_BURN_SCALE = 36000, /* pp/s -> tenths of pp/hour */
    LIVE_BURN_MAX_X10 = 32767,
    LIVE_ETA_CAP_MINUTES = 10080, /* 7 days */
    LIVE_BURN_SAMPLE_LIMIT = 255,
    AV_LIVE_RPC_STATUS_OK = 0x00,
    AV_LIVE_RPC_STATUS_REJECTED = 0x01
};

#define LIVE_FLAG_LIVE 0x0001u /* bit0: snapshot is live */
#define LIVE_FLAG_LOCAL_SECOND 0x0002u /* bit1: bits2..10 + reserved0 carry sec */
#define LIVE_CLOCK_FALLBACK "--:--"
#define LIVE_NVS_NAMESPACE "token_dial"
#define LIVE_NVS_KEY "live"
#define LIVE_NVS_SAVE_INTERVAL_TICKS 9000u /* 5 min at 30 Hz */

_Static_assert(LIVE_PROVIDER_MAX == (int)AV_PROVIDER_COUNT - 1,
               "provider range must match av_provider_t");
_Static_assert(LIVE_PHASE_MAX == (int)AV_PHASE_COUNT - 1,
               "phase range must match av_phase_t");
_Static_assert((int)AV_LIVE_EXT_MARKER == LIVE_EXT_MARKER,
               "extension marker must match header");
_Static_assert((int)AV_LIVE_EXTRA_NONE == LIVE_EXTRA_NONE,
               "no-extra marker must match header");

/* ------------------------------------------------------------------------- */
/* RPC request descriptor                                                    */
/* ------------------------------------------------------------------------- */
/*
 * Device: the real esp_iris_rpc_request_t passed by ESP-Iris.
 * Host: a layout-identical mirror so av_live_rpc_handler() can be exercised
 * without pulling ESP-Iris headers into the host build. Field order/types must
 * stay identical to esp_iris_rpc_request_t (av_live.h documents this).
 */
#if defined(ESP_PLATFORM)
typedef esp_iris_rpc_request_t live_rpc_request_t;
#else
typedef struct {
    uint16_t service_id;
    uint16_t method_id;
    uint32_t request_id;
    uint32_t deadline_ms;
    const uint8_t *payload;
    size_t payload_size;
} live_rpc_request_t;
#endif

/* ------------------------------------------------------------------------- */
/* Static snapshot state (all small, no heap)                                */
/* ------------------------------------------------------------------------- */
static bool s_valid;
static bool s_rx_pending; /* RPC-accepted packet waiting for a loop tick */
static uint32_t s_rx_tick;
static bool s_has_sequence;
static uint32_t s_last_sequence;
static av_live_packet_t s_packet;
#if defined(ESP_PLATFORM)
static bool s_nvs_loaded;
static bool s_persist_dirty;
static bool s_nvs_ever_saved;
static uint32_t s_nvs_last_save_tick;
#endif

/* v1.0 device-derived burn/ETA history. Updated only for accepted packets
 * under the lock; all fields are small and fixed-size (no heap). */
static bool s_burn_provider_seen;
static uint8_t s_burn_provider;
static bool s_burn_has_anchor;
static uint8_t s_burn_anchor_provider;
static int s_burn_anchor_used;
static uint32_t s_burn_anchor_unix;
static bool s_burn_seen_time;
static uint32_t s_burn_last_unix;
static int16_t s_burn_history[LIVE_BURN_HISTORY_MAX];
static uint8_t s_burn_history_count;
static uint8_t s_burn_samples_total;
static bool s_burn_reliable;
static int s_burn_mean_x10;

#if defined(ESP_PLATFORM)
static portMUX_TYPE s_lock = portMUX_INITIALIZER_UNLOCKED;
static bool s_registered;

#define LIVE_LOCK()   do { taskENTER_CRITICAL(&s_lock); } while (0)
#define LIVE_UNLOCK() do { taskEXIT_CRITICAL(&s_lock); } while (0)
#else
#define LIVE_LOCK()   ((void)0)
#define LIVE_UNLOCK() ((void)0)
#endif

/* ------------------------------------------------------------------------- */
/* Validation (pure, operates on locals; commits nothing)                    */
/* ------------------------------------------------------------------------- */
static void live_sanitize_clock(char *dst, size_t dst_cap, const char *src,
                                size_t src_len, const char *fallback)
{
    if (dst == NULL || dst_cap == 0u) {
        return;
    }
    size_t n = 0u;
    for (size_t i = 0u; i < src_len && (n + 1u) < dst_cap; ++i) {
        unsigned char c = (unsigned char)src[i];
        if (c == 0u) {
            break;
        }
        if (c >= 32u && c <= 126u) {
            dst[n++] = (char)c;
        }
    }
    if (n == 0u && fallback != NULL) {
        size_t i = 0u;
        while (fallback[i] != '\0' && (i + 1u) < dst_cap) {
            dst[i] = fallback[i];
            ++i;
        }
        n = i;
    }
    dst[n] = '\0';
}

/*
 * Validate a 64-byte AVL1 packet and build the sanitized internal copy.
 * Rejects non-printable/missing clocks? No: clocks are sanitized to printable
 * ASCII 32..126, stopped at the first NUL or field end, always NUL-terminated,
 * and fall back to "--:--" when nothing printable remains.
 * reserved[6]: v0.8 extension when reserved[1] == 0x80 (extra_left_pct 0..100
 * or 0xFF = none; >100 rejected; reset hours are free u16 LE values). Legacy
 * packets (marker != 0x80) are accepted; extended fields decode as no extra /
 * zero week reset.
 * v1.0 local time-of-day: flags bit1 marks valid metadata; bits2..10 carry
 * (sec>>8)&0x1FF, reserved0 carries sec&0xFF. When bit1 is set, sec must be
 * <= 86399 and flags bits11..15 must be zero, otherwise reject the packet.
 * Legacy packets (bit1 clear) keep accepting arbitrary other flags bits and
 * expose observed_second_of_day = -1.
 */
static bool live_validate(const void *data, size_t len, av_live_packet_t *out)
{
    if (data == NULL || out == NULL || len != (size_t)AV_LIVE_PACKET_SIZE) {
        return false;
    }
    av_live_packet_t raw;
    memcpy(&raw, data, sizeof(raw));

    if (raw.magic[0] != 'A' || raw.magic[1] != 'V' ||
        raw.magic[2] != 'L' || raw.magic[3] != '1') {
        return false;
    }
    if (raw.version != (uint16_t)LIVE_VERSION) {
        return false;
    }
    if (raw.provider > (uint8_t)LIVE_PROVIDER_MAX) {
        return false;
    }
    if (raw.phase > (uint8_t)LIVE_PHASE_MAX) {
        return false;
    }
    if (raw.hero_left_pct < LIVE_HERO_MIN || raw.hero_left_pct > LIVE_HERO_MAX) {
        return false;
    }
    if (raw.week_left_pct < LIVE_WEEK_MIN || raw.week_left_pct > LIVE_WEEK_MAX) {
        return false;
    }
    int32_t eta = (int32_t)raw.eta_minutes;
    if (eta < LIVE_ETA_MIN || eta > LIVE_ETA_MAX) {
        return false;
    }
    if (raw.overage_pct < LIVE_OVERAGE_MIN ||
        raw.overage_pct > LIVE_OVERAGE_MAX) {
        return false;
    }
    int32_t age = (int32_t)raw.age_minutes;
    if (age < LIVE_AGE_MIN || age > LIVE_AGE_MAX) {
        return false;
    }
    if ((raw.flags & LIVE_FLAG_LIVE) == 0u) {
        return false;
    }
    if ((raw.flags & LIVE_FLAG_LOCAL_SECOND) != 0u) {
        if ((raw.flags & (uint16_t)LIVE_FLAG_LOCAL_SECOND_RESERVED_MASK) != 0u) {
            return false;
        }
        uint32_t sec =
            (((uint32_t)(raw.flags >> LIVE_LOCAL_SECOND_SHIFT) &
              (uint32_t)LIVE_LOCAL_SECOND_HIGH_MASK) << 8) |
            (uint32_t)raw.reserved0;
        if (sec > (uint32_t)LIVE_LOCAL_SECOND_MAX) {
            return false;
        }
    }
    if (raw.reset_seconds < LIVE_RESET_SECONDS_MIN ||
        raw.reset_seconds > LIVE_RESET_SECONDS_MAX) {
        return false;
    }
    /* battery_soc is uint8_t, so the lower bound 0 is guaranteed. */
    if (raw.battery_soc > (uint8_t)LIVE_BATTERY_MAX) {
        return false;
    }
    /* v0.8 extended reserved bytes: an explicit extra percentage must be
     * 0..100; 0xFF means "no extra". Other marker values are legacy packets. */
    if (raw.reserved[1] == (uint8_t)LIVE_EXT_MARKER &&
        raw.reserved[0] != (uint8_t)LIVE_EXTRA_NONE &&
        raw.reserved[0] > (uint8_t)LIVE_EXTRA_MAX) {
        return false;
    }

    av_live_packet_t clean;
    memset(&clean, 0, sizeof(clean));
    memcpy(&clean, &raw, sizeof(clean));
    live_sanitize_clock(clean.reset_clock, sizeof(clean.reset_clock),
                        raw.reset_clock, sizeof(raw.reset_clock),
                        LIVE_CLOCK_FALLBACK);
    live_sanitize_clock(clean.week_reset_clock, sizeof(clean.week_reset_clock),
                        raw.week_reset_clock, sizeof(raw.week_reset_clock),
                        LIVE_CLOCK_FALLBACK);
    memcpy(out, &clean, sizeof(clean));
    return true;
}

/* ------------------------------------------------------------------------- */
/* v1.0 burn/EMA/history derivation (called with the lock held)              */
/* ------------------------------------------------------------------------- */
static void live_burn_clear_locked(void)
{
    s_burn_has_anchor = false;
    s_burn_anchor_provider = 0u;
    s_burn_anchor_used = 0;
    s_burn_anchor_unix = 0u;
    s_burn_history_count = 0u;
    s_burn_samples_total = 0u;
    s_burn_reliable = false;
    s_burn_mean_x10 = 0;
    memset(s_burn_history, 0, sizeof(s_burn_history));
}

static void live_burn_update_locked(const av_live_packet_t *pkt)
{
    const bool has_used = pkt->hero_left_pct >= 0;
    const int used = has_used ? (100 - (int)pkt->hero_left_pct) : 0;
    const uint32_t now = pkt->observed_unix;

    if (!s_burn_provider_seen || pkt->provider != s_burn_provider) {
        s_burn_provider_seen = true;
        s_burn_provider = pkt->provider;
        s_burn_seen_time = false;
        live_burn_clear_locked();
    }

    /* A backwards timestamp is a snapshot reset/restart: drop history and
     * re-anchor to this packet without sampling across the discontinuity. */
    if (s_burn_seen_time && now < s_burn_last_unix) {
        live_burn_clear_locked();
    }
    s_burn_last_unix = now;
    s_burn_seen_time = true;

    if (!has_used) {
        s_burn_has_anchor = false;
        return;
    }
    if (!s_burn_has_anchor) {
        s_burn_has_anchor = true;
        s_burn_anchor_provider = pkt->provider;
        s_burn_anchor_used = used;
        s_burn_anchor_unix = now;
        return;
    }

    int64_t dt = (int64_t)now - (int64_t)s_burn_anchor_unix;
    if (dt > (int64_t)LIVE_BURN_DT_MAX) {
        /* Too long between samples: re-anchor without sampling. */
        s_burn_anchor_used = used;
        s_burn_anchor_unix = now;
        return;
    }
    if (dt < (int64_t)LIVE_BURN_DT_MIN) {
        /* Keep the anchor so faster host updates accumulate into a valid
         * >= 3 s sample window. */
        return;
    }

    const int delta = used - s_burn_anchor_used;
    if (delta < -100 || delta > 100 ||
        pkt->provider != s_burn_anchor_provider) {
        s_burn_anchor_used = used;
        s_burn_anchor_unix = now;
        return;
    }

    int64_t inst = ((int64_t)delta * (int64_t)LIVE_BURN_SCALE) / dt;
    if (inst < 0) {
        inst = 0; /* usage decrease/reset clamps to zero burn */
    }
    if (inst > (int64_t)LIVE_BURN_MAX_X10) {
        inst = (int64_t)LIVE_BURN_MAX_X10;
    }

    if (s_burn_history_count < (uint8_t)LIVE_BURN_HISTORY_MAX) {
        s_burn_history[s_burn_history_count++] = (int16_t)inst;
    } else {
        for (int i = 1; i < LIVE_BURN_HISTORY_MAX; ++i) {
            s_burn_history[i - 1] = s_burn_history[i];
        }
        s_burn_history[LIVE_BURN_HISTORY_MAX - 1] = (int16_t)inst;
    }
    if (s_burn_samples_total < (uint8_t)LIVE_BURN_SAMPLE_LIMIT) {
        s_burn_samples_total++;
    }
    s_burn_reliable = s_burn_samples_total >= 2u;

    int sum = 0;
    for (uint8_t i = 0u; i < s_burn_history_count; ++i) {
        sum += (int)s_burn_history[i];
    }
    s_burn_mean_x10 = s_burn_history_count > 0u
                          ? sum / (int)s_burn_history_count
                          : 0;

    s_burn_anchor_used = used;
    s_burn_anchor_unix = now;
    s_burn_anchor_provider = pkt->provider;
}

/* ------------------------------------------------------------------------- */
/* Atomic commit (sequence check + state write under one lock)               */
/* ------------------------------------------------------------------------- */
static bool live_commit(const av_live_packet_t *pkt, uint32_t tick,
                        bool defer_rx_tick)
{
    bool accepted = false;
    LIVE_LOCK();
    if (!s_has_sequence || pkt->sequence > s_last_sequence) {
        memcpy(&s_packet, pkt, sizeof(s_packet));
        s_last_sequence = pkt->sequence;
        s_has_sequence = true;
        s_valid = true;
#if defined(ESP_PLATFORM)
        s_persist_dirty = true;
#endif
        live_burn_update_locked(pkt);
        if (defer_rx_tick) {
            s_rx_pending = true;
        } else {
            s_rx_tick = tick;
            s_rx_pending = false;
        }
        accepted = true;
    }
    LIVE_UNLOCK();
    return accepted;
}

/* ------------------------------------------------------------------------- */
/* Public API: packet / view / age                                           */
/* ------------------------------------------------------------------------- */
bool av_live_set_packet(const void *data, size_t len, uint32_t tick)
{
    av_live_packet_t pkt;
    if (!live_validate(data, len, &pkt)) {
        return false;
    }
    return live_commit(&pkt, tick, false);
}

static bool live_get_view_impl(av_game_view_t *out, uint32_t tick, bool allow_stale)
{
    if (out == NULL) {
        return false;
    }

    av_live_packet_t pkt;
    uint32_t age_ticks = 0u;
    int burn_x10 = 0;
    bool burn_reliable = false;
    int16_t burn_history[LIVE_BURN_HISTORY_MAX];
    uint8_t burn_history_count = 0u;
    LIVE_LOCK();
    if (!s_valid) {
        LIVE_UNLOCK();
        return false;
    }
    if (s_rx_pending) {
        s_rx_tick = tick;
        s_rx_pending = false;
        age_ticks = 0u;
    } else {
        age_ticks = tick - s_rx_tick; /* unsigned wrap-around safe */
    }
    if (age_ticks > (uint32_t)AV_LIVE_STALE_TICKS && !allow_stale) {
        LIVE_UNLOCK();
        return false;
    }
    bool stale = age_ticks > (uint32_t)AV_LIVE_STALE_TICKS;
    memcpy(&pkt, &s_packet, sizeof(pkt));
    burn_x10 = s_burn_mean_x10;
    burn_reliable = s_burn_reliable;
    burn_history_count = s_burn_history_count;
    memcpy(burn_history, s_burn_history, sizeof(burn_history));
    LIVE_UNLOCK();

    int32_t elapsed_s = (int32_t)(age_ticks / (uint32_t)LIVE_TICKS_PER_SECOND);
    int32_t remaining = pkt.reset_seconds - elapsed_s;
    if (remaining < 0) {
        remaining = 0;
    }

    /* Decode the v0.8 reserved extension from the local packet copy (copied
     * under the lock above). Legacy packets leave extra unavailable and the
     * weekly reset at zero. */
    int extra_left_pct = -1;
    int extra_reset_seconds = 0;
    int week_reset_seconds = 0;
    if (pkt.reserved[1] == (uint8_t)LIVE_EXT_MARKER) {
        uint16_t week_hours = (uint16_t)pkt.reserved[4] |
                              (uint16_t)((uint16_t)pkt.reserved[5] << 8);
        week_reset_seconds = (int)week_hours * LIVE_SECONDS_PER_HOUR;
        if (pkt.reserved[0] != (uint8_t)LIVE_EXTRA_NONE) {
            uint8_t pct = pkt.reserved[0];
            if (pct > (uint8_t)LIVE_EXTRA_MAX) {
                pct = (uint8_t)LIVE_EXTRA_MAX;
            }
            uint16_t extra_hours = (uint16_t)pkt.reserved[2] |
                                   (uint16_t)((uint16_t)pkt.reserved[3] << 8);
            extra_left_pct = (int)pct;
            extra_reset_seconds = (int)extra_hours * LIVE_SECONDS_PER_HOUR;
        }
    }

    av_game_view_t view;
    memset(&view, 0, sizeof(view));
    view.provider = (av_provider_t)pkt.provider;
    view.phase = (av_phase_t)pkt.phase;
    view.demo = (pkt.phase == (uint8_t)AV_PHASE_DEMO);
    view.hero_left_pct = (int)pkt.hero_left_pct;
    view.week_left_pct = (int)pkt.week_left_pct;
    view.eta_minutes = (int)pkt.eta_minutes;
    view.overage_pct = (int)pkt.overage_pct;
    view.age_minutes = (int)pkt.age_minutes;
    view.age_seconds = elapsed_s < 0 ? 0 : (int)elapsed_s;
    view.reset_seconds = (int)remaining;
    view.battery_soc = (int)pkt.battery_soc;
    view.on_battery = false;
    view.charging = false;
    memcpy(view.reset_clock, pkt.reset_clock, sizeof(view.reset_clock));
    memcpy(view.week_reset_clock, pkt.week_reset_clock,
           sizeof(view.week_reset_clock));
    view.reset_clock[sizeof(view.reset_clock) - 1u] = '\0';
    view.week_reset_clock[sizeof(view.week_reset_clock) - 1u] = '\0';
    view.week_reset_seconds = week_reset_seconds;
    view.extra_left_pct = extra_left_pct;
    view.extra_reset_seconds = extra_reset_seconds;

    /* v1.0 local time-of-day metadata (legacy packets report -1). */
    int observed_second = -1;
    if ((pkt.flags & LIVE_FLAG_LOCAL_SECOND) != 0u) {
        uint32_t sec =
            (((uint32_t)(pkt.flags >> LIVE_LOCAL_SECOND_SHIFT) &
              (uint32_t)LIVE_LOCAL_SECOND_HIGH_MASK) << 8) |
            (uint32_t)pkt.reserved0;
        if (sec <= (uint32_t)LIVE_LOCAL_SECOND_MAX) {
            observed_second = (int)sec;
        }
    }
    view.observed_second_of_day = observed_second;

    /* v1.0 burn/EMA/history/ETA metadata. */
    view.burn_pp_per_h_x10 = burn_x10;
    view.burn_reliable = burn_reliable;
    memset(view.burn_history_x10, 0, sizeof(view.burn_history_x10));
    if (burn_history_count > (uint8_t)LIVE_BURN_HISTORY_MAX) {
        burn_history_count = (uint8_t)LIVE_BURN_HISTORY_MAX;
    }
    view.burn_history_count = burn_history_count;
    memcpy(view.burn_history_x10, burn_history, sizeof(view.burn_history_x10));

    int eta_estimate = -1;
    if (burn_reliable && burn_x10 > 0 && pkt.hero_left_pct >= 0) {
        int64_t mins =
            ((int64_t)pkt.hero_left_pct * 600 + (int64_t)burn_x10 - 1) /
            (int64_t)burn_x10;
        if (mins > (int64_t)LIVE_ETA_CAP_MINUTES) {
            mins = (int64_t)LIVE_ETA_CAP_MINUTES;
        }
        if (mins < 0) {
            mins = 0;
        }
        eta_estimate = (int)mins;
    }
    view.eta_estimate_minutes = eta_estimate;

    if (stale) {
        view.phase = AV_PHASE_STALE;
        view.demo = false;
        view.eta_minutes = -1;
        view.eta_estimate_minutes = -1;
        view.burn_reliable = false;
        view.age_minutes = elapsed_s / 60;
        view.age_seconds = elapsed_s < 0 ? 0 : (int)elapsed_s;
    }

    *out = view;
    return true;
}

bool av_live_get_view(av_game_view_t *out, uint32_t tick)
{
    return live_get_view_impl(out, tick, false);
}

bool av_live_get_last_view(av_game_view_t *out, uint32_t tick)
{
    return live_get_view_impl(out, tick, true);
}

uint32_t av_live_age_ticks(uint32_t tick)
{
    uint32_t age_ticks;
    LIVE_LOCK();
    if (!s_valid) {
        LIVE_UNLOCK();
        return 0xFFFFFFFFu;
    }
    if (s_rx_pending) {
        s_rx_tick = tick;
        s_rx_pending = false;
        age_ticks = 0u;
    } else {
        age_ticks = tick - s_rx_tick; /* unsigned wrap-around safe */
    }
    LIVE_UNLOCK();
    return age_ticks;
}

/* ------------------------------------------------------------------------- */
/* v2.1 NVS persistence (device only)                                        */
/* ------------------------------------------------------------------------- */
#if defined(ESP_PLATFORM)
static void live_nvs_save(const av_live_packet_t *pkt)
{
    if (pkt == NULL) {
        return;
    }
    if (nvs_flash_init() != ESP_OK) {
        /* Never erase NVS here: other application/Vibe data may live there. */
        return;
    }
    nvs_handle_t handle;
    if (nvs_open(LIVE_NVS_NAMESPACE, NVS_READWRITE, &handle) != ESP_OK) {
        return;
    }
    if (nvs_set_blob(handle, LIVE_NVS_KEY, pkt, sizeof(*pkt)) == ESP_OK) {
        (void)nvs_commit(handle);
    }
    nvs_close(handle);
}

static void live_nvs_load(uint32_t tick)
{
    if (nvs_flash_init() != ESP_OK) {
        return;
    }
    nvs_handle_t handle;
    if (nvs_open(LIVE_NVS_NAMESPACE, NVS_READONLY, &handle) != ESP_OK) {
        return;
    }
    av_live_packet_t stored;
    size_t len = sizeof(stored);
    esp_err_t err = nvs_get_blob(handle, LIVE_NVS_KEY, &stored, &len);
    nvs_close(handle);
    if (err != ESP_OK || len != sizeof(stored)) {
        return;
    }
    av_live_packet_t clean;
    if (!live_validate(&stored, sizeof(stored), &clean)) {
        return;
    }
    LIVE_LOCK();
    if (!s_valid) {
        memcpy(&s_packet, &clean, sizeof(s_packet));
        s_last_sequence = 0u;
        s_has_sequence = false; /* allow the first fresh packet to arrive */
        s_valid = true;
        s_rx_pending = false;
        /* A restored packet is always stale immediately after boot. */
        s_rx_tick = tick - ((uint32_t)AV_LIVE_STALE_TICKS + 1u);
        live_burn_clear_locked();
        s_persist_dirty = false;
    }
    LIVE_UNLOCK();
}

void av_live_service(uint32_t tick)
{
    if (!s_nvs_loaded) {
        s_nvs_loaded = true;
        live_nvs_load(tick);
    }
    av_live_packet_t pkt;
    bool save = false;
    LIVE_LOCK();
    if (s_persist_dirty && s_valid) {
        if (!s_nvs_ever_saved ||
            (uint32_t)(tick - s_nvs_last_save_tick) >= LIVE_NVS_SAVE_INTERVAL_TICKS) {
            memcpy(&pkt, &s_packet, sizeof(pkt));
            s_persist_dirty = false;
            s_nvs_ever_saved = true;
            s_nvs_last_save_tick = tick;
            save = true;
        }
    }
    LIVE_UNLOCK();
    if (save) {
        live_nvs_save(&pkt);
    }
}
#else
void av_live_service(uint32_t tick)
{
    (void)tick;
}
#endif

/* ------------------------------------------------------------------------- */
/* RPC handler (exposed entry + device adapter)                              */
/* ------------------------------------------------------------------------- */
int av_live_rpc_handler(const void *request, uint8_t *response,
                        size_t response_capacity, size_t *response_size)
{
    if (response_size == NULL) {
        return -1;
    }
    *response_size = 0u;
    if (request == NULL) {
        return -1;
    }

    const live_rpc_request_t *req = (const live_rpc_request_t *)request;
    uint8_t status = (uint8_t)AV_LIVE_RPC_STATUS_REJECTED;
    if (req->payload_size == (size_t)AV_LIVE_PACKET_SIZE) {
        av_live_packet_t pkt;
        if (live_validate(req->payload, req->payload_size, &pkt) &&
            live_commit(&pkt, 0u, true)) {
            status = (uint8_t)AV_LIVE_RPC_STATUS_OK;
        }
    }
    if (response != NULL && response_capacity >= 1u) {
        response[0] = status;
        *response_size = 1u;
    }
    return 0;
}

#if defined(ESP_PLATFORM)
static esp_err_t live_iris_rpc_handler(const esp_iris_rpc_request_t *request,
                                       uint8_t *response,
                                       size_t response_capacity,
                                       size_t *response_size, void *user_ctx)
{
    (void)user_ctx;
    size_t written = 0u;
    int rc = av_live_rpc_handler(request, response, response_capacity, &written);
    if (response_size != NULL) {
        *response_size = written;
    }
    return rc == 0 ? ESP_OK : ESP_ERR_INVALID_ARG;
}

void av_live_init(void)
{
    if (s_registered) {
        return;
    }
    /* Duplicate/already-registered (ESP_ERR_INVALID_STATE), disabled Iris
     * (ESP_ERR_NOT_SUPPORTED), table full, etc. are non-fatal and silent. */
    if (esp_iris_rpc_register(AV_LIVE_SERVICE_ID, AV_LIVE_METHOD_ID,
                              live_iris_rpc_handler, NULL) == ESP_OK) {
        s_registered = true;
    }
}

void av_live_shutdown(void)
{
    if (!s_registered) {
        return;
    }
    esp_err_t err = esp_iris_rpc_unregister(AV_LIVE_SERVICE_ID,
                                            AV_LIVE_METHOD_ID);
    /* Keep the flag on busy (ESP_ERR_INVALID_STATE) so a later shutdown can
     * retry; every other result means the entry is gone or cannot exist. */
    if (err != ESP_ERR_INVALID_STATE) {
        s_registered = false;
    }
}
#else
void av_live_init(void)
{
    /* Host: no ESP-Iris RPC service to register. */
}

void av_live_shutdown(void)
{
    /* Host: no ESP-Iris RPC service to unregister. */
}
#endif
