// SPDX-License-Identifier: Apache-2.0
/*
 * Token Dial v0.9 user-preference persistence (NVS on device, no-op on host).
 *
 * Only user preferences are stored: lang, large_type, reduce_motion,
 * aod_enabled, brightness, sound_on, sound_volume, sound_tone, adaptive_chime,
 * haptics_on, haptics_strength, dnd, face_dnd, accent_theme, show_30d and
 * default_lens.  Transient state (screen, tab, hub_row, subpage, sub_row,
 * power preview, battery demo, lens) is never persisted and is never touched
 * by av_prefs_load().
 *
 * On device the blob lives in NVS namespace "token_dial", key "prefs".
 * Format v2 is a fixed 32-byte serialization buffer rather than a C struct,
 * so compiler padding/ABI cannot change the stored length or contents.
 * Multi-byte integers are little-endian:
 *
 *   offset  size  field
 *   0       4     magic   = 0x54444C31 ("TDL1"; bytes 31 4C 44 54)
 *   4       4     version = 2
 *   8       16    fields (one byte each):
 *                   8  lang              0=EN, 1=ZH
 *                   9  large_type        0/1
 *                   10 reduce_motion      0/1
 *                   11 aod_enabled        0/1
 *                   12 brightness         20..100
 *                   13 sound_on           0/1
 *                   14 sound_volume       20..100
 *                   15 sound_tone         0/1
 *                   16 adaptive_chime     0/1
 *                   17 haptics_on         0/1
 *                   18 haptics_strength   0/1
 *                   19 dnd                0/1
 *                   20 face_dnd           0/1
 *                   21 accent_theme       0..4
 *                   22 show_30d           0/1
 *                   23 default_lens       0..2
 *   24      4     reserved = 0 (must be zero)
 *   28      4     CRC-32 (IEEE 802.3, reflected poly 0xEDB88320) of bytes 0..27
 *
 * Legacy v1 blobs (28 bytes) are still accepted on load:
 *
 *   offset  size  field
 *   0       4     magic   = 0x54444C31
 *   4       4     version = 1
 *   8       13    fields (the original 13 fields at offsets 8..20 above)
 *   21      3     reserved = 0
 *   24      4     CRC-32 of bytes 0..23
 *
 * Loading a v1 blob restores its 13 persisted fields and keeps the v2-only
 * fields at their defaults (accent_theme=0, show_30d=true, default_lens=0).
 * Saving always writes the 32-byte v2 blob.
 *
 * Validation: every field is normalized/clamped on both save and load
 * (booleans -> 0/1, enums -> 0..1, accented theme -> 0..4, default lens ->
 * 0..2, brightness/volume -> 20..100).  A blob with the wrong length, magic,
 * version, nonzero reserved bytes, or CRC is rejected as a whole and the
 * caller's state is left untouched.  All fields are validated into locals
 * before any field is written to *ui, so a failed load is all-or-nothing and
 * only the persisted subset is ever assigned.
 *
 * NVS error policy: this module only calls nvs_flash_init(), nvs_open(),
 * nvs_get_blob(), nvs_set_blob(), nvs_commit(), and nvs_close().  It never
 * calls nvs_flash_erase()/nvs_flash_erase_partition()/nvs_flash_deinit() and
 * never erases keys: NVS may hold other application/Vibe data or a newer
 * layout, and preferences are optional.  nvs_flash_init() is idempotent in
 * ESP-IDF: when the default "nvs" partition was already initialized (e.g. by
 * the framework / Vibe Mode) it returns ESP_OK.  If it returns
 * ESP_ERR_NVS_NO_FREE_PAGES, ESP_ERR_NVS_NEW_VERSION_FOUND, or any other
 * error, we simply keep defaults (load) or skip the write (save).  A missing
 * namespace on first boot fails nvs_open(NVS_READONLY) with
 * ESP_ERR_NVS_NOT_FOUND and is ignored.  This module never logs and holds no
 * heap memory and no mutable global state.
 */
#include "av_prefs.h"

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#if defined(ESP_PLATFORM)

#include "esp_err.h"
#include "nvs.h"
#include "nvs_flash.h"

/* ------------------------------------------------------------------------- */
/* Format constants                                                          */
/* ------------------------------------------------------------------------- */
#define AV_PREFS_NAMESPACE "token_dial"
#define AV_PREFS_KEY       "prefs"

#define AV_PREFS_MAGIC          0x54444C31u /* "TDL1" */
#define AV_PREFS_VERSION        2u
#define AV_PREFS_VERSION_LEGACY 1u

