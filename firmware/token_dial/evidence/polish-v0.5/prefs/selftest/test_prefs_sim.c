/*
 * Host-side simulation of the device branch of av_prefs.c.
 * Compile with -DESP_PLATFORM and -Istub so the real `#if defined(ESP_PLATFORM)`
 * code path of av_prefs.c is exercised against a controllable NVS stub.
 */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "av_prefs.h"
#include "av_ui_state.h"
#include "esp_err.h"
#include "nvs.h"
#include "nvs_flash.h"

#define STORE_CAP 256
#define BLOB_LEN 28

/* ----------------------------- NVS stub state ----------------------------- */
static int g_inited;
static esp_err_t g_init_ret;
static int g_init_calls;
static int g_ns_exists;
static int g_key_exists;
static uint8_t g_blob[STORE_CAP];
static size_t g_blob_len;
static int g_open_calls;
static int g_get_calls;
static int g_set_calls;
static int g_commit_calls;
static int g_erase_calls;
static esp_err_t g_set_ret;
static esp_err_t g_commit_ret;

static void sim_reset(void)
{
    g_inited = 0;
    g_init_ret = ESP_OK;
    g_init_calls = 0;
    g_ns_exists = 0;
    g_key_exists = 0;
    memset(g_blob, 0, sizeof(g_blob));
    g_blob_len = 0;
    g_open_calls = 0;
    g_get_calls = 0;
    g_set_calls = 0;
    g_commit_calls = 0;
    g_erase_calls = 0;
    g_set_ret = ESP_OK;
    g_commit_ret = ESP_OK;
}

esp_err_t nvs_flash_init(void)
{
    g_init_calls++;
    if (g_inited) {
        return ESP_OK; /* Idempotent like ESP-IDF. */
    }
    if (g_init_ret == ESP_OK) {
        g_inited = 1;
    }
    return g_init_ret;
}

esp_err_t nvs_open(const char *namespace_name, nvs_open_mode_t open_mode,
                   nvs_handle_t *out_handle)
{
    g_open_calls++;
    if (!g_inited) {
        return ESP_ERR_NVS_NOT_INITIALIZED;
    }
    if (strcmp(namespace_name, "token_dial") != 0) {
        return ESP_ERR_NVS_NOT_FOUND;
    }
    if (open_mode == NVS_READONLY) {
        if (!g_ns_exists) {
            return ESP_ERR_NVS_NOT_FOUND;
        }
        *out_handle = 1;
    } else {
        g_ns_exists = 1;
        *out_handle = 2;
    }
    return ESP_OK;
}

void nvs_close(nvs_handle_t handle)
{
    (void)handle;
}

esp_err_t nvs_get_blob(nvs_handle_t handle, const char *key, void *out_value,
                       size_t *length)
{
    g_get_calls++;
    if (handle != 1) {
        return ESP_ERR_NVS_INVALID_HANDLE;
    }
    if (strcmp(key, "prefs") != 0 || !g_key_exists) {
        return ESP_ERR_NVS_NOT_FOUND;
    }
    if (*length < g_blob_len) {
        *length = g_blob_len;
        return ESP_ERR_NVS_INVALID_LENGTH;
    }
    memcpy(out_value, g_blob, g_blob_len);
    *length = g_blob_len;
    return ESP_OK;
}

esp_err_t nvs_set_blob(nvs_handle_t handle, const char *key, const void *value,
                       size_t length)
{
    g_set_calls++;
    if (handle != 2) {
        return ESP_ERR_NVS_READ_ONLY;
    }
    if (strcmp(key, "prefs") != 0) {
        return ESP_ERR_NVS_INVALID_NAME;
    }
    if (g_set_ret != ESP_OK) {
        return g_set_ret;
    }
    if (length > STORE_CAP) {
        return ESP_ERR_NVS_VALUE_TOO_LONG;
    }
    memcpy(g_blob, value, length);
    g_blob_len = length;
    g_key_exists = 1;
    return ESP_OK;
}

esp_err_t nvs_commit(nvs_handle_t handle)
{
    g_commit_calls++;
    if (handle != 2) {
        return ESP_ERR_NVS_INVALID_HANDLE;
    }
    return g_commit_ret;
}

