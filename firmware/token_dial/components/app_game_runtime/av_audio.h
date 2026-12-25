// SPDX-License-Identifier: Apache-2.0
/* Token Dial v2.4 short synthesized UI chime (ES8311 playback, pull worker).
 * Device builds use the selected Board audio backend through examples_audio;
 * host builds compile to silent no-ops. */
#pragma once

#include <stdbool.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Initialize/shutdown the audio state. Initialization is lazy: the ES8311
 * playback device is opened only when a tone is actually played. */
void av_audio_init(void);
void av_audio_shutdown(void);

/* Advance playback state once per 30 Hz UI tick; stops the worker and
 * releases the codec after the tone plus a short silence tail has played. */
void av_audio_tick(uint32_t tick);

/* Play one short synthesized tone.
 * tone: 0 = RELAY (brighter 1568 Hz), 1 = SOFT (gentle 1047 Hz).
 * volume_pct: 20..100 (scaled to a -9 dBFS peak ceiling at 100%).
 * Returns false on host builds, when a tone is already playing, or when the
 * board audio backend is unavailable. */
bool av_audio_play(uint8_t tone, uint8_t volume_pct);

/* Stop any active tone immediately; releases codec resources before voice
 * capture opens the ES8311 microphone path. */
void av_audio_stop(void);
bool av_audio_busy(void);
bool av_audio_available(void);

#ifdef __cplusplus
}
#endif