enum {
    PREFS_OFF_MAGIC    = 0,
    PREFS_OFF_VERSION  = 4,
    PREFS_OFF_FIELDS   = 8,
    PREFS_FIELDS_LEN   = 16,
    PREFS_OFF_RESERVED = PREFS_OFF_FIELDS + PREFS_FIELDS_LEN, /* 24 */
    PREFS_RESERVED_LEN = 4,
    PREFS_OFF_CRC      = PREFS_OFF_RESERVED + PREFS_RESERVED_LEN, /* 28 */
    PREFS_CRC_LEN      = 4,
    AV_PREFS_BLOB_LEN  = PREFS_OFF_CRC + PREFS_CRC_LEN /* 32 */
};

/* Legacy v1 (28 bytes): 13 field bytes + 3 reserved + CRC at 24. */
enum {
    PREFS_V1_FIELDS_LEN   = 13,
    PREFS_V1_OFF_RESERVED = PREFS_OFF_FIELDS + PREFS_V1_FIELDS_LEN, /* 21 */
    PREFS_V1_RESERVED_LEN = 3,
    PREFS_V1_OFF_CRC      = PREFS_V1_OFF_RESERVED + PREFS_V1_RESERVED_LEN, /* 24 */
    AV_PREFS_V1_BLOB_LEN  = PREFS_V1_OFF_CRC + 4 /* 28 */
};

/* Byte offsets inside the 16-byte field block at PREFS_OFF_FIELDS. */
enum {
    PREFS_F_LANG = 0,
    PREFS_F_LARGE_TYPE = 1,
    PREFS_F_REDUCE_MOTION = 2,
    PREFS_F_AOD_ENABLED = 3,
    PREFS_F_BRIGHTNESS = 4,
    PREFS_F_SOUND_ON = 5,
    PREFS_F_SOUND_VOLUME = 6,
    PREFS_F_SOUND_TONE = 7,
    PREFS_F_ADAPTIVE_CHIME = 8,
    PREFS_F_HAPTICS_ON = 9,
    PREFS_F_HAPTICS_STRENGTH = 10,
    PREFS_F_DND = 11,
    PREFS_F_FACE_DND = 12,
    PREFS_F_ACCENT_THEME = 13,
    PREFS_F_SHOW_30D = 14,
    PREFS_F_DEFAULT_LENS = 15,
    PREFS_F_COUNT = 16
};

_Static_assert((int)PREFS_F_COUNT == (int)PREFS_FIELDS_LEN,
               "prefs field table mismatch");
_Static_assert(AV_PREFS_BLOB_LEN == 32, "prefs v2 blob layout changed");
_Static_assert(AV_PREFS_V1_BLOB_LEN == 28, "prefs v1 blob layout changed");
_Static_assert((int)PREFS_OFF_RESERVED == 24 &&
               (int)PREFS_OFF_CRC == 28,
               "prefs v2 reserved/CRC offsets changed");

/* Legal ranges mirror the values enforced by av_ui_state.c. */
enum {
    PREFS_BRIGHTNESS_MIN = 20,
    PREFS_BRIGHTNESS_MAX = 100,
    PREFS_VOLUME_MIN     = 20,
    PREFS_VOLUME_MAX     = 100,
    PREFS_ACCENT_MIN     = 0,
    PREFS_ACCENT_MAX     = 4,
    PREFS_LENS_MIN       = 0,
    PREFS_LENS_MAX       = 2
};

/* ------------------------------------------------------------------------- */
/* Encoding helpers                                                          */
/* ------------------------------------------------------------------------- */
static uint8_t clamp_u8(int v, int lo, int hi)
{
    if (v < lo) {
        return (uint8_t)lo;
    }
    if (v > hi) {
        return (uint8_t)hi;
    }
    return (uint8_t)v;
}

static uint8_t bool_to_u8(bool v)
{
    return v ? 1u : 0u;
}

static bool u8_to_bool(uint8_t v)
{
    return v != 0u;
}

static void put_u32_le(uint8_t *p, uint32_t v)
{
    p[0] = (uint8_t)(v & 0xFFu);
    p[1] = (uint8_t)((v >> 8) & 0xFFu);
    p[2] = (uint8_t)((v >> 16) & 0xFFu);
    p[3] = (uint8_t)((v >> 24) & 0xFFu);
}

static uint32_t get_u32_le(const uint8_t *p)
{
    return (uint32_t)p[0] |
           ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) |
           ((uint32_t)p[3] << 24);
}

