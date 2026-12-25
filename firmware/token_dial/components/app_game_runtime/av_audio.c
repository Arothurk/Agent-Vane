// SPDX-License-Identifier: Apache-2.0
/* Token Dial v2.4 short synthesized UI chime.
 *
 * Device: a pull-based platform audio service (examples_audio) streams 24 kHz
 * mono S16 samples to the board ES8311 DAC via the Board Manager audio_dac
 * device. The worker is started on demand and stopped as soon as the tone and
 * a short silence tail have been pulled, so the codec is free for the voice
 * recorder's input stream between chimes. Host: silent no-ops. */
#include "av_audio.h"

#include <stdbool.h>
#include <stdint.h>

static bool s_available;

#if defined(ESP_PLATFORM)
#include <math.h>

#include "esp_log.h"
#include "platform_esp_audio.h"

static const char *TAG = "av_audio";

enum {
    AV_AUDIO_SAMPLE_RATE = 24000,
    AV_AUDIO_CHUNK_FRAMES = 240,
    AV_AUDIO_RELAY_FRAMES = 2304,  /* 96 ms */
    AV_AUDIO_SOFT_FRAMES = 2688,   /* 112 ms */
    AV_AUDIO_TAIL_FRAMES = 2880,   /* 120 ms silence tail to flush the DAC */
    AV_AUDIO_MIN_VOLUME = 20,
    AV_AUDIO_MAX_VOLUME = 100
};

static platform_esp_audio_service_t *s_service;
static bool s_active;
static bool s_stopping;
static volatile uint32_t s_emitted_frames;
static uint32_t s_tone_frames;
static uint8_t s_tone;
static uint8_t s_volume;
static bool s_failed_logged;

static void audio_render_chunk(int16_t *out, size_t frames)
{
    const uint32_t start = s_emitted_frames;
    const float inv_rate = 1.0f / (float)AV_AUDIO_SAMPLE_RATE;
    const float duration = (float)s_tone_frames * inv_rate;
    const float freq = (s_tone == 1u) ? 1046.5f : 1568.0f;
    const float attack = (s_tone == 1u) ? 0.008f : 0.002f;
    const float release = (s_tone == 1u) ? 0.050f : 0.030f;
    const float amp = 32767.0f * 0.35f * ((float)s_volume / 100.0f);
    const float two_pi = 6.28318530717958647692f;
    for (size_t i = 0; i < frames; ++i) {
        const uint32_t n = start + (uint32_t)i;
        int16_t sample = 0;
        if (n < s_tone_frames) {
            const float t = (float)n * inv_rate;
            float env = 1.0f;
            if (t < attack) {
                env = t / attack;
            } else if (t > duration - release) {
                env = (duration - t) / release;
                if (env < 0.0f) {
                    env = 0.0f;
                }
            }
            float wave = sinf(two_pi * freq * t);
            if (s_tone == 0u) {
                /* RELAY: slightly brighter two-harmonic chirp. */
                wave = 0.82f * wave + 0.18f * sinf(2.0f * two_pi * freq * t);
            }
            float v = amp * env * wave;
            if (v > 32767.0f) {
                v = 32767.0f;
            } else if (v < -32768.0f) {
                v = -32768.0f;
            }
            sample = (int16_t)v;
        }
        out[i] = sample;
    }
    s_emitted_frames = start + (uint32_t)frames;
}

static raylib_lite_result_t audio_pull(void *context, int16_t *out_frames,
                                      size_t frame_count)
{
    (void)context;
    if (!out_frames || frame_count == 0u) {
        return RAYLIB_LITE_INVALID_ARGUMENT;
    }
    audio_render_chunk(out_frames, frame_count);
    return RAYLIB_LITE_OK;
}

static void audio_log_failure(const char *what, raylib_lite_result_t result)
{
    if (!s_failed_logged) {
        s_failed_logged = true;
        ESP_LOGW(TAG, "%s failed (%d); sound disabled", what, (int)result);
    }
}

static bool audio_service_ensure(void)
{
    if (s_service) {
        return true;
    }
    raylib_lite_result_t r = platform_esp_audio_service_create(&s_service);
    if (r != RAYLIB_LITE_OK || !s_service) {
        s_service = NULL;
        audio_log_failure("service create", r);
        return false;
    }
    ESP_LOGI(TAG, "service=ready");
    return true;
}

