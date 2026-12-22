// SPDX-License-Identifier: Apache-2.0
/*
 * Token Dial v0.9 remote preferences/control RPC (av_remote.h implementation).
 *
 * Device (ESP_PLATFORM): registers ESP-Iris RPC handlers for service 0x2001
 * methods 2 (SET_PREFS), 3 (GET_PREFS) and 4 (ACTION), coexisting with
 * av_live.c's method 1. RPC handlers only validate and stage small static
 * records; the runtime loop consumes them in av_remote_tick(&ui), which also
 * publishes the GET_PREFS snapshot. A short portMUX critical section protects
 * the staged/published records (no heap, no logging, no long work in lock).
 *
 * Host: no IDF or ESP-Iris headers/symbols. av_remote_init() resets the
 * host-test state; shutdown is a no-op; all encoding/RPC/tick logic is the
 * same code used on device.
 */
#include "av_remote.h"

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#if defined(ESP_PLATFORM)
#include "esp_err.h"
#include "esp_iris.h"
#include "freertos/FreeRTOS.h"
#endif

/* ------------------------------------------------------------------------- */
/* Protocol constants                                                        */
/* ------------------------------------------------------------------------- */
enum {
    REMOTE_CONFIG_VERSION = 1,
    REMOTE_BRIGHTNESS_MIN = 20,
    REMOTE_BRIGHTNESS_MAX = 100,
    REMOTE_VOLUME_MIN = 20,
    REMOTE_VOLUME_MAX = 100,
    REMOTE_ACCENT_MIN = 0,
    REMOTE_ACCENT_MAX = 4,
    REMOTE_LENS_MIN = 0,
    REMOTE_LENS_MAX = 2,
    REMOTE_ACTION_SET_LENS = 1,
    REMOTE_ACTION_MAIN = 2,
    REMOTE_ACTION_DETAIL = 3,
    REMOTE_ACTION_HUB = 4,
    REMOTE_ACTION_ABOUT = 5,
    REMOTE_TAB_MAX = 2
};

/* ------------------------------------------------------------------------- */
/* RPC request descriptor                                                    */
/* ------------------------------------------------------------------------- */
#if defined(ESP_PLATFORM)
typedef esp_iris_rpc_request_t remote_rpc_request_t;
#else
typedef struct {
    uint16_t service_id;
    uint16_t method_id;
    uint32_t request_id;
    uint32_t deadline_ms;
    const uint8_t *payload;
    size_t payload_size;
} remote_rpc_request_t;
#endif

/* ------------------------------------------------------------------------- */
/* Static staged/published state (small, no heap)                            */
/* ------------------------------------------------------------------------- */
static uint8_t s_pending_cfg[AV_REMOTE_CONFIG_SIZE];
static bool s_has_pending_cfg;
static uint8_t s_pending_action;
static uint8_t s_pending_arg;
static bool s_has_pending_action;
static uint8_t s_published_cfg[AV_REMOTE_CONFIG_SIZE];

#if defined(ESP_PLATFORM)
static portMUX_TYPE s_lock = portMUX_INITIALIZER_UNLOCKED;
static const uint16_t s_methods[3] = {
    AV_REMOTE_METHOD_SET_PREFS,
    AV_REMOTE_METHOD_GET_PREFS,
    AV_REMOTE_METHOD_ACTION
};
static bool s_registered[3];

#define REMOTE_LOCK()   do { taskENTER_CRITICAL(&s_lock); } while (0)
#define REMOTE_UNLOCK() do { taskEXIT_CRITICAL(&s_lock); } while (0)
#else
#define REMOTE_LOCK()   ((void)0)
#define REMOTE_UNLOCK() ((void)0)
#endif

/* ------------------------------------------------------------------------- */
/* AVC1 encode / validate / decode                                           */
/* ------------------------------------------------------------------------- */
static uint8_t remote_clamp_u8(int v, int lo, int hi)
{
    if (v < lo) {
        return (uint8_t)lo;
    }
    if (v > hi) {
        return (uint8_t)hi;
    }
    return (uint8_t)v;
}

static uint8_t remote_bool_u8(bool v)
{
    return v ? 1u : 0u;
}