static uint32_t prefs_crc32(const uint8_t *data, size_t len)
{
    uint32_t crc = 0xFFFFFFFFu;
    for (size_t i = 0; i < len; ++i) {
        crc ^= (uint32_t)data[i];
        for (int bit = 0; bit < 8; ++bit) {
            if ((crc & 1u) != 0u) {
                crc = (crc >> 1) ^ 0xEDB88320u;
            } else {
                crc >>= 1;
            }
        }
    }
    return crc ^ 0xFFFFFFFFu;
}

/* Pack the persisted preference subset from ui into a 32-byte v2 blob. */
static void prefs_encode(const av_ui_state_t *ui, uint8_t *out)
{
    for (size_t i = 0; i < (size_t)AV_PREFS_BLOB_LEN; ++i) {
        out[i] = 0u;
    }
    put_u32_le(out + PREFS_OFF_MAGIC, AV_PREFS_MAGIC);
    put_u32_le(out + PREFS_OFF_VERSION, AV_PREFS_VERSION);

    uint8_t *f = out + PREFS_OFF_FIELDS;
    f[PREFS_F_LANG] = clamp_u8((int)ui->lang, 0, 1);
    f[PREFS_F_LARGE_TYPE] = bool_to_u8(ui->large_type);
    f[PREFS_F_REDUCE_MOTION] = bool_to_u8(ui->reduce_motion);
    f[PREFS_F_AOD_ENABLED] = bool_to_u8(ui->aod_enabled);
    f[PREFS_F_BRIGHTNESS] = clamp_u8(ui->brightness,
                                     PREFS_BRIGHTNESS_MIN, PREFS_BRIGHTNESS_MAX);
    f[PREFS_F_SOUND_ON] = bool_to_u8(ui->sound_on);
    f[PREFS_F_SOUND_VOLUME] = clamp_u8(ui->sound_volume,
                                       PREFS_VOLUME_MIN, PREFS_VOLUME_MAX);
    f[PREFS_F_SOUND_TONE] = clamp_u8(ui->sound_tone, 0, 1);
    f[PREFS_F_ADAPTIVE_CHIME] = bool_to_u8(ui->adaptive_chime);
    f[PREFS_F_HAPTICS_ON] = bool_to_u8(ui->haptics_on);
    f[PREFS_F_HAPTICS_STRENGTH] = clamp_u8(ui->haptics_strength, 0, 1);
    f[PREFS_F_DND] = bool_to_u8(ui->dnd);
    f[PREFS_F_FACE_DND] = bool_to_u8(ui->face_dnd);
    f[PREFS_F_ACCENT_THEME] = clamp_u8(ui->accent_theme,
                                       PREFS_ACCENT_MIN, PREFS_ACCENT_MAX);
    f[PREFS_F_SHOW_30D] = bool_to_u8(ui->show_30d);
    f[PREFS_F_DEFAULT_LENS] = clamp_u8(ui->default_lens,
                                       PREFS_LENS_MIN, PREFS_LENS_MAX);

    /* Reserved bytes 24..27 are already zero and covered by the CRC. */
    put_u32_le(out + PREFS_OFF_CRC,
               prefs_crc32(out, (size_t)PREFS_OFF_CRC));
}

/*
 * Validate a 28-byte v1 blob and restore the original 13 fields; the v2-only
 * fields are set to their defaults.  Returns true on success.
 */
