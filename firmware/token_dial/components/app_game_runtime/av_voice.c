// SPDX-License-Identifier: Apache-2.0
/*
 * Token Dial v1.0 voice input (av_voice.h implementation).
 *
 * Device (ESP_PLATFORM):
 *   - AI key on GPIO7 (active low, input pull-up), polled at 30 Hz and
 *     debounced for 3 consecutive ticks (~100 ms). Hold >= 350 ms starts
 *     recording (16 kHz mono S16LE, 5 s / 160000 B max, PSRAM clip buffer);
 *     release freezes the clip and advances voice_seq; a short press emits
 *     AV_VOICE_EVT_TAP. Key events are ignored while clip_ready is set.
 *   - Microphone path: shared Board Manager I2C bus ("i2c_master") and
 *     I2S audio peripheral ("i2s_audio_in", falling back to "i2s_audio_out"
 *     or a locally created I2S0 STD channel) drive an ES8311 ADC through
 *     esp_codec_dev 2.x. Capture reads non-blocking I2S RX frames (timeout 0)
 *     and keeps the left channel of each 16-bit stereo frame.
 *   - ESP-Iris RPC service 0x2001 methods 7 (VOICE_CHUNK/AUD1), 8
 *     (VOICE_STATUS/AVS1) and 9 (VOICE_CMD) are registered in av_voice_init()
 *     and unregistered in av_voice_shutdown(), mirroring av_remote.c
 *     (busy-unregister retry semantics).
 *
 * Host (no ESP_PLATFORM):
 *   - No IDF/BSP/ESP-Iris headers or symbols. The same state machine, RPC
 *     handlers and overlay run with injected button/PCM test hooks; hardware
 *     audio paths are no-ops.
 *
 * Threading: RPC handlers run on the ESP-Iris task while av_voice_tick() and
 * av_voice_draw_ui() run on the UI loop. Clip metadata, host overlay state,
 * the pending-event queue and the strip bitmap use a short portMUX critical
 * section (no-op on host). The PCM buffer is only written by the UI loop
 * (tick capture or host injection) while recording, and only read by method 7
 * after clip_ready is set; hardware codec calls happen only on the UI loop.
 */
#include "av_voice.h"

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "av_draw.h"
#include "av_font.h"
#include "av_theme.h"
#include "av_motion.h"
#include "av_agent.h"
#include "av_audio.h"

#if defined(ESP_PLATFORM)
#include "sdkconfig.h"
#include "driver/gpio.h"
#include "driver/i2s_std.h"
#include "esp_board_periph.h"
#include "esp_codec_dev.h"
#include "esp_codec_dev_defaults.h"
#include "esp_err.h"
#include "esp_heap_caps.h"
#include "esp_iris.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#if defined(CONFIG_CODEC_ES8311_SUPPORT) && CONFIG_CODEC_ES8311_SUPPORT
#include "es8311_codec.h"
#endif
#endif

/* ------------------------------------------------------------------------- */
/* Constants                                                                 */
/* ------------------------------------------------------------------------- */
enum {
    VOICE_SAMPLE_RATE = 16000,
    VOICE_CLIP_MAX = (int)AV_VOICE_CLIP_MAX_BYTES,
    VOICE_CHUNK_MAX = (int)AV_VOICE_CHUNK_MAX_BYTES,
    VOICE_MAX_TICKS = 150,        /* 5 s at 30 Hz */
    VOICE_DEBOUNCE_TICKS = 3,     /* ~100 ms at 30 Hz */
    VOICE_LONG_PRESS_TICKS = 11,  /* >= 350 ms at 30 Hz */
    VOICE_EVT_QUEUE_CAP = 8,
    VOICE_HOST_STATE_MAX = 4,
    VOICE_STRIP_BYTES = (int)AV_VOICE_STRIP_MAX_BYTES,
    VOICE_SENT_OVERLAY_TICKS = 240,  /* 8 s at 30 Hz */
    VOICE_ERROR_OVERLAY_TICKS = 150 /* 5 s at 30 Hz */
};

#if defined(ESP_PLATFORM)
#define VOICE_TAG "av_voice"
#define VOICE_AI_BUTTON_GPIO GPIO_NUM_7
#define VOICE_ES8311_I2C_ADDR (0x19U << 1)
#define VOICE_I2S_PORT I2S_NUM_0
#define VOICE_I2S_MCLK GPIO_NUM_54
#define VOICE_I2S_BCLK GPIO_NUM_37
#define VOICE_I2S_WS GPIO_NUM_49
#define VOICE_I2S_DOUT GPIO_NUM_52
#define VOICE_I2S_DIN GPIO_NUM_40
#define VOICE_IN_GAIN_DB 24.0f
#endif

/* ------------------------------------------------------------------------- */
/* RPC request descriptor                                                    */
/* ------------------------------------------------------------------------- */
#if defined(ESP_PLATFORM)
typedef esp_iris_rpc_request_t voice_rpc_request_t;
#else
typedef struct {
    uint16_t service_id;
    uint16_t method_id;
    uint32_t request_id;
    uint32_t deadline_ms;
    const uint8_t *payload;
    size_t payload_size;
} voice_rpc_request_t;
#endif

/* ------------------------------------------------------------------------- */
/* Static state                                                              */
/* ------------------------------------------------------------------------- */
static uint8_t *s_clip_buf;
static uint32_t s_clip_len;
static uint32_t s_voice_seq;
static bool s_recording;
static bool s_clip_ready;
static bool s_audio_error;
static bool s_rec_started_pending; /* first tick after start does not count */
static uint16_t s_rec_ticks;
static uint8_t s_level; /* 0..100 smoothed input amplitude */

static uint8_t s_host_state; /* 0 idle, 1 transcribing, 2 sending, 3 sent, 4 error */
static uint16_t s_host_state_ticks; /* auto-dismiss timer for SENT/ERROR overlays */
static bool s_has_strip;
static uint16_t s_strip_w;
static uint16_t s_strip_h;
static uint8_t s_strip[VOICE_STRIP_BYTES];
static uint8_t s_strip_draw[VOICE_STRIP_BYTES]; /* UI-loop snapshot */

static uint8_t s_evt_q[VOICE_EVT_QUEUE_CAP];
static uint8_t s_evt_head;
static uint8_t s_evt_tail;
static uint8_t s_evt_count;

/* Debounced AI key state (UI loop / host test thread only). */
static bool s_btn_override;
static bool s_btn_override_pressed;
static bool s_btn_stable;
static uint8_t s_btn_debounce;
static uint16_t s_press_ticks;
static bool s_press_long;
static bool s_press_ignored;
static bool s_btn_wake_only;

static bool s_test_audio_fail;

#if defined(ESP_PLATFORM)
static portMUX_TYPE s_lock = portMUX_INITIALIZER_UNLOCKED;
#define VOICE_LOCK()   do { taskENTER_CRITICAL(&s_lock); } while (0)
#define VOICE_UNLOCK() do { taskEXIT_CRITICAL(&s_lock); } while (0)

