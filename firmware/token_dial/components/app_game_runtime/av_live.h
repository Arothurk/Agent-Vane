// SPDX-License-Identifier: Apache-2.0
/* Token Dial v0.6 live host snapshot transport (ESP-Iris RPC service 0x2001/1). */
#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "../app_game/include/app_game.h"

#ifdef __cplusplus
extern "C" {
#endif

#define AV_LIVE_SERVICE_ID 0x2001U
#define AV_LIVE_METHOD_ID 1U
#define AV_LIVE_PACKET_SIZE 64U
#define AV_LIVE_STALE_TICKS 450U /* 15 s at 30 Hz (3 x 5 s heartbeat budget) */
#define AV_LIVE_EXT_MARKER 0x80U   /* reserved[1]: v0.8 extended reserved layout */
#define AV_LIVE_EXTRA_NONE 0xFFU   /* reserved[0]: no 30D/extra window */
#define AV_LIVE_FLAG_LIVE 0x0001U  /* flags bit0: snapshot is live */
#define AV_LIVE_FLAG_LOCAL_SECOND 0x0002U /* flags bit1: local-second fields valid */

#pragma pack(push, 1)
typedef struct {
    char magic[4];             /* "AVL1" */
    uint16_t version;          /* 1 */
    uint8_t provider;          /* 0 claude, 1 codex, 2 opencode */
    uint8_t phase;             /* av_phase_t value 0..8 */
    int16_t hero_left_pct;     /* -1 allowed (= "no data"), else 0..100 */
    int16_t week_left_pct;     /* 0..100 */
    int16_t eta_minutes;       /* -1 allowed, else >= 0 */
    int16_t overage_pct;       /* 0..100 */
    int16_t age_minutes;       /* >= 0 */
    uint16_t flags;            /* bit0 snapshot live; bit1 local-second marker (v1.0);
                                * when bit1 set: bits2..10 = (sec>>8)&0x1FF,
                                * bits11..15 must be 0; bit1=0 = legacy packet */
    int32_t reset_seconds;     /* >= 0 */
    uint8_t battery_soc;       /* 0..100 */
    uint8_t reserved0;         /* v1.0: local sec&0xFF when flags bit1 set; legacy 0 */
    char reset_clock[8];       /* "22:40" */
    char week_reset_clock[16]; /* "MON 00:00" */
    uint32_t sequence;         /* monotonically increasing */
    uint32_t observed_unix;    /* host observation time, Unix seconds */
    uint8_t reserved[6];       /* v0.8 ext: [0] extra_left_pct/0xFF, [1] 0x80,
                                * [2..3] extra_reset_hours LE, [4..5] week_reset_hours LE;
                                * legacy v0.6 packets carry zeros (no extra/week reset) */
} av_live_packet_t;
#pragma pack(pop)

_Static_assert(sizeof(av_live_packet_t) == AV_LIVE_PACKET_SIZE, "AVL1 packet size must be 64");

/* Register the ESP-Iris RPC handler on device (no-op on host). */
void av_live_init(void);
void av_live_shutdown(void);

/* Validate + store a packet (used by the RPC handler and host tests). Rejects
 * bad magic/version/size/sequence/out-of-range fields atomically. */
bool av_live_set_packet(const void *data, size_t len, uint32_t tick);

/* Fill a view from the newest accepted packet and compute countdown against
 * tick. Returns true only when fresh (age <= AV_LIVE_STALE_TICKS). Returns
 * false and leaves *out untouched when no fresh snapshot exists. Also fills
 * the v1.0 metadata fields: observed_second_of_day from flags bit1/reserved0
 * (-1 for legacy packets), and device-derived burn/ETA/history from accepted
 * packets of the same provider with increasing observed_unix. */
bool av_live_get_view(av_game_view_t *out, uint32_t tick);

/* v2.0 truthful stale retention: if a live packet has ever been accepted,
 * always fill *out from the newest packet. When the packet is older than
 * AV_LIVE_STALE_TICKS the view carries AV_PHASE_STALE, updated age_minutes /
 * age_seconds (time since the last accepted packet), no ETA and demo=false.
 * Returns false only when no packet has ever been accepted. */
bool av_live_get_last_view(av_game_view_t *out, uint32_t tick);

/* Main-loop housekeeping (v2.1): persist the newest accepted live packet to
 * device NVS (throttled to every 5 minutes, plus immediately on the first
 * arrival) so a device reboot with the host offline shows the last real values
 * as STALE instead of DEMO. Host builds: no-op. Call once per update tick with
 * the same tick domain used by the view getters. */
void av_live_service(uint32_t tick);

/* 0xFFFFFFFF when no packet has ever been accepted. */
uint32_t av_live_age_ticks(uint32_t tick);

/* ESP-Iris RPC handler entry (exposed for device build/tests).
 * `request` points to an esp_iris_rpc_request_t (device) or a layout-identical
 * host struct: uint16 service_id, uint16 method_id, uint32 request_id,
 * uint32 deadline_ms, const uint8_t *payload, size_t payload_size.
 * Returns 0 when handled (response optionally receives one status byte:
 * 0x00 = accepted, 0x01 = rejected; *response_size = 1 when capacity >= 1,
 * else 0) and non-zero for invalid arguments without changing live state.
 * RPC-accepted packets anchor their receive tick on the first view/age call
 * so the main-loop tick domain is used for freshness and countdown. */
int av_live_rpc_handler(const void *request, uint8_t *response,
                        size_t response_capacity, size_t *response_size);

#ifdef __cplusplus
}
#endif