esp_err_t nvs_erase_key(nvs_handle_t handle, const char *key)
{
    (void)handle;
    (void)key;
    g_erase_calls++; /* av_prefs.c must never call this. */
    return ESP_OK;
}

esp_err_t nvs_flash_erase(void)
{
    g_erase_calls++; /* av_prefs.c must never call this. */
    return ESP_OK;
}

esp_err_t nvs_flash_erase_partition(const char *part_name)
{
    (void)part_name;
    g_erase_calls++; /* av_prefs.c must never call this. */
    return ESP_OK;
}

/* ----------------------------- Test helpers ------------------------------- */
#define CHECK(cond)                                                            \
    do {                                                                       \
        if (!(cond)) {                                                         \
            fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);    \
            return 1;                                                          \
        }                                                                      \
    } while (0)

static uint32_t rd32(const uint8_t *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) |
           ((uint32_t)p[3] << 24);
}

static void wr32(uint8_t *p, uint32_t v)
{
    p[0] = (uint8_t)(v & 0xFFu);
    p[1] = (uint8_t)((v >> 8) & 0xFFu);
    p[2] = (uint8_t)((v >> 16) & 0xFFu);
    p[3] = (uint8_t)((v >> 24) & 0xFFu);
}

static uint32_t test_crc32(const uint8_t *d, size_t n)
{
    uint32_t crc = 0xFFFFFFFFu;
    for (size_t i = 0; i < n; ++i) {
        crc ^= d[i];
        for (int b = 0; b < 8; ++b) {
            crc = (crc & 1u) ? ((crc >> 1) ^ 0xEDB88320u) : (crc >> 1);
        }
    }
    return crc ^ 0xFFFFFFFFu;
}

static void fix_crc(uint8_t *b)
{
    wr32(b + 24, test_crc32(b, 24));
}

static void fill_sentinel(av_ui_state_t *ui)
{
    av_ui_state_init(ui);
    ui->screen = AV_UI_SUBPAGE;
    ui->tab = AV_TAB_LOG;
    ui->hub_row = 4;
    ui->subpage = AV_SUB_SYSTEM;
    ui->sub_row = 2;
    ui->power = AV_POWER_AOD;
    ui->battery_demo = AV_BATT_DEMO_4;
}

static int is_sentinel_transient(const av_ui_state_t *ui)
{
    return ui->screen == AV_UI_SUBPAGE &&
           ui->tab == AV_TAB_LOG &&
           ui->hub_row == 4 &&
           ui->subpage == AV_SUB_SYSTEM &&
           ui->sub_row == 2 &&
           ui->power == AV_POWER_AOD &&
           ui->battery_demo == AV_BATT_DEMO_4;
}

/* Seed a valid stored blob via the public save API. */
static int seed_blob(void)
{
    av_ui_state_t s;
    av_ui_state_init(&s);
    s.lang = AV_LANG_ZH;
    s.large_type = true;
    s.reduce_motion = true;
    s.aod_enabled = true;
    s.brightness = 90;
    s.sound_on = true;
    s.sound_volume = 75;
    s.sound_tone = 1;
    s.adaptive_chime = true;
    s.haptics_on = false;
    s.haptics_strength = 0;
    s.dnd = false;
    s.face_dnd = false;
    av_prefs_save(&s);
    return g_key_exists && g_blob_len == BLOB_LEN;
}

/* ------------------------------- Tests ------------------------------------ */
static int test_nulls_and_erase(void)
{
    sim_reset();
    av_prefs_load(NULL);
    av_prefs_save(NULL);
    CHECK(g_init_calls == 0);
    CHECK(g_open_calls == 0);
    CHECK(g_get_calls == 0);
    CHECK(g_set_calls == 0);
    CHECK(g_erase_calls == 0);
    puts("PASS nulls_safe_no_nvs_access");
    return 0;
}