static void audio_service_stop(void)
{
    if (!s_service) {
        s_active = false;
        s_stopping = false;
        return;
    }
    raylib_lite_result_t r = platform_esp_audio_service_stop(s_service, 100u);
    if (r == RAYLIB_LITE_OK) {
        s_active = false;
        s_stopping = false;
        ESP_LOGI(TAG, "tone=stopped");
    } else {
        s_stopping = true;
    }
}

void av_audio_init(void)
{
    s_available = false;
    s_service = NULL;
    s_active = false;
    s_stopping = false;
    s_emitted_frames = 0u;
    s_tone_frames = 0u;
    s_tone = 0u;
    s_volume = 35u;
    s_failed_logged = false;
    s_available = true;
}

void av_audio_shutdown(void)
{
    if (s_service) {
        if (s_active || s_stopping) {
            (void)platform_esp_audio_service_stop(s_service, 200u);
        }
        raylib_lite_result_t r = platform_esp_audio_service_destroy(s_service, 200u);
        if (r != RAYLIB_LITE_OK) {
            ESP_LOGW(TAG, "destroy failed (%d)", (int)r);
        }
    }
    s_service = NULL;
    s_active = false;
    s_stopping = false;
    s_emitted_frames = 0u;
    s_available = false;
}

bool av_audio_play(uint8_t tone, uint8_t volume_pct)
{
    if (!s_available || s_active || s_stopping) {
        return false;
    }
    if (!audio_service_ensure()) {
        return false;
    }
    if (volume_pct < (uint8_t)AV_AUDIO_MIN_VOLUME) {
        volume_pct = (uint8_t)AV_AUDIO_MIN_VOLUME;
    } else if (volume_pct > (uint8_t)AV_AUDIO_MAX_VOLUME) {
        volume_pct = (uint8_t)AV_AUDIO_MAX_VOLUME;
    }
    s_tone = (tone == 1u) ? 1u : 0u;
    s_volume = volume_pct;
    s_tone_frames = (s_tone == 1u) ? (uint32_t)AV_AUDIO_SOFT_FRAMES
                                   : (uint32_t)AV_AUDIO_RELAY_FRAMES;
    s_emitted_frames = 0u;
    s_stopping = false;
    raylib_lite_result_t r = platform_esp_audio_service_start(
        s_service, audio_pull, NULL);
    if (r != RAYLIB_LITE_OK) {
        audio_log_failure("service start", r);
        (void)platform_esp_audio_service_stop(s_service, 100u);
        s_active = false;
        return false;
    }
    s_active = true;
    ESP_LOGI(TAG, "tone=%s vol=%u frames=%u",
             s_tone == 0u ? "relay" : "soft", (unsigned)s_volume,
             (unsigned)s_tone_frames);
    return true;
}

void av_audio_tick(uint32_t tick)
{
    (void)tick;
    if (!s_available || !s_active) {
        return;
    }
    if (!s_stopping &&
        s_emitted_frames >= s_tone_frames + (uint32_t)AV_AUDIO_TAIL_FRAMES) {
        s_stopping = true;
    }
    if (s_stopping) {
        audio_service_stop();
    }
}

void av_audio_stop(void)
{
    if (!s_available) {
        return;
    }
    if (s_active || s_stopping) {
        s_stopping = true;
        audio_service_stop();
    }
}

bool av_audio_busy(void)
{
    return s_available && (s_active || s_stopping);
}

bool av_audio_available(void)
{
    return s_available;
}
#else
void av_audio_init(void)
{
    s_available = false;
}

void av_audio_shutdown(void)
{
    s_available = false;
}

void av_audio_tick(uint32_t tick)
{
    (void)tick;
}

bool av_audio_play(uint8_t tone, uint8_t volume_pct)
{
    (void)tone;
    (void)volume_pct;
    return false;
}

void av_audio_stop(void)
{
}

bool av_audio_busy(void)
{
    return false;
}

bool av_audio_available(void)
{
    return false;
}
#endif