bool av_remote_avc1_encode(const av_ui_state_t *ui, uint8_t out[AV_REMOTE_CONFIG_SIZE])
{
    if (ui == NULL || out == NULL) {
        return false;
    }
    memset(out, 0, AV_REMOTE_CONFIG_SIZE);
    out[0] = 'A';
    out[1] = 'V';
    out[2] = 'C';
    out[3] = '1';
    out[4] = (uint8_t)REMOTE_CONFIG_VERSION;
    out[5] = 0u;
    out[6] = remote_clamp_u8((int)ui->lang, 0, 1);
    out[7] = remote_bool_u8(ui->large_type);
    out[8] = remote_bool_u8(ui->reduce_motion);
    out[9] = remote_bool_u8(ui->aod_enabled);
    out[10] = remote_clamp_u8(ui->brightness,
                             REMOTE_BRIGHTNESS_MIN, REMOTE_BRIGHTNESS_MAX);
    out[11] = remote_bool_u8(ui->sound_on);
    out[12] = remote_clamp_u8(ui->sound_volume,
                             REMOTE_VOLUME_MIN, REMOTE_VOLUME_MAX);
    out[13] = remote_clamp_u8(ui->sound_tone, 0, 1);
    out[14] = remote_bool_u8(ui->adaptive_chime);
    out[15] = remote_bool_u8(ui->haptics_on);
    out[16] = remote_clamp_u8(ui->haptics_strength, 0, 1);
    out[17] = remote_bool_u8(ui->dnd);
    out[18] = remote_bool_u8(ui->face_dnd);
    out[19] = remote_clamp_u8(ui->accent_theme,
                             REMOTE_ACCENT_MIN, REMOTE_ACCENT_MAX);
    out[20] = remote_bool_u8(ui->show_30d);
    out[21] = remote_clamp_u8(ui->default_lens,
                             REMOTE_LENS_MIN, REMOTE_LENS_MAX);
    out[22] = 0u;
    out[23] = 0u;
    return true;
}

bool av_remote_avc1_validate(const uint8_t *data, size_t len)
{
    if (data == NULL || len != (size_t)AV_REMOTE_CONFIG_SIZE) {
        return false;
    }
    if (data[0] != 'A' || data[1] != 'V' ||
        data[2] != 'C' || data[3] != '1') {
        return false;
    }
    if (data[4] != (uint8_t)REMOTE_CONFIG_VERSION || data[5] != 0u) {
        return false;
    }
    /* Booleans/enums must be <= 1 (lang 0/1, flags 0/1, tone/strength 0/1). */
    if (data[6] > 1u || data[7] > 1u || data[8] > 1u || data[9] > 1u) {
        return false;
    }
    if (data[10] < (uint8_t)REMOTE_BRIGHTNESS_MIN ||
        data[10] > (uint8_t)REMOTE_BRIGHTNESS_MAX) {
        return false;
    }
    if (data[11] > 1u) {
        return false;
    }
    if (data[12] < (uint8_t)REMOTE_VOLUME_MIN ||
        data[12] > (uint8_t)REMOTE_VOLUME_MAX) {
        return false;
    }
    if (data[13] > 1u || data[14] > 1u || data[15] > 1u ||
        data[16] > 1u || data[17] > 1u || data[18] > 1u) {
        return false;
    }
    if (data[19] > (uint8_t)REMOTE_ACCENT_MAX) {
        return false;
    }
    if (data[20] > 1u) {
        return false;
    }
    if (data[21] > (uint8_t)REMOTE_LENS_MAX) {
        return false;
    }
    if (data[22] != 0u || data[23] != 0u) {
        return false;
    }
    return true;
}

bool av_remote_avc1_decode(const uint8_t *data, size_t len, av_ui_state_t *ui)
{
    if (ui == NULL || !av_remote_avc1_validate(data, len)) {
        return false;
    }
    /* Commit only persisted preference fields; transient state stays intact. */
    ui->lang = (av_ui_lang_t)data[6];
    ui->large_type = data[7] != 0u;
    ui->reduce_motion = data[8] != 0u;
    ui->aod_enabled = data[9] != 0u;
    ui->brightness = (int)data[10];
    ui->sound_on = data[11] != 0u;
    ui->sound_volume = (int)data[12];
    ui->sound_tone = (int)data[13];
    ui->adaptive_chime = data[14] != 0u;
    ui->haptics_on = data[15] != 0u;
    ui->haptics_strength = (int)data[16];
    ui->dnd = data[17] != 0u;
    ui->face_dnd = data[18] != 0u;
    ui->accent_theme = (int)data[19];
    ui->show_30d = data[20] != 0u;
    ui->default_lens = (int)data[21];
    return true;
}

/* ------------------------------------------------------------------------- */
/* Publish / tick                                                            */
/* ------------------------------------------------------------------------- */
void av_remote_publish(const av_ui_state_t *ui)
{
    if (ui == NULL) {
        return;
    }
    uint8_t cfg[AV_REMOTE_CONFIG_SIZE];
    if (!av_remote_avc1_encode(ui, cfg)) {
        return;
    }
    REMOTE_LOCK();
    memcpy(s_published_cfg, cfg, sizeof(s_published_cfg));
    REMOTE_UNLOCK();
}