static bool prefs_decode_v1(const uint8_t *blob, av_ui_state_t *ui)
{
    if (get_u32_le(blob + PREFS_OFF_MAGIC) != AV_PREFS_MAGIC) {
        return false;
    }
    if (get_u32_le(blob + PREFS_OFF_VERSION) != AV_PREFS_VERSION_LEGACY) {
        return false;
    }
    for (size_t i = 0; i < (size_t)PREFS_V1_RESERVED_LEN; ++i) {
        if (blob[PREFS_V1_OFF_RESERVED + i] != 0u) {
            return false;
        }
    }
    if (get_u32_le(blob + PREFS_V1_OFF_CRC) !=
        prefs_crc32(blob, (size_t)PREFS_V1_OFF_CRC)) {
        return false;
    }

    const uint8_t *f = blob + PREFS_OFF_FIELDS;

    /* Clamp/normalize every field into locals before touching *ui. */
    av_ui_lang_t lang = (av_ui_lang_t)clamp_u8(f[PREFS_F_LANG], 0, 1);
    bool large_type = u8_to_bool(f[PREFS_F_LARGE_TYPE]);
    bool reduce_motion = u8_to_bool(f[PREFS_F_REDUCE_MOTION]);
    bool aod_enabled = u8_to_bool(f[PREFS_F_AOD_ENABLED]);
    int brightness = (int)clamp_u8(f[PREFS_F_BRIGHTNESS],
                                   PREFS_BRIGHTNESS_MIN, PREFS_BRIGHTNESS_MAX);
    bool sound_on = u8_to_bool(f[PREFS_F_SOUND_ON]);
    int sound_volume = (int)clamp_u8(f[PREFS_F_SOUND_VOLUME],
                                     PREFS_VOLUME_MIN, PREFS_VOLUME_MAX);
    int sound_tone = (int)clamp_u8(f[PREFS_F_SOUND_TONE], 0, 1);
    bool adaptive_chime = u8_to_bool(f[PREFS_F_ADAPTIVE_CHIME]);
    bool haptics_on = u8_to_bool(f[PREFS_F_HAPTICS_ON]);
    int haptics_strength = (int)clamp_u8(f[PREFS_F_HAPTICS_STRENGTH], 0, 1);
    bool dnd = u8_to_bool(f[PREFS_F_DND]);
    bool face_dnd = u8_to_bool(f[PREFS_F_FACE_DND]);

    /* Commit only the persisted preference fields. */
    ui->lang = lang;
    ui->large_type = large_type;
    ui->reduce_motion = reduce_motion;
    ui->aod_enabled = aod_enabled;
    ui->brightness = brightness;
    ui->sound_on = sound_on;
    ui->sound_volume = sound_volume;
    ui->sound_tone = sound_tone;
    ui->adaptive_chime = adaptive_chime;
    ui->haptics_on = haptics_on;
    ui->haptics_strength = haptics_strength;
    ui->dnd = dnd;
    ui->face_dnd = face_dnd;
    /* v1 blobs predate these fields: migrate to their documented defaults. */
    ui->accent_theme = 0;
    ui->show_30d = true;
    ui->default_lens = 0;
    return true;
}

/*
 * Validate a 32-byte v2 blob and, only if every header/integrity check passes,
 * assign the clamped persisted subset into *ui.  Returns true on success.
 * Transient fields (screen/tab/hub_row/subpage/sub_row/power/battery_demo/lens)
 * are never read or written here.
 */
static bool prefs_decode_v2(const uint8_t *blob, av_ui_state_t *ui)
{
    if (get_u32_le(blob + PREFS_OFF_MAGIC) != AV_PREFS_MAGIC) {
        return false;
    }
    if (get_u32_le(blob + PREFS_OFF_VERSION) != AV_PREFS_VERSION) {
        return false;
    }
    for (size_t i = 0; i < (size_t)PREFS_RESERVED_LEN; ++i) {
        if (blob[PREFS_OFF_RESERVED + i] != 0u) {
            return false;
        }
    }
    if (get_u32_le(blob + PREFS_OFF_CRC) !=
        prefs_crc32(blob, (size_t)PREFS_OFF_CRC)) {
        return false;
    }

    const uint8_t *f = blob + PREFS_OFF_FIELDS;

    /* Clamp/normalize every field into locals before touching *ui. */
    av_ui_lang_t lang = (av_ui_lang_t)clamp_u8(f[PREFS_F_LANG], 0, 1);
    bool large_type = u8_to_bool(f[PREFS_F_LARGE_TYPE]);
    bool reduce_motion = u8_to_bool(f[PREFS_F_REDUCE_MOTION]);
    bool aod_enabled = u8_to_bool(f[PREFS_F_AOD_ENABLED]);
    int brightness = (int)clamp_u8(f[PREFS_F_BRIGHTNESS],
                                   PREFS_BRIGHTNESS_MIN, PREFS_BRIGHTNESS_MAX);
    bool sound_on = u8_to_bool(f[PREFS_F_SOUND_ON]);
    int sound_volume = (int)clamp_u8(f[PREFS_F_SOUND_VOLUME],
                                     PREFS_VOLUME_MIN, PREFS_VOLUME_MAX);
    int sound_tone = (int)clamp_u8(f[PREFS_F_SOUND_TONE], 0, 1);
    bool adaptive_chime = u8_to_bool(f[PREFS_F_ADAPTIVE_CHIME]);
    bool haptics_on = u8_to_bool(f[PREFS_F_HAPTICS_ON]);
    int haptics_strength = (int)clamp_u8(f[PREFS_F_HAPTICS_STRENGTH], 0, 1);
    bool dnd = u8_to_bool(f[PREFS_F_DND]);
    bool face_dnd = u8_to_bool(f[PREFS_F_FACE_DND]);
    int accent_theme = (int)clamp_u8(f[PREFS_F_ACCENT_THEME],
                                     PREFS_ACCENT_MIN, PREFS_ACCENT_MAX);
    bool show_30d = u8_to_bool(f[PREFS_F_SHOW_30D]);
    int default_lens = (int)clamp_u8(f[PREFS_F_DEFAULT_LENS],
                                     PREFS_LENS_MIN, PREFS_LENS_MAX);

    /* Commit only the persisted preference fields. */
    ui->lang = lang;
    ui->large_type = large_type;
    ui->reduce_motion = reduce_motion;
    ui->aod_enabled = aod_enabled;
    ui->brightness = brightness;
    ui->sound_on = sound_on;
    ui->sound_volume = sound_volume;
    ui->sound_tone = sound_tone;
    ui->adaptive_chime = adaptive_chime;
    ui->haptics_on = haptics_on;
    ui->haptics_strength = haptics_strength;
    ui->dnd = dnd;
    ui->face_dnd = face_dnd;
    ui->accent_theme = accent_theme;
    ui->show_30d = show_30d;
    ui->default_lens = default_lens;
    return true;
}

