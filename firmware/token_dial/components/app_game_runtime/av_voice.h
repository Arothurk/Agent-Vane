// SPDX-License-Identifier: Apache-2.0
/* Token Dial v1.0 voice input: AI key (GPIO7), ES8311 microphone, and the
 * ESP-Iris RPC methods 7/8/9 on service 0x2001 (shared with av_live/av_remote).
 *
 * Lifecycle / threading:
 *   - av_voice_init() resets software state and (device) registers the three
 *     RPC handlers. Hardware audio is brought up lazily on the first recording
 *     start; av_voice_shutdown() unregisters and releases audio resources.
 *   - av_voice_tick() runs on the 30 Hz UI loop. It advances the debounced AI
 *     key state machine, reads non-blocking I2S RX frames while recording,
 *     enforces the 5 s / 160000 byte cap, and returns at most one queued event
 *     (AI key tap/hold or a result staged by method 9). Time is tick-based.
 *   - RPC handlers may run on the ESP-Iris worker task concurrently with the
 *     UI loop. Clip metadata, host overlay state and the event queue are
 *     guarded by a short portMUX critical section; the PCM buffer is written
 *     only by the UI loop (or host test injection) and read by method 7 only
 *     after clip_ready is set.
 *
 * Audio format: 16 kHz mono S16LE, max 5 s = 160000 bytes.
 *
 * RPC 7 VOICE_CHUNK request: empty payload (offset 0) or 4-byte offset u32 LE.
 *   Response: 8-byte header + PCM: "AUD1", ver=1, status (0 ok, 1 unavailable/
 *   invalid offset/bad request, 2 audio error), len u16 LE, then len bytes
 *   (<= 3500 per chunk). offset == clip_len returns status 0 len 0;
 *   offset > clip_len or clip not ready returns status 1 len 0.
 *
 * RPC 8 VOICE_STATUS request (AVS1):
 *   0..3 "AVS1"; 4 ver=1; 5 state 0 idle/clear clip, 1 transcribing/clear
 *   clip, 2 sending, 3 sent, 4 error; 6 flags (bit0 has_strip, others 0);
 *   7 reserved=0; 8..9 strip_w u16 LE (<=320); 10..11 strip_h u16 LE (<=20);
 *   12.. bitmap ceil(w/8)*h bytes, 1bpp MSB-left. Total <= 4000 bytes.
 *   Without has_strip, strip_w/h must be 0 and payload length exactly 12.
 *   Response: 1 byte 0x00 accepted / 0x01 rejected (state unchanged).
 *
 * RPC 9 VOICE_CMD request: 2 bytes [cmd, 0]. 1 start recording (idle, no
 *   clip), 2 stop recording (recording -> freeze clip), 3 cancel (discard),
 *   4 inject short tap (next tick returns AV_VOICE_EVT_TAP). Response: 1 byte
 *   0x00 accepted / 0x01 rejected. Accepted commands stage the corresponding
 *   event for av_voice_tick().
 */
#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "av_ui_state.h"

#ifdef __cplusplus
extern "C" {
#endif

#define AV_VOICE_SERVICE_ID        0x2001U
#define AV_VOICE_METHOD_CHUNK      7U
#define AV_VOICE_METHOD_STATUS     8U
#define AV_VOICE_METHOD_CMD        9U

#define AV_VOICE_RPC_OK            0x00U
#define AV_VOICE_RPC_REJECTED      0x01U

#define AV_VOICE_CLIP_MAX_BYTES    160000U
#define AV_VOICE_CHUNK_MAX_BYTES   3500U
#define AV_VOICE_AUD1_HEADER_SIZE  8U
#define AV_VOICE_AVS1_HEADER_SIZE  12U
#define AV_VOICE_AVS1_MAX_BYTES    4000U
#define AV_VOICE_STRIP_MAX_W       320U
#define AV_VOICE_STRIP_MAX_H       20U
#define AV_VOICE_STRIP_MAX_BYTES   ((AV_VOICE_STRIP_MAX_W / 8U) * AV_VOICE_STRIP_MAX_H)

typedef enum {
    AV_VOICE_EVT_NONE = 0,
    AV_VOICE_EVT_TAP,
    AV_VOICE_EVT_RECORD_START,
    AV_VOICE_EVT_RECORD_STOP,
    AV_VOICE_EVT_CANCEL
} av_voice_event_t;

/* Runtime lifecycle. */
void av_voice_init(void);
void av_voice_shutdown(void);

/* Advance the 30 Hz voice state machine; returns at most one event per call. */
av_voice_event_t av_voice_tick(void);

/* v2.6 standby/boot gate: while enabled a debounced AI-key press edge emits
 * one TAP immediately to wake/skip, never starts long-press recording, and
 * the following release is swallowed; the next press after release behaves
 * normally once the gate is cleared. */
void av_voice_set_button_wake_only(bool wake_only);

/* Thread-safe state snapshots. */
bool av_voice_recording(void);
bool av_voice_clip_ready(void);
uint32_t av_voice_clip_len(void);
uint32_t av_voice_voice_seq(void);

/* Overlay card drawn last on every screen (safe area bottom bar). When the
 * AGENTS snapshot carries a selection, the card shows the target session
 * index and title so a spoken prompt's destination is visible before/while
 * it is transcribed and sent. */
void av_voice_draw_ui(const av_ui_state_t *ui, uint32_t tick);

/* ESP-Iris RPC handler entries (host tests and device glue).
 * `request` points to an esp_iris_rpc_request_t on device or a layout-identical
 * host struct (uint16 service_id, uint16 method_id, uint32 request_id, uint32
 * deadline_ms, const uint8_t *payload, size_t payload_size).
 * Return 0 when handled (including rejected payloads) and -1 for NULL
 * arguments. Response bytes are written only when capacity is sufficient. */
int av_voice_rpc_chunk_handler(const void *request, uint8_t *response,
                               size_t cap, size_t *out_size);
int av_voice_rpc_status_handler(const void *request, uint8_t *response,
                                size_t cap, size_t *out_size);
int av_voice_rpc_cmd_handler(const void *request, uint8_t *response,
                             size_t cap, size_t *out_size);

/* Host test hooks (also compiled on device; the runtime never calls them).
 * reset: software state only, keeps registered RPC handlers / allocated clip
 *        buffer; inject_button: forces the raw AI key level (true=pressed) and
 *        disables GPIO sampling; push_pcm: appends mono S16 samples while
 *        recording; push_pcm_stereo: interleaved L/R frames, left channel kept;
 *        set_audio_fail: simulates an unavailable capture device. */
void av_voice_test_reset(void);
void av_voice_test_inject_button(bool pressed);
void av_voice_test_push_pcm(const int16_t *mono, size_t n);
void av_voice_test_push_pcm_stereo(const int16_t *interleaved, size_t frames);
void av_voice_test_set_audio_fail(bool fail);

#ifdef __cplusplus
}
#endif