static int test_first_boot_missing_namespace(void)
{
    av_ui_state_t ui;
    av_ui_state_t before;
    sim_reset();
    fill_sentinel(&ui);
    before = ui;
    av_prefs_load(&ui);
    CHECK(g_init_calls == 1);
    CHECK(g_inited == 1);
    CHECK(g_open_calls == 1);
    CHECK(g_get_calls == 0);
    CHECK(memcmp(&ui, &before, sizeof(ui)) == 0);
    CHECK(g_erase_calls == 0);
    puts("PASS first_boot_missing_namespace_keeps_state");
    return 0;
}

static int test_roundtrip_and_transient_preserved(void)
{
    av_ui_state_t src;
    av_ui_state_t src2;
    av_ui_state_t dst;
    uint8_t saved_blob[BLOB_LEN];

    sim_reset();
    av_ui_state_init(&src);
    src.lang = AV_LANG_ZH;
    src.large_type = true;
    src.reduce_motion = true;
    src.aod_enabled = true;
    src.brightness = 90;
    src.sound_on = true;
    src.sound_volume = 75;
    src.sound_tone = 1;
    src.adaptive_chime = true;
    src.haptics_on = false;
    src.haptics_strength = 0;
    src.dnd = false;
    src.face_dnd = false;
    /* Transient fields set to non-defaults that must never be persisted. */
    src.screen = AV_UI_HUB;
    src.tab = AV_TAB_LEDGER;
    src.hub_row = 5;
    src.subpage = AV_SUB_PAIR;
    src.sub_row = 1;
    src.power = AV_POWER_SLEEP;
    src.battery_demo = AV_BATT_DEMO_82;

    av_prefs_save(&src);
    CHECK(g_init_calls == 1);
    CHECK(g_open_calls == 1);
    CHECK(g_set_calls == 1);
    CHECK(g_commit_calls == 1);
    CHECK(g_erase_calls == 0);
    CHECK(g_blob_len == BLOB_LEN);
    CHECK(rd32(g_blob + 0) == 0x54444C31u);
    CHECK(g_blob[0] == 0x31 && g_blob[1] == 0x4C && g_blob[2] == 0x44 &&
          g_blob[3] == 0x54);
    CHECK(rd32(g_blob + 4) == 1u);
    CHECK(g_blob[8] == 1 && g_blob[9] == 1 && g_blob[10] == 1 &&
          g_blob[11] == 1 && g_blob[12] == 90 && g_blob[13] == 1 &&
          g_blob[14] == 75 && g_blob[15] == 1 && g_blob[16] == 1 &&
          g_blob[17] == 0 && g_blob[18] == 0 && g_blob[19] == 0 &&
          g_blob[20] == 0);
    CHECK(g_blob[21] == 0 && g_blob[22] == 0 && g_blob[23] == 0);
    CHECK(rd32(g_blob + 24) == test_crc32(g_blob, 24));
    memcpy(saved_blob, g_blob, BLOB_LEN);

    /* Changing only transient fields must not change the stored blob. */
    src2 = src;
    src2.screen = AV_UI_MAIN;
    src2.tab = AV_TAB_PULSE;
    src2.hub_row = 0;
    src2.subpage = AV_SUB_DISPLAY;
    src2.sub_row = 0;
    src2.power = AV_POWER_DIM;
    src2.battery_demo = AV_BATT_DEMO_USB;
    av_prefs_save(&src2);
    CHECK(g_blob_len == BLOB_LEN);
    CHECK(memcmp(g_blob, saved_blob, BLOB_LEN) == 0);

    /* Load into sentinel state: persisted subset restored, transient kept. */
    fill_sentinel(&dst);
    av_prefs_load(&dst);
    CHECK(dst.lang == AV_LANG_ZH);
    CHECK(dst.large_type == true);
    CHECK(dst.reduce_motion == true);
    CHECK(dst.aod_enabled == true);
    CHECK(dst.brightness == 90);
    CHECK(dst.sound_on == true);
    CHECK(dst.sound_volume == 75);
    CHECK(dst.sound_tone == 1);
    CHECK(dst.adaptive_chime == true);
    CHECK(dst.haptics_on == false);
    CHECK(dst.haptics_strength == 0);
    CHECK(dst.dnd == false);
    CHECK(dst.face_dnd == false);
    CHECK(is_sentinel_transient(&dst));
    CHECK(g_erase_calls == 0);
    puts("PASS roundtrip_format_and_transient_preserved");
    return 0;
}