static bool remote_apply_action(av_ui_state_t *ui, uint8_t action, uint8_t arg)
{
    switch (action) {
    case REMOTE_ACTION_SET_LENS:
        if (arg > (uint8_t)REMOTE_LENS_MAX) {
            return false;
        }
        if (arg == 2u && !ui->show_30d) {
            ui->lens = 0; /* 30D unavailable: clamp to 5H */
            return true;
        }
        ui->lens = (int)arg;
        return true;
    case REMOTE_ACTION_MAIN:
        if (arg != 0u) {
            return false;
        }
        ui->screen = AV_UI_MAIN;
        return true;
    case REMOTE_ACTION_DETAIL:
        if (arg > (uint8_t)REMOTE_TAB_MAX) {
            return false;
        }
        ui->tab = (av_ui_tab_t)arg;
        ui->screen = AV_UI_DETAIL;
        return true;
    case REMOTE_ACTION_HUB:
        if (arg != 0u) {
            return false;
        }
        ui->screen = AV_UI_HUB;
        return true;
    case REMOTE_ACTION_ABOUT:
        if (arg != 0u) {
            return false;
        }
        ui->screen = AV_UI_ABOUT;
        return true;
    default:
        return false;
    }
}

uint32_t av_remote_tick(av_ui_state_t *ui)
{
    if (ui == NULL) {
        return 0u;
    }

    uint8_t before[AV_REMOTE_CONFIG_SIZE];
    uint8_t after[AV_REMOTE_CONFIG_SIZE];
    uint8_t pending_cfg[AV_REMOTE_CONFIG_SIZE];
    uint8_t action = 0u;
    uint8_t arg = 0u;
    bool has_cfg = false;
    bool has_action = false;

    (void)av_remote_avc1_encode(ui, before);

    REMOTE_LOCK();
    if (s_has_pending_cfg) {
        memcpy(pending_cfg, s_pending_cfg, sizeof(pending_cfg));
        s_has_pending_cfg = false;
        has_cfg = true;
    }
    if (s_has_pending_action) {
        action = s_pending_action;
        arg = s_pending_arg;
        s_has_pending_action = false;
        has_action = true;
    }
    REMOTE_UNLOCK();

    uint32_t bits = 0u;
    if (has_cfg) {
        if (av_remote_avc1_decode(pending_cfg, sizeof(pending_cfg), ui)) {
            if (!ui->show_30d && ui->lens == 2) {
                ui->lens = 0;
            }
        }
    }
    if (has_action) {
        if (remote_apply_action(ui, action, arg)) {
            bits |= (uint32_t)AV_REMOTE_TICK_ACTION_APPLIED;
        }
    }

    (void)av_remote_avc1_encode(ui, after);
    if (memcmp(before, after, sizeof(before)) != 0) {
        bits |= (uint32_t)AV_REMOTE_TICK_CONFIG_CHANGED;
    }

    /* Always publish the latest settings so GET_PREFS follows local edits. */
    REMOTE_LOCK();
    memcpy(s_published_cfg, after, sizeof(s_published_cfg));
    REMOTE_UNLOCK();
    return bits;
}

/* ------------------------------------------------------------------------- */
/* RPC handler (exposed entry + device adapter)                              */
/* ------------------------------------------------------------------------- */
static bool remote_action_arg_valid(uint8_t action, uint8_t arg)
{
    switch (action) {
    case REMOTE_ACTION_SET_LENS:
        return arg <= (uint8_t)REMOTE_LENS_MAX;
    case REMOTE_ACTION_DETAIL:
        return arg <= (uint8_t)REMOTE_TAB_MAX;
    case REMOTE_ACTION_MAIN:
    case REMOTE_ACTION_HUB:
    case REMOTE_ACTION_ABOUT:
        return arg == 0u;
    default:
        return false;
    }
}