static i2s_chan_handle_t s_i2s_rx;
static i2s_chan_handle_t s_i2s_tx;
static bool s_i2s_ref_in;
static bool s_i2s_ref_out;
static bool s_i2s_own;
static bool s_i2c_ref;
static const audio_codec_ctrl_if_t *s_ctrl_if;
static const audio_codec_gpio_if_t *s_gpio_if;
static const audio_codec_data_if_t *s_data_if;
static const audio_codec_if_t *s_codec_if;
static esp_codec_dev_handle_t s_codec_dev;
static bool s_audio_objects_ready;
static bool s_stream_open;
static bool s_audio_session_active;
static bool s_audio_init_tried;
static bool s_audio_init_ok;
static bool s_audio_fail_logged;
static bool s_registered[3];
static const uint16_t s_methods[3] = {
    AV_VOICE_METHOD_CHUNK,
    AV_VOICE_METHOD_STATUS,
    AV_VOICE_METHOD_CMD
};
#else
#define VOICE_LOCK()   ((void)0)
#define VOICE_UNLOCK() ((void)0)
static uint8_t s_host_clip[AV_VOICE_CLIP_MAX_BYTES];
#endif

/* ------------------------------------------------------------------------- */
/* State helpers (VOICE_LOCK held unless noted)                              */
/* ------------------------------------------------------------------------- */
static void voice_queue_event_locked(av_voice_event_t evt)
{
    if (evt == AV_VOICE_EVT_NONE) {
        return;
    }
    if (s_evt_count >= VOICE_EVT_QUEUE_CAP) {
        s_evt_head = (uint8_t)((s_evt_head + 1u) % VOICE_EVT_QUEUE_CAP);
        s_evt_count--;
    }
    s_evt_q[s_evt_tail] = (uint8_t)evt;
    s_evt_tail = (uint8_t)((s_evt_tail + 1u) % VOICE_EVT_QUEUE_CAP);
    s_evt_count++;
}

static av_voice_event_t voice_pop_event_locked(void)
{
    if (s_evt_count == 0u) {
        return AV_VOICE_EVT_NONE;
    }
    av_voice_event_t evt = (av_voice_event_t)s_evt_q[s_evt_head];
    s_evt_head = (uint8_t)((s_evt_head + 1u) % VOICE_EVT_QUEUE_CAP);
    s_evt_count--;
    return evt;
}

static void voice_clear_host_overlay_locked(void)
{
    s_host_state = 0u;
    s_host_state_ticks = 0u;
    s_has_strip = false;
    s_strip_w = 0u;
    s_strip_h = 0u;
}

static void voice_start_recording_locked(void)
{
    s_recording = true;
    s_clip_ready = false;
    s_clip_len = 0u;
    s_rec_ticks = 0u;
    s_rec_started_pending = true;
    s_level = 0u;
    s_audio_error = false;
    voice_clear_host_overlay_locked();
    voice_queue_event_locked(AV_VOICE_EVT_RECORD_START);
}

static void voice_freeze_clip_locked(void)
{
    s_recording = false;
    s_clip_ready = true;
    s_voice_seq++;
    s_rec_ticks = 0u;
    s_rec_started_pending = false;
    voice_queue_event_locked(AV_VOICE_EVT_RECORD_STOP);
}

static void voice_cancel_recording_locked(void)
{
    s_recording = false;
    s_clip_ready = false;
    s_clip_len = 0u;
    s_rec_ticks = 0u;
    s_rec_started_pending = false;
    s_level = 0u;
    voice_queue_event_locked(AV_VOICE_EVT_CANCEL);
}

/* Append mono S16LE samples to the clip buffer; returns samples appended. */
static size_t voice_append_mono_locked(const int16_t *samples, size_t n)
{
    if (!s_recording || s_clip_ready || s_clip_buf == NULL || samples == NULL) {
        return 0u;
    }
    uint32_t space = (uint32_t)VOICE_CLIP_MAX - s_clip_len;
    size_t max_samples = (size_t)(space / 2u);
    if (n > max_samples) {
        n = max_samples;
    }
    uint32_t peak = 0u;
    for (size_t i = 0; i < n; ++i) {
        uint16_t u = (uint16_t)samples[i];
        s_clip_buf[s_clip_len++] = (uint8_t)(u & 0xFFu);
        s_clip_buf[s_clip_len++] = (uint8_t)(u >> 8);
        int32_t a = (samples[i] < 0) ? -(int32_t)samples[i] : (int32_t)samples[i];
        if (a > 32767) {
            a = 32767;
        }
        if ((uint32_t)a > peak) {
            peak = (uint32_t)a;
        }
    }
    if (n > 0u) {
        uint32_t amp = (peak * 400u) / 32768u;
        if (amp > 100u) {
            amp = 100u;
        }
        if (amp > s_level) {
            s_level = (uint8_t)amp;
        } else {
            s_level = (uint8_t)(((unsigned)s_level * 3u + amp) / 4u);
        }
    }
    return n;
}

/* ------------------------------------------------------------------------- */
/* Device audio (ES8311 ADC via esp_codec_dev 2.x + non-blocking I2S RX)     */
/* ------------------------------------------------------------------------- */
#if defined(ESP_PLATFORM)
static bool voice_device_ensure_buffer(void)
{
    if (s_clip_buf != NULL) {
        return true;
    }
    s_clip_buf = (uint8_t *)heap_caps_malloc(AV_VOICE_CLIP_MAX_BYTES,
                                             MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
    if (s_clip_buf == NULL) {
        if (!s_audio_fail_logged) {
            ESP_LOGW(VOICE_TAG, "clip PSRAM allocation failed (%u bytes)",
                     (unsigned)AV_VOICE_CLIP_MAX_BYTES);
            s_audio_fail_logged = true;
        }
        return false;
    }
    return true;
}

static void voice_device_audio_release_objects(void)
{
    if (s_stream_open && s_codec_dev != NULL) {
        (void)esp_codec_dev_close(s_codec_dev);
        s_stream_open = false;
    }
    if (s_codec_dev != NULL) {
        esp_codec_dev_delete(s_codec_dev);
        s_codec_dev = NULL;
    }
    if (s_codec_if != NULL) {
        (void)audio_codec_delete_codec_if(s_codec_if);
        s_codec_if = NULL;
    }
    if (s_ctrl_if != NULL) {
        (void)audio_codec_delete_ctrl_if(s_ctrl_if);
        s_ctrl_if = NULL;
    }
    if (s_gpio_if != NULL) {
        (void)audio_codec_delete_gpio_if(s_gpio_if);
        s_gpio_if = NULL;
    }
    if (s_data_if != NULL) {
        (void)audio_codec_delete_data_if(s_data_if);
        s_data_if = NULL;
    }
    if (s_i2s_own) {
        if (s_i2s_rx != NULL) {
            (void)i2s_channel_disable(s_i2s_rx);
            (void)i2s_del_channel(s_i2s_rx);
        }
        if (s_i2s_tx != NULL) {
            (void)i2s_channel_disable(s_i2s_tx);
            (void)i2s_del_channel(s_i2s_tx);
        }
        s_i2s_own = false;
    }
    if (s_i2s_ref_in) {
        (void)esp_board_periph_unref_handle("i2s_audio_in");
        s_i2s_ref_in = false;
    }
    if (s_i2s_ref_out) {
        (void)esp_board_periph_unref_handle("i2s_audio_out");
        s_i2s_ref_out = false;
    }
    if (s_i2c_ref) {
        (void)esp_board_periph_unref_handle("i2c_master");
        s_i2c_ref = false;
    }
    s_i2s_rx = NULL;
    s_i2s_tx = NULL;
    s_audio_objects_ready = false;
}

static i2s_std_config_t voice_i2s_default_config(void)
{
    i2s_std_config_t std_cfg = {
        .clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(VOICE_SAMPLE_RATE),
        .slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_16BIT,
                                                        I2S_SLOT_MODE_STEREO),
        .gpio_cfg = {
            .mclk = VOICE_I2S_MCLK,
            .bclk = VOICE_I2S_BCLK,
            .ws = VOICE_I2S_WS,
            .dout = VOICE_I2S_DOUT,
            .din = VOICE_I2S_DIN,
            .invert_flags = { 0 },
        },
    };
    std_cfg.clk_cfg.mclk_multiple = I2S_MCLK_MULTIPLE_256;
    return std_cfg;
}

