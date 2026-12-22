// SPDX-License-Identifier: Apache-2.0
/* Token Dial v1.0 AGENT DECK protocol + state (ESP-Iris service 0x2001).
 *
 * Methods (coexisting with av_live method 1, av_remote methods 2..4 and
 * av_voice methods 7..9):
 *   5 AGENT_SYNC: request completes an AGS1 session snapshot. A snapshot
 *                 that fits in the ESP-Iris Gateway raw-RPC limit (1024 B) is
 *                 sent directly as "AGS1"; larger snapshots (<= 4000 B) are
 *                 sent as ordered "AGC1" chunks (<= 1024 B each) that the
 *                 device reassembles before validating/applying AGS1.
 *                 Response is 1 status byte (0x00 accepted/staged, 0x01
 *                 rejected; invalid requests never change committed state).
 *   6 AGENT_POLL: empty request, response fixed 32-byte AGP1 state block.
 *
 * AGC1 chunk layout (little-endian scalars):
 *   0..3   "AGC1"; 4 ver=1; 5 reserved=0;
 *   6..7   total AGS1 length u16 (1..4000);
 *   8..9   chunk offset u16 (must equal bytes received so far);
 *   10..11 reserved=0; 12.. chunk bytes (nonempty).
 *
 * AGS1 layout (little-endian scalars):
 *   0..3   "AGS1"; 4 ver=1; 5 count (0..4);
 *   6      flags (bit0 host_live, bit1 demo; upper bits 0);
 *   7      reserved=0;
 *   8..11  sync_seq u32 (> 0 and > last accepted seq; first >= 1);
 *   12..15 updated_unix u32 (any value);
 *   then count 16-byte entries, in order:
 *     0 status u8 (0 idle, 1 running, 2 attention, 3 error);
 *     1 eflags u8 (bit0 has_title; upper bits 0);
 *     2 children_running u8; 3 children_total u8;
 *     4..7 updated_unix u32 LE;
 *     8..9 title_w u16 LE (0..320); 10..11 title_h u16 LE (0..20);
 *     12..15 reserved[4]=0.
 *   then, for each entry with has_title set, ceil(title_w/8)*title_h bytes
 *   of 1bpp MSB-left bitmap (1=ink), in entry order. The total request length
 *   must match exactly and stay <= 4000 bytes.
 *
 * AGP1 layout (32 bytes):
 *   0..3   "AGP1"; 4 ver=1;
 *   5      voice_flags (bit0 av_voice_recording, bit1 av_voice_clip_ready;
 *          upper bits 0);
 *   6      selected_index (0..3, or 0xFF when count == 0 / no selection);
 *   7      count (0..4);
 *   8..11  last_sync_seq u32 LE;
 *   12..15 action_seq u32 LE;
 *   16     action_code (0 none, 1 interrupt);
 *   17     action_index;
 *   18..19 reserved=0;
 *   20..23 voice_len u32 LE; 24..27 voice_seq u32 LE;
 *   28..31 reserved=0.
 *
 * Threading: the device RPC task builds each accepted AGS1 snapshot in the
 * inactive buffer of a double buffer and swaps a single active pointer under
 * a short portMUX critical section; UI code reads the immutable active
 * snapshot through av_agent_snapshot() without a lock. Selection/action
 * scalars share that short critical section. Host builds compile the same
 * protocol/state code with no-op lock macros; av_agent_init() resets state.
 */
#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define AV_AGENT_SERVICE_ID 0x2001U
#define AV_AGENT_METHOD_SYNC 5U
#define AV_AGENT_METHOD_POLL 6U

#define AV_AGENT_RPC_OK 0x00U
#define AV_AGENT_RPC_REJECTED 0x01U

#define AV_AGENT_MAX_ENTRIES 4U
#define AV_AGENT_MAX_TITLE_W 320U
#define AV_AGENT_MAX_TITLE_H 20U
#define AV_AGENT_MAX_TITLE_BYTES 800U   /* ceil(320/8) * 20 */
#define AV_AGENT_TITLE_ARENA_SIZE 3200U /* 4 * 800 */
#define AV_AGENT_SYNC_HEADER_SIZE 16U
#define AV_AGENT_SYNC_ENTRY_SIZE 16U
#define AV_AGENT_MAX_SYNC_SIZE 4000U
#define AV_AGENT_SYNC_CHUNK_MAGIC "AGC1"
#define AV_AGENT_SYNC_CHUNK_HEADER_SIZE 12U
#define AV_AGENT_RPC_REQUEST_MAX 1024U /* ESP-Iris Gateway per-RPC limit */
#define AV_AGENT_POLL_SIZE 32U

#define AV_AGENT_FLAG_HOST_LIVE 0x01U
#define AV_AGENT_FLAG_DEMO 0x02U
#define AV_AGENT_ENTRY_FLAG_HAS_TITLE 0x01U