static int rejected_blob_case(int which)
{
    av_ui_state_t ui;
    av_ui_state_t before;

    sim_reset();
    CHECK(seed_blob());

    switch (which) {
    case 0: /* bad magic, CRC recomputed */
        g_blob[0] ^= 0x01u;
        fix_crc(g_blob);
        break;
    case 1: /* bad version, CRC recomputed */
        g_blob[4] = 2;
        fix_crc(g_blob);
        break;
    case 2: /* bad CRC */
        g_blob[12] ^= 0x01u;
        break;
    case 3: /* nonzero reserved byte, CRC recomputed */
        g_blob[21] = 1;
        fix_crc(g_blob);
        break;
    case 4: /* truncated blob */
        g_blob_len = BLOB_LEN - 1;
        break;
    case 5: /* oversized stored blob */
        g_blob_len = 40;
        break;
    case 6: /* all zero length-correct blob */
        memset(g_blob, 0, BLOB_LEN);
        g_blob_len = BLOB_LEN;
        break;
    case 7: /* valid header/CRC but wrong key length reported? short blob 1 byte */
        g_blob_len = 1;
        break;
    default:
        CHECK(0);
    }

    fill_sentinel(&ui);
    before = ui;
    av_prefs_load(&ui);
    CHECK(memcmp(&ui, &before, sizeof(ui)) == 0);
    CHECK(g_erase_calls == 0);
    return 0;
}

static int test_bad_blobs_rejected(void)
{
    for (int i = 0; i < 8; ++i) {
        if (rejected_blob_case(i) != 0) {
            fprintf(stderr, "  case %d failed\n", i);
            return 1;
        }
    }
    puts("PASS bad_blobs_rejected(magic/version/crc/reserved/len/zero)");
    return 0;
}

static int test_clamp_on_load(void)
{
    av_ui_state_t ui;
    av_ui_state_t before;

    /* All high / illegal: every field clamps or normalizes. */
    sim_reset();
    g_inited = 1;
    g_ns_exists = 1;
    g_key_exists = 1;
    g_blob_len = BLOB_LEN;
    memset(g_blob, 0, sizeof(g_blob));
    wr32(g_blob + 0, 0x54444C31u);
    wr32(g_blob + 4, 1u);
    g_blob[8] = 7;    /* lang -> 1 (ZH) */
    g_blob[9] = 2;    /* large_type -> true */
    g_blob[10] = 0;   /* reduce_motion -> false */
    g_blob[11] = 255; /* aod_enabled -> true */
    g_blob[12] = 250; /* brightness -> 100 */
    g_blob[13] = 2;   /* sound_on -> true */
    g_blob[14] = 1;   /* sound_volume -> 20 */
    g_blob[15] = 9;   /* sound_tone -> 1 */
    g_blob[16] = 7;   /* adaptive_chime -> true */
    g_blob[17] = 0;   /* haptics_on -> false */
    g_blob[18] = 200; /* haptics_strength -> 1 */
    g_blob[19] = 3;   /* dnd -> true */
    g_blob[20] = 0;   /* face_dnd -> false */
    fix_crc(g_blob);

    fill_sentinel(&ui);
    av_prefs_load(&ui);
    CHECK(ui.lang == AV_LANG_ZH);
    CHECK(ui.large_type == true);
    CHECK(ui.reduce_motion == false);
    CHECK(ui.aod_enabled == true);
    CHECK(ui.brightness == 100);
    CHECK(ui.sound_on == true);
    CHECK(ui.sound_volume == 20);
    CHECK(ui.sound_tone == 1);
    CHECK(ui.adaptive_chime == true);
    CHECK(ui.haptics_on == false);
    CHECK(ui.haptics_strength == 1);
    CHECK(ui.dnd == true);
    CHECK(ui.face_dnd == false);
    CHECK(is_sentinel_transient(&ui));

    /* All low / illegal: lower clamp applies. */
    g_blob[8] = 0;
    g_blob[9] = 0;
    g_blob[10] = 1;
    g_blob[11] = 1;
    g_blob[12] = 3;   /* brightness -> 20 */
    g_blob[13] = 1;
    g_blob[14] = 101; /* sound_volume -> 100 */
    g_blob[15] = 0;
    g_blob[16] = 1;
    g_blob[17] = 1;
    g_blob[18] = 0;
    g_blob[19] = 0;
    g_blob[20] = 1;
    fix_crc(g_blob);

    fill_sentinel(&ui);
    av_prefs_load(&ui);
    CHECK(ui.lang == AV_LANG_EN);
    CHECK(ui.large_type == false);
    CHECK(ui.reduce_motion == true);
    CHECK(ui.aod_enabled == true);
    CHECK(ui.brightness == 20);
    CHECK(ui.sound_on == true);
    CHECK(ui.sound_volume == 100);
    CHECK(ui.sound_tone == 0);
    CHECK(ui.adaptive_chime == true);
    CHECK(ui.haptics_on == true);
    CHECK(ui.haptics_strength == 0);
    CHECK(ui.dnd == false);
    CHECK(ui.face_dnd == true);
    CHECK(is_sentinel_transient(&ui));

    /* CRC failure must reject even though fields would be valid. */
    fill_sentinel(&ui);
    before = ui;
    g_blob[24] ^= 0xFFu;
    av_prefs_load(&ui);
    CHECK(memcmp(&ui, &before, sizeof(ui)) == 0);
    CHECK(g_erase_calls == 0);
    puts("PASS clamp_on_load_high_low_and_atomic_reject");
    return 0;
}