static bool voice_device_audio_objects_init(void)
{
    if (s_audio_objects_ready) {
        return true;
    }

    void *bus = NULL;
    esp_err_t err = esp_board_periph_ref_handle("i2c_master", &bus);
    if (err != ESP_OK || bus == NULL) {
        ESP_LOGW(VOICE_TAG, "i2c_master unavailable: %s", esp_err_to_name(err));
        return false;
    }
    s_i2c_ref = true;

    audio_codec_i2c_cfg_t i2c_cfg = {
        .addr = (uint8_t)VOICE_ES8311_I2C_ADDR,
        .bus_handle = bus,
        .clock_speed_hz = 400000u,
    };
    s_ctrl_if = audio_codec_new_i2c_ctrl(&i2c_cfg);
    if (s_ctrl_if == NULL) {
        ESP_LOGW(VOICE_TAG, "ES8311 I2C control interface failed");
        goto fail;
    }
    s_gpio_if = audio_codec_new_gpio();

    /* Use the Board Manager I2S RX channel (16 kHz stereo S16) so the
     * firmware never creates a second owner for I2S_NUM_0. */
    i2s_chan_handle_t rx = NULL;
    i2s_chan_handle_t tx = NULL;
    i2s_chan_info_t info;
    memset(&info, 0, sizeof(info));
    if (esp_board_periph_ref_handle("i2s_audio_in", (void **)&rx) == ESP_OK &&
            rx != NULL) {
        s_i2s_ref_in = true;
        if (i2s_channel_get_info(rx, &info) == ESP_OK) {
            tx = info.pair_chan;
        }
    } else if (esp_board_periph_ref_handle("i2s_audio_out", (void **)&tx) == ESP_OK &&
               tx != NULL) {
        s_i2s_ref_out = true;
        memset(&info, 0, sizeof(info));
        if (i2s_channel_get_info(tx, &info) == ESP_OK) {
            rx = info.pair_chan;
        }
    } else {
        i2s_chan_config_t chan_cfg = I2S_CHANNEL_DEFAULT_CONFIG(VOICE_I2S_PORT, I2S_ROLE_MASTER);
        chan_cfg.auto_clear = true;
        if (i2s_new_channel(&chan_cfg, &tx, &rx) != ESP_OK) {
            ESP_LOGW(VOICE_TAG, "I2S channel creation failed");
            goto fail;
        }
        s_i2s_own = true;
        i2s_std_config_t std_cfg = voice_i2s_default_config();
        if (i2s_channel_init_std_mode(rx, &std_cfg) != ESP_OK ||
                i2s_channel_init_std_mode(tx, &std_cfg) != ESP_OK) {
            ESP_LOGW(VOICE_TAG, "I2S STD init failed");
            goto fail;
        }
    }
    if (rx == NULL) {
        ESP_LOGW(VOICE_TAG, "I2S RX handle unavailable");
        goto fail;
    }
    /* A TX-only Board Manager peripheral exposes its paired RX handle in an
     * unconfigured state; initialize it so esp_codec_dev can enable RX. */
    memset(&info, 0, sizeof(info));
    if (i2s_channel_get_info(rx, &info) == ESP_OK && info.mode == I2S_COMM_MODE_NONE) {
        i2s_std_config_t std_cfg = voice_i2s_default_config();
        if (i2s_channel_init_std_mode(rx, &std_cfg) != ESP_OK) {
            ESP_LOGW(VOICE_TAG, "I2S RX STD init failed");
            goto fail;
        }
    }
    if (tx != NULL) {
        memset(&info, 0, sizeof(info));
        if (i2s_channel_get_info(tx, &info) == ESP_OK && info.mode == I2S_COMM_MODE_NONE) {
            i2s_std_config_t std_cfg = voice_i2s_default_config();
            (void)i2s_channel_init_std_mode(tx, &std_cfg);
        }
    }
    s_i2s_rx = rx;
    s_i2s_tx = tx;

    audio_codec_i2s_cfg_t i2s_cfg = {
        .port = (uint8_t)VOICE_I2S_PORT,
        .rx_handle = rx,
        .tx_handle = tx,
        .clk_src = 0,
    };
    s_data_if = audio_codec_new_i2s_data(&i2s_cfg);
    if (s_data_if == NULL) {
        ESP_LOGW(VOICE_TAG, "I2S data interface failed");
        goto fail;
    }

#if defined(CONFIG_CODEC_ES8311_SUPPORT) && CONFIG_CODEC_ES8311_SUPPORT
    es8311_codec_cfg_t codec_cfg;
    memset(&codec_cfg, 0, sizeof(codec_cfg));
    codec_cfg.ctrl_if = s_ctrl_if;
    codec_cfg.gpio_if = s_gpio_if;
#if defined(ESP_CODEC_DEV_MAX_BUS_SLOT)
    /* esp_codec_dev 2.x (Board Manager 0.7.x dependency). */
    codec_cfg.sys_cfg.is_master = false;
    codec_cfg.sys_cfg.no_mclk = false;
    codec_cfg.adc_cfg.digital_mic = false;
    codec_cfg.adc_cfg.label = NULL;
    codec_cfg.dac_cfg.ref_enable = false;
    codec_cfg.dac_cfg.ref_dac_ch = -1;
    codec_cfg.dac_cfg.real_adc_data_ch = -1;
    codec_cfg.dac_cfg.headphone = AUDIO_HW_HEADPHONE_AUTO;
    codec_cfg.pa_cfg.pa_pin = -1;
    codec_cfg.pa_cfg.pa_active_low = false;
    codec_cfg.pa_cfg.hw_gain.pa_voltage = 5.0f;
    codec_cfg.pa_cfg.hw_gain.codec_dac_voltage = 3.3f;
    codec_cfg.pa_cfg.hw_gain.pa_gain = 0.0f;
#else
    /* esp_codec_dev 1.6.x (BSP audio.c fields). */
    codec_cfg.codec_mode = ESP_CODEC_DEV_WORK_MODE_ADC;
    codec_cfg.pa_pin = GPIO_NUM_NC;
    codec_cfg.master_mode = false;
    codec_cfg.use_mclk = true;
    codec_cfg.digital_mic = false;
    codec_cfg.hw_gain.pa_voltage = 5.0f;
    codec_cfg.hw_gain.codec_dac_voltage = 3.3f;
    codec_cfg.no_dac_ref = true;
#endif
    s_codec_if = es8311_codec_new(&codec_cfg);
    if (s_codec_if == NULL) {
        ESP_LOGW(VOICE_TAG, "ES8311 codec interface failed");
        goto fail;
    }
#else
    ESP_LOGW(VOICE_TAG, "ES8311 codec support not enabled");
    goto fail;
#endif

    esp_codec_dev_cfg_t dev_cfg = {
        .dev_type = ESP_CODEC_DEV_TYPE_IN,
        .codec_if = s_codec_if,
        .data_if = s_data_if,
    };
    s_codec_dev = esp_codec_dev_new(&dev_cfg);
    if (s_codec_dev == NULL) {
        ESP_LOGW(VOICE_TAG, "esp_codec_dev_new failed");
        goto fail;
    }
    s_audio_objects_ready = true;
    return true;

fail:
    voice_device_audio_release_objects();
    return false;
}