#define AV_AGENT_VOICE_FLAG_RECORDING 0x01U
#define AV_AGENT_VOICE_FLAG_CLIP_READY 0x02U

#define AV_AGENT_ACTION_NONE 0U
#define AV_AGENT_ACTION_INTERRUPT 1U

typedef enum {
    AV_AGENT_STATUS_IDLE = 0,
    AV_AGENT_STATUS_RUNNING = 1,
    AV_AGENT_STATUS_ATTENTION = 2,
    AV_AGENT_STATUS_ERROR = 3
} av_agent_status_t;

/* One decoded AGS1 entry. `flags` mirrors the AGS1 eflags byte (bit0
 * has_title). `title_bitmap` points into the owning snapshot's title arena and
 * is NULL when the entry carries no bitmap; `title_bytes` is then 0. */
typedef struct {
    uint8_t status;              /* av_agent_status_t 0..3 */
    uint8_t flags;               /* bit0 = has_title */
    uint8_t children_running;
    uint8_t children_total;
    uint32_t updated_unix;       /* host-reported unix seconds */
    uint16_t title_w;            /* 0..320 */
    uint16_t title_h;            /* 0..20 */
    uint32_t title_bytes;        /* ceil(title_w/8)*title_h, or 0 */
    const uint8_t *title_bitmap; /* 1bpp MSB-left, 1=ink; NULL if absent */
} av_agent_entry_t;

/* Immutable active snapshot (read-only; returned by av_agent_snapshot()). */
typedef struct {
    uint8_t valid;               /* 1 after the first accepted AGENT_SYNC */
    uint8_t count;               /* 0..4 */
    uint8_t flags;               /* bit0 host_live, bit1 demo */
    uint8_t reserved;
    uint32_t sync_seq;           /* last accepted AGS1 sync_seq */
    uint32_t updated_unix;       /* AGS1 header updated_unix */
    av_agent_entry_t entries[AV_AGENT_MAX_ENTRIES];
    uint8_t title_data[AV_AGENT_TITLE_ARENA_SIZE];
} av_agent_snapshot_t;

/* Register the ESP-Iris RPC handlers for methods 5/6 on device (host: reset
 * test state). Call once at runtime initialize, after av_remote_init(). */
void av_agent_init(void);
void av_agent_shutdown(void);

/* Direct host-test entry for AGENT_SYNC: strictly validate an AGS1 packet and,
 * when valid with a strictly increasing sync_seq, atomically publish it by
 * swapping the double buffer and clamp the selection. Returns AV_AGENT_RPC_OK
 * (0x00) on accept or AV_AGENT_RPC_REJECTED (0x01) on any invalid input with
 * no observable state change. NULL/empty/short/long inputs are rejected. */
uint8_t av_agent_apply_sync(const uint8_t *data, size_t len);

/* Fill `out` with the 32-byte AGP1 block (no-op when out is NULL). */
void av_agent_poll(uint8_t out[AV_AGENT_POLL_SIZE]);

/* ESP-Iris RPC handler entries (host tests and device glue). `request` points
 * to an esp_iris_rpc_request_t on device or a layout-identical host struct:
 * uint16 service_id, uint16 method_id, uint32 request_id, uint32 deadline_ms,
 * const uint8_t *payload, size_t payload_size.
 *
 * Sync handler: returns 0 when handled (including rejected payloads, whose
 * response byte is 0x01) and non-zero for NULL request / NULL size. Poll
 * handler: returns 0 with 32 AGP1 bytes when the request payload is empty and
 * capacity is sufficient; returns non-zero for NULL request and non-empty
 * payloads. Responses are only written when capacity is sufficient. */
int av_agent_rpc_sync_handler(const void *request, uint8_t *response,
                              size_t response_capacity, size_t *response_size);
int av_agent_rpc_poll_handler(const void *request, uint8_t *response,
                              size_t response_capacity, size_t *response_size);

/* Authoritative selection/action API (thread-safe on device). */
int av_agent_count(void);            /* active snapshot count 0..4 */
int av_agent_selected(void);         /* clamped selection, 0 when count == 0 */
void av_agent_set_selected(int idx); /* clamp idx into 0..count-1 (0 if empty) */
void av_agent_next(void);            /* cycle selection forward; 0 if empty */

/* Queue an action for the host (code >= 1; code 0 is rejected and returns
 * false without touching action_seq/code/index). On success records
 * action_code=code, action_index=current clamped selection (0 when empty),
 * and increments action_seq (starts at 0; first request yields 1). */
bool av_agent_request_action(uint8_t code);

/* Read-only pointer to the active snapshot (never NULL; the initial empty
 * snapshot has valid=0, count=0). Lock-free on device. */
const av_agent_snapshot_t *av_agent_snapshot(void);

#ifdef __cplusplus
}
#endif