static int test_clamp_on_save(void)
{
    av_ui_state_t ui;
    av_ui_state_t dst;

    sim_reset();
    av_ui_state_init(&ui);
    ui.lang = (av_ui_lang_t)9;
    ui.brightness = 5;
    ui.sound_volume = 250;
    ui.sound_tone = -3;
    ui.haptics_strength = 42;
    ui.dnd = false;
    ui.face_dnd = true;
    av_prefs_save(&ui);
    CHECK(g_blob_len == BLOB_LEN);
    CHECK(g_blob[8] == 1);    /* lang clamp -> 1 */
    CHECK(g_blob[12] == 20);  /* brightness clamp -> 20 */
    CHECK(g_blob[14] == 100); /* sound_volume clamp -> 100 */
    CHECK(g_blob[15] == 0);   /* sound_tone clamp -> 0 */
    CHECK(g_blob[18] == 1);   /* haptics_strength clamp -> 1 */
    CHECK(g_blob[19] == 0);   /* dnd */
    CHECK(g_blob[20] == 1);   /* face_dnd */
    CHECK(rd32(g_blob + 24) == test_crc32(g_blob, 24));

    fill_sentinel(&dst);
    av_prefs_load(&dst);
    CHECK(dst.lang == AV_LANG_ZH);
    CHECK(dst.brightness == 20);
    CHECK(dst.sound_volume == 100);
    CHECK(dst.sound_tone == 0);
    CHECK(dst.haptics_strength == 1);
    CHECK(dst.dnd == false);
    CHECK(dst.face_dnd == true);
    CHECK(is_sentinel_transient(&dst));
    puts("PASS clamp_on_save");
    return 0;
}

static int test_init_failures(void)
{
    const esp_err_t errs[] = {
        ESP_ERR_NVS_NO_FREE_PAGES,
        ESP_ERR_NVS_NEW_VERSION_FOUND,
        ESP_ERR_NVS_NOT_INITIALIZED,
        ESP_FAIL,
    };

    for (size_t i = 0; i < sizeof(errs) / sizeof(errs[0]); ++i) {
        av_ui_state_t ui;
        av_ui_state_t dst;
        av_ui_state_t before;
        uint8_t blob_copy[BLOB_LEN];
        int opens_before;

        sim_reset();
        CHECK(seed_blob());
        memcpy(blob_copy, g_blob, BLOB_LEN);
        g_inited = 0;
        g_init_ret = errs[i];
        opens_before = g_open_calls;
        g_set_calls = 0;
        g_commit_calls = 0;

        fill_sentinel(&ui);
        before = ui;

        av_prefs_load(&ui);
        CHECK(memcmp(&ui, &before, sizeof(ui)) == 0);
        CHECK(g_open_calls == opens_before); /* no nvs_open after failed init */

        av_prefs_save(&ui);
        CHECK(g_open_calls == opens_before);
        CHECK(g_set_calls == 0);
        CHECK(g_commit_calls == 0);
        CHECK(g_blob_len == BLOB_LEN);
        CHECK(memcmp(g_blob, blob_copy, BLOB_LEN) == 0);

        /* Data survives: a later successful init can still load it. */
        g_init_ret = ESP_OK;
        fill_sentinel(&dst);
        av_prefs_load(&dst);
        CHECK(g_inited == 1);
        CHECK(dst.lang == AV_LANG_ZH);
        CHECK(dst.brightness == 90);
        CHECK(is_sentinel_transient(&dst));
        CHECK(g_blob_len == BLOB_LEN);
        CHECK(memcmp(g_blob, blob_copy, BLOB_LEN) == 0);
        CHECK(g_erase_calls == 0);
    }
    puts("PASS init_failure_no_erase_no_touch(safe default fallback)");
    return 0;
}