static bool voice_device_stream_open(void)
{
    /* The chime worker and the voice capture path both own the ES8311/I2S
     * codec; release the short chime playback before opening the microphone
     * stream so the two codec clients never overlap. */
    av_audio_stop();
    if (!voice_device_audio_objects_init()) {
        return false;
    }
    if (s_stream_open) {
        return true;
    }
    esp_codec_dev_sample_info_t fs;
    memset(&fs, 0, sizeof(fs));
    fs.bits_per_sample = 16;
    fs.channel = 2;
    fs.channel_mask = 0x3;
    fs.sample_rate = VOICE_SAMPLE_RATE;
    fs.mclk_multiple = 256;
    int ret = esp_codec_dev_open(s_codec_dev, &fs);
    if (ret != ESP_CODEC_DEV_OK) {
        if (!s_audio_fail_logged) {
            ESP_LOGW(VOICE_TAG, "ES8311 open failed: 0x%x", (unsigned)ret);
            s_audio_fail_logged = true;
        }
        return false;
    }
    /* v2.0: the ES8311 driver defaults to 0 dB mic gain, which left real
     * speech near -57 dBFS. +24 dB brings normal speech into a usable range
     * without the hard clipping seen at +30 dB on loud transients; a codec
     * that rejects the setting still records at its default gain. */
    int gain_ret = esp_codec_dev_set_in_gain(s_codec_dev, VOICE_IN_GAIN_DB);
    if (gain_ret != ESP_CODEC_DEV_OK && !s_audio_fail_logged) {
        ESP_LOGW(VOICE_TAG, "ES8311 input gain not applied: 0x%x",
                 (unsigned)gain_ret);
    }
    s_stream_open = true;
    return true;
}

static void voice_device_stream_close(void)
{
    if (!s_stream_open || s_codec_dev == NULL) {
        return;
    }
    int ret = esp_codec_dev_close(s_codec_dev);
    if (ret != ESP_CODEC_DEV_OK) {
        ESP_LOGW(VOICE_TAG, "ES8311 close failed: 0x%x", (unsigned)ret);
    }
    s_stream_open = false;
}

/* Drain up to 16 non-blocking I2S chunks per tick (256 B each = 64 stereo
 * frames; left channel becomes mono S16). */
static void voice_device_capture_tick(void)
{
    uint8_t raw[256];
    int16_t mono[64];
    for (int iter = 0; iter < 16; ++iter) {
        if (s_i2s_rx == NULL || !s_stream_open) {
            break;
        }
        size_t got = 0u;
        esp_err_t err = i2s_channel_read(s_i2s_rx, raw, sizeof(raw), &got, 0);
        if (err != ESP_OK || got < 4u) {
            break;
        }
        size_t frames = got / 4u;
        if (frames > 64u) {
            frames = 64u;
        }
        for (size_t i = 0; i < frames; ++i) {
            const uint8_t *p = raw + i * 4u;
            mono[i] = (int16_t)((uint16_t)p[0] | ((uint16_t)p[1] << 8));
        }
        bool keep = false;
        VOICE_LOCK();
        if (s_recording && !s_clip_ready && s_clip_buf != NULL) {
            (void)voice_append_mono_locked(mono, frames);
            if (s_clip_len >= (uint32_t)VOICE_CLIP_MAX) {
                voice_freeze_clip_locked();
            } else {
                keep = true;
            }
        }
        VOICE_UNLOCK();
        if (!keep) {
            break;
        }
    }
}

static void voice_audio_sync(bool recording)
{
    if (recording) {
        if (!s_audio_session_active) {
            s_audio_session_active = true;
            s_audio_init_tried = false;
            s_audio_init_ok = false;
            s_audio_fail_logged = false;
        }
        if (s_test_audio_fail) {
            VOICE_LOCK();
            s_audio_error = true;
            VOICE_UNLOCK();
            return;
        }
        if (!s_audio_init_tried) {
            s_audio_init_tried = true;
            s_audio_init_ok = false;
            if (voice_device_ensure_buffer()) {
                s_audio_init_ok = voice_device_stream_open();
            }
        }
        if (s_audio_init_ok) {
            voice_device_capture_tick();
        } else {
            VOICE_LOCK();
            s_audio_error = true;
            VOICE_UNLOCK();
        }
    } else {
        s_audio_session_active = false;
        voice_device_stream_close();
    }
}

static void voice_audio_shutdown(void)
{
    voice_device_stream_close();
    voice_device_audio_release_objects();
    if (s_clip_buf != NULL) {
        heap_caps_free(s_clip_buf);
        s_clip_buf = NULL;
    }
}
#else
static void voice_audio_sync(bool recording)
{
    if (recording && s_test_audio_fail) {
        VOICE_LOCK();
        s_audio_error = true;
        VOICE_UNLOCK();
    }
}
#endif

/* ------------------------------------------------------------------------- */
/* Button state machine                                                      */
/* ------------------------------------------------------------------------- */
static bool voice_button_raw_pressed(void)
{
    if (s_btn_override) {
        return s_btn_override_pressed;
    }
#if defined(ESP_PLATFORM)
    return gpio_get_level(VOICE_AI_BUTTON_GPIO) == 0;
#else
    return false;
#endif
}

static void voice_button_tick(void)
{
    bool raw = voice_button_raw_pressed();
    bool pressed_edge = false;
    bool released_edge = false;

    if (raw == s_btn_stable) {
        s_btn_debounce = 0u;
    } else {
        if (s_btn_debounce < VOICE_DEBOUNCE_TICKS) {
            s_btn_debounce++;
        }
        if (s_btn_debounce >= VOICE_DEBOUNCE_TICKS) {
            s_btn_debounce = 0u;
            s_btn_stable = raw;
            if (raw) {
                pressed_edge = true;
            } else {
                released_edge = true;
            }
        }
    }

    if (pressed_edge) {
        s_press_ticks = (uint16_t)VOICE_DEBOUNCE_TICKS;
        if (s_btn_wake_only) {
            /* Wake/skip press: consume the whole press at the edge, never
             * start recording or queue anything on release. */
            s_press_long = true;
            s_press_ignored = true;
            if (!s_clip_ready) {
                VOICE_LOCK();
                voice_queue_event_locked(AV_VOICE_EVT_TAP);
                VOICE_UNLOCK();
            }
        } else {
            s_press_long = false;
            VOICE_LOCK();
            s_press_ignored = s_clip_ready;
            VOICE_UNLOCK();
        }
    } else if (s_btn_stable && raw) {
        if (s_press_ticks < 0xFFFFu) {
            s_press_ticks++;
        }
    }

    if (s_btn_stable && raw && !s_press_long &&
            s_press_ticks >= (uint16_t)VOICE_LONG_PRESS_TICKS) {
        s_press_long = true;
        VOICE_LOCK();
        if (!s_press_ignored && !s_recording && !s_clip_ready) {
            voice_start_recording_locked();
        }
        VOICE_UNLOCK();
    }

    if (released_edge) {
        VOICE_LOCK();
        if (s_recording) {
            voice_freeze_clip_locked();
        } else if (!s_press_ignored && !s_press_long &&
                   s_press_ticks < (uint16_t)VOICE_LONG_PRESS_TICKS &&
                   !s_clip_ready) {
            voice_queue_event_locked(AV_VOICE_EVT_TAP);
        }
        VOICE_UNLOCK();
        s_press_long = false;
        s_press_ignored = false;
        s_press_ticks = 0u;
    }
}

