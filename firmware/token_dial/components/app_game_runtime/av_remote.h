// SPDX-License-Identifier: Apache-2.0
/* Token Dial v0.9 remote preferences/control RPC (ESP-Iris service 0x2001).
 *
 * Methods (coexisting with av_live's method 1):
 *   2 SET_PREFS: request 24-byte AVC1 block, response 1 status byte
 *                (0x00 accepted/staged, 0x01 rejected, state unchanged).
 *   3 GET_PREFS: request payload empty (ignored), response 24-byte AVC1
 *                snapshot of the most recently published settings.
 *   4 ACTION:    request 4 bytes [action, arg, 0, 0], response 1 status byte.
 *                action 1=set lens(arg 0..2), 2=go MAIN, 3=go DETAIL
 *                (arg 0..2 PULSE/LEDGER/LOG), 4=go HUB, 5=go ABOUT.
 *
 * AVC1 layout (24 bytes, little-endian scalar bytes):
 *   0..3 "AVC1"; 4 version=1; 5 reserved=0;
 *   6 lang 0/1; 7 large_type; 8 reduce_motion; 9 aod_enabled;
 *   10 brightness 20..100; 11 sound_on; 12 sound_volume 20..100;
 *   13 sound_tone 0/1; 14 adaptive_chime; 15 haptics_on;
 *   16 haptics_strength 0/1; 17 dnd; 18 face_dnd;
 *   19 accent_theme 0..4; 20 show_30d 0/1; 21 default_lens 0..2;
 *   22..23 reserved=0.
 */
#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "av_ui_state.h"

#ifdef __cplusplus
extern "C" {
#endif

#define AV_REMOTE_SERVICE_ID 0x2001U
#define AV_REMOTE_METHOD_SET_PREFS 2U
#define AV_REMOTE_METHOD_GET_PREFS 3U
#define AV_REMOTE_METHOD_ACTION 4U
#define AV_REMOTE_CONFIG_SIZE 24U
#define AV_REMOTE_ACTION_SIZE 4U

#define AV_REMOTE_RPC_OK 0x00U
#define AV_REMOTE_RPC_REJECTED 0x01U

/* av_remote_tick() return bits. */
#define AV_REMOTE_TICK_CONFIG_CHANGED 0x01U /* applied config changed AVC1 fields */
#define AV_REMOTE_TICK_ACTION_APPLIED 0x02U /* staged action was applied to ui */

/* Register the three ESP-Iris RPC handlers on device (host: reset test state).
 * Call once at runtime initialize, after av_live_init(). */
void av_remote_init(void);
void av_remote_shutdown(void);

/* Encode ui's persisted settings into a 24-byte AVC1 block (clamps fields).
 * Returns false for NULL arguments. */
bool av_remote_avc1_encode(const av_ui_state_t *ui, uint8_t out[AV_REMOTE_CONFIG_SIZE]);

/* Strictly validate a 24-byte AVC1 block: exact length, magic, version,
 * reserved bytes zero, booleans <=1 and all ranges in spec. */
bool av_remote_avc1_validate(const uint8_t *data, size_t len);

/* Strictly decode a 24-byte AVC1 block into the persisted fields of *ui.
 * On failure returns false and leaves *ui untouched; transient fields are
 * never modified. */
bool av_remote_avc1_decode(const uint8_t *data, size_t len, av_ui_state_t *ui);

/* Publish the current ui settings as the GET_PREFS snapshot (main loop). */
void av_remote_publish(const av_ui_state_t *ui);

/* Main-loop tick: atomically consume the staged SET_PREFS config and ACTION
 * (if any), apply them to *ui, defensively clamp lens 2 -> 0 when show_30d is
 * false, and publish the latest AVC1 snapshot for GET_PREFS. Returns
 * AV_REMOTE_TICK_CONFIG_CHANGED (bit0, persist prefs) and/or
 * AV_REMOTE_TICK_ACTION_APPLIED (bit1); cheap enough to call every frame.
 * Action 1 arg 2 is clamped to lens 0 when ui->show_30d is false. */
uint32_t av_remote_tick(av_ui_state_t *ui);

/* ESP-Iris RPC handler entry (host tests and device glue).
 * `request` points to an esp_iris_rpc_request_t (device) or a layout-identical
 * host struct: uint16 service_id, uint16 method_id, uint32 request_id,
 * uint32 deadline_ms, const uint8_t *payload, size_t payload_size.
 * Returns 0 when handled (including rejected request payloads, whose status
 * byte is 0x01) and non-zero for invalid arguments/unsupported method.
 * Response bytes are written only when capacity is sufficient. */
int av_remote_rpc_handler(const void *request, uint8_t *response,
                          size_t response_capacity, size_t *response_size);

#ifdef __cplusplus
}
#endif