int av_remote_rpc_handler(const void *request, uint8_t *response,
                          size_t response_capacity, size_t *response_size)
{
    if (response_size == NULL) {
        return -1;
    }
    *response_size = 0u;
    if (request == NULL) {
        return -1;
    }

    const remote_rpc_request_t *req = (const remote_rpc_request_t *)request;
    if (req->method_id == (uint16_t)AV_REMOTE_METHOD_SET_PREFS) {
        uint8_t status = (uint8_t)AV_REMOTE_RPC_REJECTED;
        if (req->payload != NULL &&
            req->payload_size == (size_t)AV_REMOTE_CONFIG_SIZE &&
            av_remote_avc1_validate(req->payload, req->payload_size)) {
            REMOTE_LOCK();
            memcpy(s_pending_cfg, req->payload, sizeof(s_pending_cfg));
            s_has_pending_cfg = true;
            REMOTE_UNLOCK();
            status = (uint8_t)AV_REMOTE_RPC_OK;
        }
        if (response != NULL && response_capacity >= 1u) {
            response[0] = status;
            *response_size = 1u;
        }
        return 0;
    }

    if (req->method_id == (uint16_t)AV_REMOTE_METHOD_GET_PREFS) {
        uint8_t cfg[AV_REMOTE_CONFIG_SIZE];
        REMOTE_LOCK();
        memcpy(cfg, s_published_cfg, sizeof(cfg));
        REMOTE_UNLOCK();
        if (response != NULL &&
            response_capacity >= (size_t)AV_REMOTE_CONFIG_SIZE) {
            memcpy(response, cfg, sizeof(cfg));
            *response_size = (size_t)AV_REMOTE_CONFIG_SIZE;
        }
        return 0;
    }

    if (req->method_id == (uint16_t)AV_REMOTE_METHOD_ACTION) {
        uint8_t status = (uint8_t)AV_REMOTE_RPC_REJECTED;
        if (req->payload != NULL &&
            req->payload_size == (size_t)AV_REMOTE_ACTION_SIZE) {
            uint8_t action = req->payload[0];
            uint8_t arg = req->payload[1];
            if (req->payload[2] == 0u && req->payload[3] == 0u &&
                remote_action_arg_valid(action, arg)) {
                REMOTE_LOCK();
                s_pending_action = action;
                s_pending_arg = arg;
                s_has_pending_action = true;
                REMOTE_UNLOCK();
                status = (uint8_t)AV_REMOTE_RPC_OK;
            }
        }
        if (response != NULL && response_capacity >= 1u) {
            response[0] = status;
            *response_size = 1u;
        }
        return 0;
    }

    return -1; /* Unsupported method. */
}

/* ------------------------------------------------------------------------- */
/* Init / shutdown (device: ESP-Iris handlers; host: test reset)             */
/* ------------------------------------------------------------------------- */
static void remote_reset_state(void)
{
    av_ui_state_t defaults;
    uint8_t cfg[AV_REMOTE_CONFIG_SIZE];
    av_ui_state_init(&defaults);
    if (!av_remote_avc1_encode(&defaults, cfg)) {
        memset(cfg, 0, sizeof(cfg));
    }
    REMOTE_LOCK();
    memset(s_pending_cfg, 0, sizeof(s_pending_cfg));
    s_has_pending_cfg = false;
    s_pending_action = 0u;
    s_pending_arg = 0u;
    s_has_pending_action = false;
    memcpy(s_published_cfg, cfg, sizeof(s_published_cfg));
    REMOTE_UNLOCK();
}

#if defined(ESP_PLATFORM)
static esp_err_t remote_iris_rpc_handler(const esp_iris_rpc_request_t *request,
                                         uint8_t *response,
                                         size_t response_capacity,
                                         size_t *response_size,
                                         void *user_ctx)
{
    (void)user_ctx;
    size_t written = 0u;
    int rc = av_remote_rpc_handler(request, response, response_capacity, &written);
    if (response_size != NULL) {
        *response_size = written;
    }
    return rc == 0 ? ESP_OK : ESP_ERR_INVALID_ARG;
}
#endif

void av_remote_init(void)
{
    remote_reset_state();
#if defined(ESP_PLATFORM)
    for (size_t i = 0; i < sizeof(s_methods) / sizeof(s_methods[0]); ++i) {
        if (s_registered[i]) {
            continue;
        }
        /* Duplicate/already-registered, disabled Iris, table full, etc. are
         * non-fatal and silent (mirrors av_live_init). */
        if (esp_iris_rpc_register(AV_REMOTE_SERVICE_ID, s_methods[i],
                                  remote_iris_rpc_handler, NULL) == ESP_OK) {
            s_registered[i] = true;
        }
    }
#endif
}

void av_remote_shutdown(void)
{
#if defined(ESP_PLATFORM)
    for (size_t i = 0; i < sizeof(s_methods) / sizeof(s_methods[0]); ++i) {
        if (!s_registered[i]) {
            continue;
        }
        esp_err_t err = esp_iris_rpc_unregister(AV_REMOTE_SERVICE_ID,
                                                s_methods[i]);
        /* Keep the flag on busy (ESP_ERR_INVALID_STATE) so a later shutdown
         * can retry; every other result means the entry is gone or cannot
         * exist (mirrors av_live_shutdown). */
        if (err != ESP_ERR_INVALID_STATE) {
            s_registered[i] = false;
        }
    }
#else
    /* Host: no ESP-Iris RPC service to unregister. */
#endif
}