/* ------------------------------------------------------------------------- */
/* Public tick / getters                                                     */
/* ------------------------------------------------------------------------- */
void av_voice_set_button_wake_only(bool wake_only)
{
    s_btn_wake_only = wake_only;
}

av_voice_event_t av_voice_tick(void)
{
    voice_button_tick();

    bool recording = false;
    VOICE_LOCK();
    recording = s_recording && !s_clip_ready;
    if (recording) {
        if (s_rec_started_pending) {
            s_rec_started_pending = false;
        } else if (s_rec_ticks < 0xFFFFu) {
            s_rec_ticks++;
        }
        if (s_rec_ticks >= (uint16_t)VOICE_MAX_TICKS ||
                s_clip_len >= (uint32_t)VOICE_CLIP_MAX) {
            voice_freeze_clip_locked();
            recording = false;
        }
    }
    VOICE_UNLOCK();

    voice_audio_sync(recording);
#if defined(ESP_PLATFORM)
    if (recording) {
        VOICE_LOCK();
        bool still = s_recording && !s_clip_ready;
        VOICE_UNLOCK();
        if (!still) {
            voice_device_stream_close();
        }
    }
#endif

    VOICE_LOCK();
    if (s_recording && s_level > 0u) {
        s_level = (uint8_t)(s_level > 2u ? s_level - 2u : 0u);
    }
    if (s_host_state == 3u || s_host_state == 4u) {
        uint16_t limit = (s_host_state == 3u)
                             ? (uint16_t)VOICE_SENT_OVERLAY_TICKS
                             : (uint16_t)VOICE_ERROR_OVERLAY_TICKS;
        if (s_host_state_ticks < 0xFFFFu) {
            s_host_state_ticks++;
        }
        if (s_host_state_ticks >= limit) {
            voice_clear_host_overlay_locked();
        }
    } else {
        s_host_state_ticks = 0u;
    }
    av_voice_event_t evt = voice_pop_event_locked();
    VOICE_UNLOCK();
    return evt;
}

bool av_voice_recording(void)
{
    VOICE_LOCK();
    bool v = s_recording;
    VOICE_UNLOCK();
    return v;
}

bool av_voice_clip_ready(void)
{
    VOICE_LOCK();
    bool v = s_clip_ready;
    VOICE_UNLOCK();
    return v;
}

uint32_t av_voice_clip_len(void)
{
    VOICE_LOCK();
    uint32_t v = s_clip_len;
    VOICE_UNLOCK();
    return v;
}

uint32_t av_voice_voice_seq(void)
{
    VOICE_LOCK();
    uint32_t v = s_voice_seq;
    VOICE_UNLOCK();
    return v;
}

/* ------------------------------------------------------------------------- */
/* RPC handlers (methods 7/8/9)                                              */
/* ------------------------------------------------------------------------- */
int av_voice_rpc_chunk_handler(const void *request, uint8_t *response,
                               size_t cap, size_t *out_size)
{
    if (out_size == NULL) {
        return -1;
    }
    *out_size = 0u;
    if (request == NULL) {
        return -1;
    }
    const voice_rpc_request_t *req = (const voice_rpc_request_t *)request;

    bool req_ok = true;
    uint32_t offset = 0u;
    if (req->payload_size == 0u) {
        offset = 0u;
    } else if (req->payload_size == 4u && req->payload != NULL) {
        offset = (uint32_t)req->payload[0] |
                 ((uint32_t)req->payload[1] << 8) |
                 ((uint32_t)req->payload[2] << 16) |
                 ((uint32_t)req->payload[3] << 24);
    } else {
        req_ok = false;
    }

    uint8_t status = 1u;
    uint32_t chunk = 0u;
    const uint8_t *src = NULL;
    if (req_ok) {
        VOICE_LOCK();
        bool ready = s_clip_ready;
        bool err = s_audio_error;
        uint32_t len = s_clip_len;
        if (!ready) {
            status = err ? 2u : 1u;
        } else if (offset > len) {
            status = 1u;
        } else {
            status = 0u;
            uint32_t avail = len - offset;
            chunk = avail > (uint32_t)VOICE_CHUNK_MAX ? (uint32_t)VOICE_CHUNK_MAX : avail;
            if (chunk > 0u && s_clip_buf != NULL) {
                src = s_clip_buf + offset;
            } else {
                chunk = 0u;
            }
        }
        VOICE_UNLOCK();
    }

    if (response == NULL || cap < AV_VOICE_AUD1_HEADER_SIZE) {
        return 0;
    }
    uint16_t n = (status == 0u) ? (uint16_t)chunk : 0u;
    size_t room = cap - AV_VOICE_AUD1_HEADER_SIZE;
    if ((size_t)n > room) {
        n = (uint16_t)room;
    }
    response[0] = 'A';
    response[1] = 'U';
    response[2] = 'D';
    response[3] = '1';
    response[4] = 1u;
    response[5] = status;
    response[6] = (uint8_t)(n & 0xFFu);
    response[7] = (uint8_t)(n >> 8);
    if (n > 0u && src != NULL) {
        memcpy(response + AV_VOICE_AUD1_HEADER_SIZE, src, n);
    }
    *out_size = AV_VOICE_AUD1_HEADER_SIZE + (size_t)n;
    return 0;
}

int av_voice_rpc_status_handler(const void *request, uint8_t *response,
                                size_t cap, size_t *out_size)
{
    if (out_size == NULL) {
        return -1;
    }
    *out_size = 0u;
    if (request == NULL) {
        return -1;
    }
    const voice_rpc_request_t *req = (const voice_rpc_request_t *)request;

    bool ok = false;
    const uint8_t *p = req->payload;
    size_t len = req->payload_size;
    if (p != NULL && len >= AV_VOICE_AVS1_HEADER_SIZE &&
            len <= AV_VOICE_AVS1_MAX_BYTES &&
            p[0] == 'A' && p[1] == 'V' && p[2] == 'S' && p[3] == '1' &&
            p[4] == 1u && p[5] <= (uint8_t)VOICE_HOST_STATE_MAX && p[7] == 0u &&
            (p[6] & (uint8_t)~0x01u) == 0u) {
        uint8_t state = p[5];
        bool has_strip = (p[6] & 0x01u) != 0u;
        uint16_t w = (uint16_t)((uint16_t)p[8] | ((uint16_t)p[9] << 8));
        uint16_t h = (uint16_t)((uint16_t)p[10] | ((uint16_t)p[11] << 8));
        bool valid = false;
        if (has_strip) {
            if (w >= 1u && w <= (uint16_t)AV_VOICE_STRIP_MAX_W &&
                    h >= 1u && h <= (uint16_t)AV_VOICE_STRIP_MAX_H) {
                size_t bytes = ((size_t)w + 7u) / 8u * (size_t)h;
                if (len == (size_t)AV_VOICE_AVS1_HEADER_SIZE + bytes) {
                    VOICE_LOCK();
                    s_host_state = state;
                    s_host_state_ticks = 0u;
                    s_has_strip = true;
                    s_strip_w = w;
                    s_strip_h = h;
                    memcpy(s_strip, p + AV_VOICE_AVS1_HEADER_SIZE, bytes);
                    if (state == 0u || state == 1u) {
                        s_recording = false;
                        s_clip_ready = false;
                        s_clip_len = 0u;
                        s_rec_ticks = 0u;
                        s_rec_started_pending = false;
                        s_level = 0u;
                    }
                    if (state == 0u) {
                        voice_clear_host_overlay_locked();
                    }
                    VOICE_UNLOCK();
                    valid = true;
                }
            }
        } else if (w == 0u && h == 0u &&
                   len == (size_t)AV_VOICE_AVS1_HEADER_SIZE) {
            VOICE_LOCK();
            s_host_state = state;
            s_host_state_ticks = 0u;
            s_has_strip = false;
            s_strip_w = 0u;
            s_strip_h = 0u;
            if (state == 0u || state == 1u) {
                s_recording = false;
                s_clip_ready = false;
                s_clip_len = 0u;
                s_rec_ticks = 0u;
                s_rec_started_pending = false;
                s_level = 0u;
            }
            if (state == 0u) {
                voice_clear_host_overlay_locked();
            }
            VOICE_UNLOCK();
            valid = true;
        }
        ok = valid;
    }

    if (response != NULL && cap >= 1u) {
        response[0] = ok ? (uint8_t)AV_VOICE_RPC_OK : (uint8_t)AV_VOICE_RPC_REJECTED;
        *out_size = 1u;
    }
    return 0;
}