static int test_missing_key(void)
{
    av_ui_state_t ui;
    av_ui_state_t before;

    sim_reset();
    g_inited = 1;
    g_ns_exists = 1;
    g_key_exists = 0;
    fill_sentinel(&ui);
    before = ui;
    av_prefs_load(&ui);
    CHECK(g_open_calls == 1);
    CHECK(g_get_calls == 1);
    CHECK(memcmp(&ui, &before, sizeof(ui)) == 0);
    CHECK(g_erase_calls == 0);
    puts("PASS missing_key_keeps_state");
    return 0;
}

static int test_save_errors_silent(void)
{
    av_ui_state_t ui;
    uint8_t blob_copy[BLOB_LEN];
    int commits_before;

    /* nvs_set_blob failure: silent, no commit, stored blob untouched. */
    sim_reset();
    CHECK(seed_blob());
    memcpy(blob_copy, g_blob, BLOB_LEN);
    g_set_ret = ESP_ERR_NVS_NOT_ENOUGH_SPACE;
    commits_before = g_commit_calls;

    av_ui_state_init(&ui);
    ui.brightness = 30;
    av_prefs_save(&ui);
    CHECK(g_commit_calls == commits_before);
    CHECK(g_blob_len == BLOB_LEN);
    CHECK(memcmp(g_blob, blob_copy, BLOB_LEN) == 0);
    g_set_ret = ESP_OK;

    /* nvs_commit failure: silent, no crash, no erase. */
    g_commit_ret = ESP_FAIL;
    commits_before = g_commit_calls;
    av_prefs_save(&ui);
    CHECK(g_commit_calls == commits_before + 1);
    g_commit_ret = ESP_OK;
    CHECK(g_erase_calls == 0);

    puts("PASS save_errors_silent");
    return 0;
}

static int test_first_save_creates_namespace(void)
{
    av_ui_state_t ui;
    av_ui_state_t dst;

    sim_reset();
    av_ui_state_init(&ui);
    ui.brightness = 80;
    ui.sound_volume = 45;
    av_prefs_save(&ui);
    CHECK(g_key_exists == 1);
    CHECK(g_blob_len == BLOB_LEN);
    CHECK(g_erase_calls == 0);

    fill_sentinel(&dst);
    av_prefs_load(&dst);
    CHECK(dst.brightness == 80);
    CHECK(dst.sound_volume == 45);
    CHECK(is_sentinel_transient(&dst));
    puts("PASS first_save_creates_namespace_roundtrip");
    return 0;
}

int main(void)
{
    int fails = 0;
    fails += test_nulls_and_erase();
    fails += test_first_boot_missing_namespace();
    fails += test_roundtrip_and_transient_preserved();
    fails += test_bad_blobs_rejected();
    fails += test_clamp_on_load();
    fails += test_clamp_on_save();
    fails += test_init_failures();
    fails += test_missing_key();
    fails += test_save_errors_silent();
    fails += test_first_save_creates_namespace();
    if (fails != 0) {
        fprintf(stderr, "%d test(s) FAILED\n", fails);
        return 1;
    }
    puts("ALL PREFS SIM TESTS PASS");
    return 0;
}