static bool prefs_decode(const uint8_t *blob, size_t len, av_ui_state_t *ui)
{
    if (blob == NULL || ui == NULL) {
        return false;
    }
    if (len == (size_t)AV_PREFS_V1_BLOB_LEN) {
        return prefs_decode_v1(blob, ui);
    }
    if (len == (size_t)AV_PREFS_BLOB_LEN) {
        return prefs_decode_v2(blob, ui);
    }
    return false;
}

/*
 * Ensure the default "nvs" partition is initialized.  ESP-IDF's
 * nvs_flash_init() returns ESP_OK immediately when the partition has already
 * been initialized (e.g. by the framework or Vibe Mode), so no separate
 * "already initialized" flag is needed.  Never erase on failure: a full or
 * newer-version partition is left untouched so other owners can deal with it.
 */
static bool prefs_nvs_ready(void)
{
    return nvs_flash_init() == ESP_OK;
}

/* ------------------------------------------------------------------------- */
/* Public API (device)                                                       */
/* ------------------------------------------------------------------------- */
void av_prefs_load(av_ui_state_t *ui)
{
    if (!ui) {
        return;
    }
    if (!prefs_nvs_ready()) {
        return;
    }

    nvs_handle_t handle = 0;
    if (nvs_open(AV_PREFS_NAMESPACE, NVS_READONLY, &handle) != ESP_OK) {
        /* Namespace not created yet (first boot) or NVS not readable. */
        return;
    }

    /* Buffer is sized for v2; nvs_get_blob reports the stored (v1 or v2)
     * length in len, and v1 blobs fit in the leading 28 bytes. */
    uint8_t blob[AV_PREFS_BLOB_LEN] = {0};
    size_t len = sizeof(blob);
    esp_err_t err = nvs_get_blob(handle, AV_PREFS_KEY, blob, &len);
    nvs_close(handle);

    if (err != ESP_OK) {
        /* Missing key or read error. */
        return;
    }
    if (len != (size_t)AV_PREFS_V1_BLOB_LEN &&
        len != (size_t)AV_PREFS_BLOB_LEN) {
        /* Oversized blob or some other layout: keep current state. */
        return;
    }
    (void)prefs_decode(blob, len, ui);
}

void av_prefs_save(const av_ui_state_t *ui)
{
    if (!ui) {
        return;
    }
    if (!prefs_nvs_ready()) {
        return;
    }

    uint8_t blob[AV_PREFS_BLOB_LEN];
    prefs_encode(ui, blob);

    nvs_handle_t handle = 0;
    if (nvs_open(AV_PREFS_NAMESPACE, NVS_READWRITE, &handle) != ESP_OK) {
        return;
    }
    esp_err_t err = nvs_set_blob(handle, AV_PREFS_KEY, blob, sizeof(blob));
    if (err == ESP_OK) {
        err = nvs_commit(handle);
    }
    nvs_close(handle);
    (void)err; /* Fire-and-forget: storage errors are non-fatal and silent. */
}

#else /* !defined(ESP_PLATFORM) */

/* Host simulator: preferences are not persisted; both calls are no-ops. */
void av_prefs_load(av_ui_state_t *ui)
{
    (void)ui;
}

void av_prefs_save(const av_ui_state_t *ui)
{
    (void)ui;
}

#endif /* defined(ESP_PLATFORM) */