int av_voice_rpc_cmd_handler(const void *request, uint8_t *response,
                             size_t cap, size_t *out_size)
{
    if (out_size == NULL) {
        return -1;
    }
    *out_size = 0u;
    if (request == NULL) {
        return -1;
    }
    const voice_rpc_request_t *req = (const voice_rpc_request_t *)request;

    bool ok = false;
    if (req->payload != NULL && req->payload_size == 2u &&
            req->payload[1] == 0u) {
        uint8_t cmd = req->payload[0];
        VOICE_LOCK();
        switch (cmd) {
        case 1u: /* start recording */
            if (!s_recording && !s_clip_ready) {
                voice_start_recording_locked();
                ok = true;
            }
            break;
        case 2u: /* stop recording -> freeze clip */
            if (s_recording) {
                voice_freeze_clip_locked();
                ok = true;
            }
            break;
        case 3u: /* cancel */
            voice_cancel_recording_locked();
            ok = true;
            break;
        case 4u: /* inject short tap */
            voice_queue_event_locked(AV_VOICE_EVT_TAP);
            ok = true;
            break;
        default:
            break;
        }
        VOICE_UNLOCK();
    }

    if (response != NULL && cap >= 1u) {
        response[0] = ok ? (uint8_t)AV_VOICE_RPC_OK : (uint8_t)AV_VOICE_RPC_REJECTED;
        *out_size = 1u;
    }
    return 0;
}

/* ------------------------------------------------------------------------- */
/* Overlay card                                                              */
/* ------------------------------------------------------------------------- */
enum {
    VOICE_UI_X = 28, VOICE_UI_W = 424, VOICE_UI_R = 12,
    VOICE_UI_Y = 400, VOICE_UI_H = 58, VOICE_UI_CY = 417,
    VOICE_UI_SENT_Y = 378, VOICE_UI_SENT_H = 80, VOICE_UI_SENT_CY = 393,
    VOICE_UI_DOT_X = 48,
    VOICE_UI_TEXT_X = 62, VOICE_UI_TEXT_Y = 409, VOICE_UI_SENT_TEXT_Y = 385,
    VOICE_UI_RIGHT = 436,
    VOICE_UI_ROW2_Y = 431, VOICE_UI_SENT_ROW2_Y = 409,
    VOICE_UI_TO_X = 62, VOICE_UI_TITLE_X = 110
};

static unsigned voice_breath_alpha(uint32_t tick, bool reduce_motion)
{
    if (reduce_motion) {
        return 255u;
    }
    /* v2.5: shared 2 s smooth breath (140..255) with the other LIVE dots. */
    return (unsigned)av_motion_breath_span(tick, 140u, 255u);
}

static void voice_ui_dot(Color base, uint32_t tick, bool reduce_motion, int cy)
{
    Color c = base;
    c.a = (unsigned char)voice_breath_alpha(tick, reduce_motion);
    Color glow = { c.r, c.g, c.b, (unsigned char)(c.a / 3u) };
    av_draw_circle_glow((float)VOICE_UI_DOT_X, (float)cy, 4.5f, 9.0f, glow);
    av_draw_disc((float)VOICE_UI_DOT_X, (float)cy, 4.5f, c);
}

static void voice_ui_level_bars(int level, Color accent)
{
    static const uint8_t bar_pct[8] = { 35, 60, 100, 75, 50, 85, 65, 40 };
    const int bar_w = 5, gap = 4;
    const int x0 = VOICE_UI_RIGHT - (8 * bar_w + 7 * gap);
    const int bottom = VOICE_UI_CY + 12;
    if (level < 0) {
        level = 0;
    }
    if (level > 100) {
        level = 100;
    }
    for (int i = 0; i < 8; ++i) {
        int h = 4 + (level * (int)bar_pct[i] * 20) / 10000;
        av_draw_round_rect_fill((float)(x0 + i * (bar_w + gap)),
                                (float)(bottom - h), (float)bar_w, (float)h,
                                1.5f, accent);
    }
}

static void voice_ui_strip(uint16_t w, uint16_t h, int row_y)
{
    if (w == 0u || h == 0u || w > AV_VOICE_STRIP_MAX_W || h > AV_VOICE_STRIP_MAX_H) {
        return;
    }
    int row_bytes = ((int)w + 7) / 8;
    int x0 = (AV_SCREEN_W - (int)w) / 2;
    int y0 = row_y + (AV_VOICE_STRIP_MAX_H - (int)h) / 2;
    for (int row = 0; row < (int)h; ++row) {
        const uint8_t *bits = s_strip_draw + (size_t)row * (size_t)row_bytes;
        for (int x = 0; x < (int)w;) {
            while (x < (int)w && !(bits[x >> 3] & (0x80u >> (x & 7)))) {
                ++x;
            }
            int start = x;
            while (x < (int)w && (bits[x >> 3] & (0x80u >> (x & 7)))) {
                ++x;
            }
            if (x > start) {
                DrawRectangle(x0 + start, y0 + row, x - start, 1, AV_COL_BONE);
            }
        }
    }
}

/* Resolve the device-side AGENTS selection that the host will prompt. The
 * voice overlay mirrors that selection (index + 1bpp title bitmap) so the
 * user can see which OpenCode conversation receives the spoken prompt. */
static const av_agent_entry_t *voice_ui_target(int *index_out, int *count_out)
{
    int count = av_agent_count();
    if (count <= 0) {
        if (index_out != NULL) {
            *index_out = -1;
        }
        if (count_out != NULL) {
            *count_out = 0;
        }
        return NULL;
    }
    if (count > (int)AV_AGENT_MAX_ENTRIES) {
        count = (int)AV_AGENT_MAX_ENTRIES;
    }
    int selected = av_agent_selected();
    if (selected < 0) {
        selected = 0;
    }
    if (selected >= count) {
        selected = count - 1;
    }
    if (index_out != NULL) {
        *index_out = selected;
    }
    if (count_out != NULL) {
        *count_out = count;
    }
    const av_agent_snapshot_t *snap = av_agent_snapshot();
    if (snap == NULL || snap->count == 0u || selected >= (int)snap->count) {
        return NULL;
    }
    return &snap->entries[selected];
}

/* Draw a cropped 1bpp title strip (1=ink) with BONE pixels on the overlay's
 * second row. Width is bounded to max_w so long titles stay inside the card. */
static void voice_ui_title(const av_agent_entry_t *entry, int x, int y, int max_w)
{
    if (entry == NULL || entry->title_bitmap == NULL || max_w <= 0) {
        return;
    }
    uint32_t w = entry->title_w;
    uint32_t h = entry->title_h;
    if (w == 0u || h == 0u || w > (uint32_t)AV_AGENT_MAX_TITLE_W ||
            h > (uint32_t)AV_AGENT_MAX_TITLE_H) {
        return;
    }
    uint32_t stride = (w + 7u) / 8u;
    if (entry->title_bytes < stride * h) {
        return;
    }
    if ((int)w > max_w) {
        w = (uint32_t)max_w;
    }
    for (uint32_t row = 0u; row < h; ++row) {
        const uint8_t *src = entry->title_bitmap + (size_t)row * stride;
        for (uint32_t col = 0u; col < w; ++col) {
            if ((src[col >> 3] & (uint8_t)(0x80u >> (col & 7u))) != 0u) {
                DrawPixel(x + (int)col, y + (int)row, AV_COL_BONE);
            }
        }
    }
}

static void voice_ui_target_row(int index, int count,
                                const av_agent_entry_t *entry, int row_y)
{
    char tag[24];
    if (index < 0 || count <= 0) {
        av_text_draw(AV_FACE_MONO, 13, 1, "TO --", VOICE_UI_TO_X,
                     row_y + 3, AV_COL_ASH);
        return;
    }
    int n = snprintf(tag, sizeof(tag), "TO S%d", index + 1);
    if (n <= 0) {
        return;
    }
    av_text_draw(AV_FACE_MONO, 13, 1, tag, VOICE_UI_TO_X, row_y + 3,
                 AV_COL_ASH);
    bool has_title = entry != NULL &&
                     ((entry->flags & (uint8_t)AV_AGENT_ENTRY_FLAG_HAS_TITLE) != 0u) &&
                     entry->title_bitmap != NULL && entry->title_w > 0u &&
                     entry->title_h > 0u;
    if (has_title) {
        voice_ui_title(entry, VOICE_UI_TITLE_X, row_y,
                       VOICE_UI_RIGHT - VOICE_UI_TITLE_X);
        return;
    }
    char fallback[32];
    int fn = snprintf(fallback, sizeof(fallback), "SESSION %d", index + 1);
    if (fn > 0) {
        int max_w = VOICE_UI_RIGHT - VOICE_UI_TITLE_X;
        int tracking = 1;
        if (av_text_measure(AV_FACE_MONO, 13, tracking, fallback) > max_w) {
            tracking = 0;
        }
        av_text_draw(AV_FACE_MONO, 13, tracking, fallback, VOICE_UI_TITLE_X,
                     row_y + 3, AV_COL_BONE);
    }
}

void av_voice_draw_ui(const av_ui_state_t *ui, uint32_t tick)
{
    bool recording, clip_ready, has_strip;
    uint8_t host_state, level;
    uint16_t sw, sh, rec_ticks;
    uint32_t clip_len;
    VOICE_LOCK();
    recording = s_recording;
    clip_ready = s_clip_ready;
    host_state = s_host_state;
    level = s_level;
    rec_ticks = s_rec_ticks;
    clip_len = s_clip_len;
    has_strip = s_has_strip;
    sw = s_strip_w;
    sh = s_strip_h;
    if (has_strip && host_state == 3u && sw > 0u && sh > 0u &&
            sw <= AV_VOICE_STRIP_MAX_W && sh <= AV_VOICE_STRIP_MAX_H) {
        size_t n = ((size_t)sw + 7u) / 8u * (size_t)sh;
        if (n > sizeof(s_strip_draw)) {
            n = sizeof(s_strip_draw);
        }
        memcpy(s_strip_draw, s_strip, n);
    }
    VOICE_UNLOCK();
    if (!recording && host_state == 0u && !clip_ready) {
        return;
    }

    char label_buf[40];
    const char *label = NULL;
    char clip_buf[40];
    Color fg = AV_COL_BONE;
    Color dot = av_accent_color(ui ? ui->accent_theme : 0);
    bool reduce_motion = ui ? ui->reduce_motion : false;
    bool sent_strip = false;
    int target_index = -1;
    int target_count = 0;
    const av_agent_entry_t *target =
        voice_ui_target(&target_index, &target_count);

    if (recording) {
        unsigned deci = (unsigned)rec_ticks / 3u;
        if (deci > 50u) {
            deci = 50u;
        }
        snprintf(label_buf, sizeof(label_buf), "LISTENING %u.%us", deci / 10u, deci % 10u);
        label = label_buf;
    } else if (host_state == 1u) {
        label = "TRANSCRIBING...";
    } else if (host_state == 2u) {
        label = "SENDING...";
    } else if (host_state == 3u) {
        if (has_strip && sw > 0u && sh > 0u &&
                sw <= AV_VOICE_STRIP_MAX_W && sh <= AV_VOICE_STRIP_MAX_H) {
            sent_strip = true;
            if (target_index >= 0) {
                snprintf(label_buf, sizeof(label_buf), "SENT -> S%d",
                         target_index + 1);
                label = label_buf;
            } else {
                label = "SENT";
            }
        } else {
            label = "SENT";
        }
    } else if (host_state == 4u) {
        label = "ERROR";
        fg = AV_COL_OVER;
        dot = AV_COL_OVER;
    } else if (clip_ready) {
        unsigned deci = (unsigned)((clip_len * 10u + 16000u) / 32000u);
        if (deci > 50u) {
            deci = 50u;
        }
        snprintf(clip_buf, sizeof(clip_buf), "CLIP READY %u.%us", deci / 10u, deci % 10u);
        label = clip_buf;
    }
    if (label == NULL) {
        return;
    }

    int card_y = sent_strip ? VOICE_UI_SENT_Y : VOICE_UI_Y;
    int card_h = sent_strip ? VOICE_UI_SENT_H : VOICE_UI_H;
    int dot_cy = sent_strip ? VOICE_UI_SENT_CY : VOICE_UI_CY;
    int text_y = sent_strip ? VOICE_UI_SENT_TEXT_Y : VOICE_UI_TEXT_Y;
    int row2_y = sent_strip ? VOICE_UI_SENT_ROW2_Y : VOICE_UI_ROW2_Y;

    av_draw_round_rect_gradient_v((float)VOICE_UI_X, (float)card_y,
                                  (float)VOICE_UI_W, (float)card_h,
                                  (float)VOICE_UI_R, AV_COL_CARBON, AV_COL_CARD);
    av_draw_round_rect_stroke((float)VOICE_UI_X, (float)card_y,
                              (float)VOICE_UI_W, (float)card_h,
                              (float)VOICE_UI_R, 1.0f, AV_COL_DIVIDER);

    voice_ui_dot(dot, tick, reduce_motion, dot_cy);
    av_text_draw(AV_FACE_MONO, 14, 1, label, VOICE_UI_TEXT_X, text_y, fg);
    if (recording) {
        voice_ui_level_bars((int)level, dot);
    } else if (!sent_strip && !(clip_ready && host_state == 0u) &&
               target_index >= 0 && target_count > 0) {
        char idx_buf[16];
        int n = snprintf(idx_buf, sizeof(idx_buf), "S%d/%d", target_index + 1,
                         target_count);
        if (n > 0) {
            av_text_draw_right(AV_FACE_MONO, 12, 0, idx_buf, VOICE_UI_RIGHT,
                               413, AV_COL_ASH);
        }
    }
    if (sent_strip) {
        voice_ui_strip(sw, sh, row2_y);
        voice_ui_target_row(target_index, target_count, target,
                            VOICE_UI_ROW2_Y);
    } else {
        voice_ui_target_row(target_index, target_count, target, row2_y);
    }
    if (clip_ready && host_state == 0u && !recording) {
        av_text_draw_right(AV_FACE_MONO, 12, 0, "UPLOADING...", VOICE_UI_RIGHT,
                           413, AV_COL_ASH);
    }
}

/* ------------------------------------------------------------------------- */
/* Init / shutdown / test hooks                                              */
/* ------------------------------------------------------------------------- */
static void voice_reset_software(void)
{
    VOICE_LOCK();
    s_recording = false;
    s_clip_ready = false;
    s_clip_len = 0u;
    s_voice_seq = 0u;
    s_audio_error = false;
    s_rec_ticks = 0u;
    s_rec_started_pending = false;
    s_level = 0u;
    s_host_state = 0u;
    s_host_state_ticks = 0u;
    s_has_strip = false;
    s_strip_w = 0u;
    s_strip_h = 0u;
    memset(s_strip, 0, sizeof(s_strip));
    memset(s_strip_draw, 0, sizeof(s_strip_draw));
    s_evt_head = 0u;
    s_evt_tail = 0u;
    s_evt_count = 0u;
    memset(s_evt_q, 0, sizeof(s_evt_q));
    VOICE_UNLOCK();

    s_btn_override = false;
    s_btn_override_pressed = false;
    s_btn_stable = false;
    s_btn_debounce = 0u;
    s_press_ticks = 0u;
    s_press_long = false;
    s_press_ignored = false;
    s_btn_wake_only = false;
    s_test_audio_fail = false;

#if defined(ESP_PLATFORM)
    s_audio_init_tried = false;
    s_audio_init_ok = false;
    s_audio_session_active = false;
    s_audio_fail_logged = false;
#endif
}

#if defined(ESP_PLATFORM)
static esp_err_t voice_iris_rpc_handler(const esp_iris_rpc_request_t *request,
                                        uint8_t *response,
                                        size_t response_capacity,
                                        size_t *response_size,
                                        void *user_ctx)
{
    (void)user_ctx;
    size_t written = 0u;
    int rc = -1;
    if (request != NULL) {
        switch (request->method_id) {
        case AV_VOICE_METHOD_CHUNK:
            rc = av_voice_rpc_chunk_handler(request, response, response_capacity, &written);
            break;
        case AV_VOICE_METHOD_STATUS:
            rc = av_voice_rpc_status_handler(request, response, response_capacity, &written);
            break;
        case AV_VOICE_METHOD_CMD:
            rc = av_voice_rpc_cmd_handler(request, response, response_capacity, &written);
            break;
        default:
            rc = -1;
            break;
        }
    }
    if (response_size != NULL) {
        *response_size = written;
    }
    return rc == 0 ? ESP_OK : ESP_ERR_INVALID_ARG;
}
#endif

void av_voice_init(void)
{
    voice_reset_software();
#if defined(ESP_PLATFORM)
    gpio_config_t io = {
        .pin_bit_mask = (1ULL << (unsigned)VOICE_AI_BUTTON_GPIO),
        .mode = GPIO_MODE_INPUT,
        .pull_up_en = GPIO_PULLUP_ENABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type = GPIO_INTR_DISABLE,
    };
    esp_err_t err = gpio_config(&io);
    if (err != ESP_OK) {
        ESP_LOGW(VOICE_TAG, "AI key GPIO config failed: %s", esp_err_to_name(err));
    }
    for (size_t i = 0; i < sizeof(s_methods) / sizeof(s_methods[0]); ++i) {
        if (s_registered[i]) {
            continue;
        }
        if (esp_iris_rpc_register(AV_VOICE_SERVICE_ID, s_methods[i],
                                  voice_iris_rpc_handler, NULL) == ESP_OK) {
            s_registered[i] = true;
        }
    }
#else
    s_clip_buf = s_host_clip;
#endif
}

void av_voice_shutdown(void)
{
#if defined(ESP_PLATFORM)
    for (size_t i = 0; i < sizeof(s_methods) / sizeof(s_methods[0]); ++i) {
        if (!s_registered[i]) {
            continue;
        }
        esp_err_t err = esp_iris_rpc_unregister(AV_VOICE_SERVICE_ID, s_methods[i]);
        /* Keep the flag on busy (ESP_ERR_INVALID_STATE) so a later shutdown
         * can retry; every other result means the entry is gone or cannot
         * exist (mirrors av_remote_shutdown). */
        if (err != ESP_ERR_INVALID_STATE) {
            s_registered[i] = false;
        }
    }
    voice_audio_shutdown();
#endif
    voice_reset_software();
}

void av_voice_test_reset(void)
{
    voice_reset_software();
#if !defined(ESP_PLATFORM)
    s_clip_buf = s_host_clip;
#endif
}

void av_voice_test_inject_button(bool pressed)
{
    s_btn_override = true;
    s_btn_override_pressed = pressed;
}

void av_voice_test_push_pcm(const int16_t *mono, size_t n)
{
    if (mono == NULL || n == 0u) {
        return;
    }
    VOICE_LOCK();
    if (s_recording && !s_clip_ready) {
        (void)voice_append_mono_locked(mono, n);
        if (s_clip_len >= (uint32_t)VOICE_CLIP_MAX) {
            voice_freeze_clip_locked();
        }
    }
    VOICE_UNLOCK();
}

void av_voice_test_push_pcm_stereo(const int16_t *interleaved, size_t frames)
{
    if (interleaved == NULL || frames == 0u) {
        return;
    }
    VOICE_LOCK();
    if (s_recording && !s_clip_ready && s_clip_buf != NULL) {
        uint32_t space = (uint32_t)VOICE_CLIP_MAX - s_clip_len;
        size_t max_frames = (size_t)(space / 2u);
        if (frames > max_frames) {
            frames = max_frames;
        }
        uint32_t peak = 0u;
        for (size_t i = 0; i < frames; ++i) {
            int16_t v = interleaved[i * 2u]; /* left channel */
            uint16_t u = (uint16_t)v;
            s_clip_buf[s_clip_len++] = (uint8_t)(u & 0xFFu);
            s_clip_buf[s_clip_len++] = (uint8_t)(u >> 8);
            int32_t a = (v < 0) ? -(int32_t)v : (int32_t)v;
            if (a > 32767) {
                a = 32767;
            }
            if ((uint32_t)a > peak) {
                peak = (uint32_t)a;
            }
        }
        if (frames > 0u) {
            uint32_t amp = (peak * 400u) / 32768u;
            if (amp > 100u) {
                amp = 100u;
            }
            s_level = (uint8_t)(amp > s_level ? amp : (((unsigned)s_level * 3u + amp) / 4u));
        }
        if (s_clip_len >= (uint32_t)VOICE_CLIP_MAX) {
            voice_freeze_clip_locked();
        }
    }
    VOICE_UNLOCK();
}

void av_voice_test_set_audio_fail(bool fail)
{
    s_test_audio_fail = fail;
}
