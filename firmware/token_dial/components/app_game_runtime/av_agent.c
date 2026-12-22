// SPDX-License-Identifier: Apache-2.0
/*
 * Token Dial v1.0 AGENT DECK state + RPC (av_agent.h implementation).
 *
 * Device (ESP_PLATFORM): registers ESP-Iris RPC handlers for service 0x2001
 * methods 5 (AGENT_SYNC/AGS1) and 6 (AGENT_POLL/AGP1), coexisting with
 * av_live (method 1), av_remote (methods 2..4) and av_voice (methods 7..9).
 * Only one writer (the Iris RPC task) builds snapshots: it fills the inactive
 * buffer of a static double buffer and swaps a single active pointer plus
 * selection/action scalars under a short portMUX critical section. Readers
 * use av_agent_snapshot() lock-free on the immutable active snapshot.
 *
 * Host: no IDF or ESP-Iris headers/symbols. av_agent_init() resets test
 * state and shutdown is a no-op; the protocol/state logic is identical.
 */
#include "av_agent.h"

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#include "av_voice.h"

#if defined(ESP_PLATFORM)
#include "esp_err.h"
#include "esp_iris.h"
#include "freertos/FreeRTOS.h"
#endif

/* ------------------------------------------------------------------------- */
/* Compile-time layout checks                                                */
/* ------------------------------------------------------------------------- */
enum {
    AGENT_VERSION = 1,
    AGENT_FLAG_MASK = 0x03,
    AGENT_ENTRY_FLAG_MASK = 0x01,
    AGENT_STATUS_MAX = 3,
    AGENT_SECONDS_PER_DAY = 86400
};

_Static_assert(AV_AGENT_POLL_SIZE == 32U, "AGP1 must stay 32 bytes");
_Static_assert(AV_AGENT_SYNC_HEADER_SIZE == 16U, "AGS1 header is 16 bytes");
_Static_assert(AV_AGENT_SYNC_ENTRY_SIZE == 16U, "AGS1 entry is 16 bytes");
_Static_assert(AV_AGENT_MAX_TITLE_BYTES == 800U, "max title bitmap bytes");
_Static_assert(AV_AGENT_TITLE_ARENA_SIZE ==
                   AV_AGENT_MAX_ENTRIES * AV_AGENT_MAX_TITLE_BYTES,
               "title arena must hold four maximum bitmaps");

/* ------------------------------------------------------------------------- */
/* RPC request descriptor                                                    */
/* ------------------------------------------------------------------------- */
#if defined(ESP_PLATFORM)
typedef esp_iris_rpc_request_t agent_rpc_request_t;
#else
typedef struct {
    uint16_t service_id;
    uint16_t method_id;
    uint32_t request_id;
    uint32_t deadline_ms;
    const uint8_t *payload;
    size_t payload_size;
} agent_rpc_request_t;
#endif

/* ------------------------------------------------------------------------- */
/* Static state (small scalars + two snapshot buffers, no heap)              */
/* ------------------------------------------------------------------------- */
static av_agent_snapshot_t s_snapshots[2];
static const av_agent_snapshot_t *volatile s_active_snapshot =
    &s_snapshots[0];
static uint32_t s_last_sync_seq;
static int s_selected;
static uint32_t s_action_seq;
static uint8_t s_action_code;
static uint8_t s_action_index;

/* AGC1 reassembly buffer; only the single RPC task writes it. A partial chunk
 * sequence never touches the committed snapshot until the final chunk passes
 * full AGS1 validation. A new offset-0 chunk discards an abandoned sequence. */
static uint8_t s_sync_assembly[AV_AGENT_MAX_SYNC_SIZE];
static uint16_t s_sync_assembly_total;
static uint16_t s_sync_assembly_used;

#if defined(ESP_PLATFORM)
static portMUX_TYPE s_lock = portMUX_INITIALIZER_UNLOCKED;
static const uint16_t s_methods[2] = {
    AV_AGENT_METHOD_SYNC,
    AV_AGENT_METHOD_POLL
};
static bool s_registered[2];

#define AGENT_LOCK()   do { taskENTER_CRITICAL(&s_lock); } while (0)
#define AGENT_UNLOCK() do { taskEXIT_CRITICAL(&s_lock); } while (0)
#else
#define AGENT_LOCK()   ((void)0)
#define AGENT_UNLOCK() ((void)0)
#endif

/* ------------------------------------------------------------------------- */
/* Little-endian + clamping helpers                                          */
/* ------------------------------------------------------------------------- */
static uint16_t agent_get_u16le(const uint8_t *p)
{
    return (uint16_t)((uint16_t)p[0] | ((uint16_t)p[1] << 8));
}

static uint32_t agent_get_u32le(const uint8_t *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static void agent_put_u32le(uint8_t *p, uint32_t value)
{
    p[0] = (uint8_t)(value & 0xFFu);
    p[1] = (uint8_t)((value >> 8) & 0xFFu);
    p[2] = (uint8_t)((value >> 16) & 0xFFu);
    p[3] = (uint8_t)((value >> 24) & 0xFFu);
}

static int agent_clamp_selected(int selected, int count)
{
    if (count <= 0) {
        return 0;
    }
    if (selected < 0) {
        return 0;
    }
    if (selected >= count) {
        return count - 1;
    }
    return selected;
}

/* ------------------------------------------------------------------------- */
/* AGS1 validation (pure; commits nothing)                                   */
/* ------------------------------------------------------------------------- */
typedef struct {
    uint8_t status;
    uint8_t flags;
    uint8_t children_running;
    uint8_t children_total;
    uint32_t updated_unix;
    uint16_t title_w;
    uint16_t title_h;
    uint32_t bitmap_offset;
    uint32_t bitmap_bytes;
} agent_entry_meta_t;

typedef struct {
    uint8_t count;
    uint8_t flags;
    uint32_t sync_seq;
    uint32_t updated_unix;
    uint32_t bitmap_total;
    agent_entry_meta_t entries[AV_AGENT_MAX_ENTRIES];
} agent_sync_meta_t;

static uint8_t agent_validate_sync(const uint8_t *data, size_t len,
                                   agent_sync_meta_t *meta)
{
    if (data == NULL || meta == NULL) {
        return (uint8_t)AV_AGENT_RPC_REJECTED;
    }
    if (len < (size_t)AV_AGENT_SYNC_HEADER_SIZE ||
        len > (size_t)AV_AGENT_MAX_SYNC_SIZE) {
        return (uint8_t)AV_AGENT_RPC_REJECTED;
    }
    if (data[0] != 'A' || data[1] != 'G' || data[2] != 'S' ||
        data[3] != '1') {
        return (uint8_t)AV_AGENT_RPC_REJECTED;
    }
    if (data[4] != (uint8_t)AGENT_VERSION) {
        return (uint8_t)AV_AGENT_RPC_REJECTED;
    }
    uint8_t count = data[5];
    if (count > (uint8_t)AV_AGENT_MAX_ENTRIES) {
        return (uint8_t)AV_AGENT_RPC_REJECTED;
    }
    uint8_t flags = data[6];
    if ((flags & (uint8_t)~AGENT_FLAG_MASK) != 0u) {
        return (uint8_t)AV_AGENT_RPC_REJECTED;
    }
    if (data[7] != 0u) {
        return (uint8_t)AV_AGENT_RPC_REJECTED;
    }
    uint32_t sync_seq = agent_get_u32le(data + 8);
    if (sync_seq == 0u) {
        return (uint8_t)AV_AGENT_RPC_REJECTED;
    }
    size_t entries_bytes =
        (size_t)count * (size_t)AV_AGENT_SYNC_ENTRY_SIZE;
    size_t header_and_entries =
        (size_t)AV_AGENT_SYNC_HEADER_SIZE + entries_bytes;
    if (len < header_and_entries) {
        return (uint8_t)AV_AGENT_RPC_REJECTED;
    }

    memset(meta, 0, sizeof(*meta));
    meta->count = count;
    meta->flags = flags;
    meta->sync_seq = sync_seq;
    meta->updated_unix = agent_get_u32le(data + 12);

    uint32_t offset = (uint32_t)header_and_entries;
    for (uint32_t i = 0u; i < (uint32_t)count; ++i) {
        const uint8_t *e = data + (size_t)AV_AGENT_SYNC_HEADER_SIZE +
                           (size_t)i * (size_t)AV_AGENT_SYNC_ENTRY_SIZE;
        uint8_t status = e[0];
        uint8_t eflags = e[1];
        if (status > (uint8_t)AGENT_STATUS_MAX) {
            return (uint8_t)AV_AGENT_RPC_REJECTED;
        }
        if ((eflags & (uint8_t)~AGENT_ENTRY_FLAG_MASK) != 0u) {
            return (uint8_t)AV_AGENT_RPC_REJECTED;
        }
        if (e[12] != 0u || e[13] != 0u || e[14] != 0u || e[15] != 0u) {
            return (uint8_t)AV_AGENT_RPC_REJECTED;
        }
        uint16_t tw = agent_get_u16le(e + 8);
        uint16_t th = agent_get_u16le(e + 10);
        if (tw > (uint16_t)AV_AGENT_MAX_TITLE_W ||
            th > (uint16_t)AV_AGENT_MAX_TITLE_H) {
            return (uint8_t)AV_AGENT_RPC_REJECTED;
        }
        uint32_t bitmap_bytes = 0u;
        if ((eflags & (uint8_t)AV_AGENT_ENTRY_FLAG_HAS_TITLE) != 0u) {
            bitmap_bytes = (uint32_t)(((uint32_t)tw + 7u) / 8u) *
                           (uint32_t)th;
        }
        if (offset > (uint32_t)AV_AGENT_MAX_SYNC_SIZE ||
            bitmap_bytes > (uint32_t)AV_AGENT_MAX_SYNC_SIZE - offset) {
            return (uint8_t)AV_AGENT_RPC_REJECTED;
        }
        agent_entry_meta_t *m = &meta->entries[i];
        m->status = status;
        m->flags = eflags;
        m->children_running = e[2];
        m->children_total = e[3];
        m->updated_unix = agent_get_u32le(e + 4);
        m->title_w = tw;
        m->title_h = th;
        m->bitmap_offset = offset;
        m->bitmap_bytes = bitmap_bytes;
        offset += bitmap_bytes;
    }
    if ((size_t)offset != len) {
        return (uint8_t)AV_AGENT_RPC_REJECTED;
    }
    uint32_t bitmap_total = offset - (uint32_t)header_and_entries;
    if (bitmap_total > (uint32_t)AV_AGENT_TITLE_ARENA_SIZE) {
        return (uint8_t)AV_AGENT_RPC_REJECTED;
    }
    meta->bitmap_total = bitmap_total;
    return (uint8_t)AV_AGENT_RPC_OK;
}

static void agent_reset_sync_assembly(void)
{
    s_sync_assembly_total = 0u;
    s_sync_assembly_used = 0u;
}

static uint8_t agent_apply_sync_chunk(const uint8_t *data, size_t len)
{
    if (data == NULL ||
        len < (size_t)AV_AGENT_SYNC_CHUNK_HEADER_SIZE ||
        len > (size_t)AV_AGENT_MAX_SYNC_SIZE) {
        agent_reset_sync_assembly();
        return (uint8_t)AV_AGENT_RPC_REJECTED;
    }
    if (data[0] != 'A' || data[1] != 'G' || data[2] != 'C' ||
        data[3] != '1' || data[4] != (uint8_t)AGENT_VERSION ||
        data[5] != 0u || data[10] != 0u || data[11] != 0u) {
        agent_reset_sync_assembly();
        return (uint8_t)AV_AGENT_RPC_REJECTED;
    }
    uint16_t total = agent_get_u16le(data + 6);
    uint16_t offset = agent_get_u16le(data + 8);
    size_t chunk_len = len - (size_t)AV_AGENT_SYNC_CHUNK_HEADER_SIZE;
    if (total == 0u || total > (uint16_t)AV_AGENT_MAX_SYNC_SIZE ||
        chunk_len == 0u || offset > total ||
        chunk_len > (size_t)total - (size_t)offset) {
        agent_reset_sync_assembly();
        return (uint8_t)AV_AGENT_RPC_REJECTED;
    }
    if (offset == 0u) {
        s_sync_assembly_total = total;
        s_sync_assembly_used = 0u;
    } else if (s_sync_assembly_total != total ||
               s_sync_assembly_used != offset) {
        agent_reset_sync_assembly();
        return (uint8_t)AV_AGENT_RPC_REJECTED;
    }
    memcpy(s_sync_assembly + offset,
           data + (size_t)AV_AGENT_SYNC_CHUNK_HEADER_SIZE, chunk_len);
    s_sync_assembly_used = (uint16_t)(offset + chunk_len);
    if (s_sync_assembly_used < total) {
        return (uint8_t)AV_AGENT_RPC_OK;
    }
    uint8_t status = av_agent_apply_sync(s_sync_assembly, (size_t)total);
    agent_reset_sync_assembly();
    return status;
}

static uint8_t agent_apply_sync_request(const uint8_t *data, size_t len)
{
    if (data == NULL || len < 4u) {
        agent_reset_sync_assembly();
        return (uint8_t)AV_AGENT_RPC_REJECTED;
    }
    if (data[0] == 'A' && data[1] == 'G' && data[2] == 'C' && data[3] == '1') {
        return agent_apply_sync_chunk(data, len);
    }
    agent_reset_sync_assembly();
    if (data[0] == 'A' && data[1] == 'G' && data[2] == 'S' && data[3] == '1') {
        return av_agent_apply_sync(data, len);
    }
    return (uint8_t)AV_AGENT_RPC_REJECTED;
}

/* ------------------------------------------------------------------------- */
/* Public host-test entry: apply AGENT_SYNC                                  */
/* ------------------------------------------------------------------------- */
uint8_t av_agent_apply_sync(const uint8_t *data, size_t len)
{
    agent_sync_meta_t meta;
    if (agent_validate_sync(data, len, &meta) != (uint8_t)AV_AGENT_RPC_OK) {
        return (uint8_t)AV_AGENT_RPC_REJECTED;
    }

    /* Single-writer design: only the RPC task calls apply_sync, so the
     * inactive buffer cannot be observed by readers while it is filled. */
    const av_agent_snapshot_t *active = s_active_snapshot;
    av_agent_snapshot_t *inactive =
        (active == &s_snapshots[0]) ? &s_snapshots[1] : &s_snapshots[0];

    memset(inactive, 0, sizeof(*inactive));
    inactive->valid = 1u;
    inactive->count = meta.count;
    inactive->flags = meta.flags;
    inactive->reserved = 0u;
    inactive->sync_seq = meta.sync_seq;
    inactive->updated_unix = meta.updated_unix;

    uint32_t arena_off = 0u;
    for (uint32_t i = 0u; i < (uint32_t)meta.count; ++i) {
        const agent_entry_meta_t *m = &meta.entries[i];
        av_agent_entry_t *out = &inactive->entries[i];
        out->status = m->status;
        out->flags = m->flags;
        out->children_running = m->children_running;
        out->children_total = m->children_total;
        out->updated_unix = m->updated_unix;
        out->title_w = m->title_w;
        out->title_h = m->title_h;
        out->title_bytes = 0u;
        out->title_bitmap = NULL;
        if ((m->flags & (uint8_t)AV_AGENT_ENTRY_FLAG_HAS_TITLE) != 0u &&
            m->bitmap_bytes > 0u) {
            if (arena_off > (uint32_t)AV_AGENT_TITLE_ARENA_SIZE ||
                m->bitmap_bytes >
                    (uint32_t)AV_AGENT_TITLE_ARENA_SIZE - arena_off) {
                /* Defensive: validation already bounded the total. */
                return (uint8_t)AV_AGENT_RPC_REJECTED;
            }
            memcpy(inactive->title_data + arena_off,
                   data + (size_t)m->bitmap_offset, m->bitmap_bytes);
            out->title_bitmap = inactive->title_data + arena_off;
            out->title_bytes = m->bitmap_bytes;
            arena_off += m->bitmap_bytes;
        }
    }

    bool accepted = false;
    AGENT_LOCK();
    if (meta.sync_seq > s_last_sync_seq) {
        s_last_sync_seq = meta.sync_seq;
        s_selected = agent_clamp_selected(s_selected, (int)meta.count);
        s_active_snapshot = inactive;
        accepted = true;
    }
    AGENT_UNLOCK();
    return accepted ? (uint8_t)AV_AGENT_RPC_OK
                    : (uint8_t)AV_AGENT_RPC_REJECTED;
}

/* ------------------------------------------------------------------------- */
/* Selection + action API                                                    */
/* ------------------------------------------------------------------------- */
const av_agent_snapshot_t *av_agent_snapshot(void)
{
    return s_active_snapshot;
}

int av_agent_count(void)
{
    const av_agent_snapshot_t *snap = s_active_snapshot;
    if (snap == NULL) {
        return 0;
    }
    int count = (int)snap->count;
    if (count < 0) {
        return 0;
    }
    if (count > (int)AV_AGENT_MAX_ENTRIES) {
        return (int)AV_AGENT_MAX_ENTRIES;
    }
    return count;
}

int av_agent_selected(void)
{
    int selected = 0;
    int count = 0;
    AGENT_LOCK();
    const av_agent_snapshot_t *snap = s_active_snapshot;
    if (snap != NULL) {
        count = (int)snap->count;
        if (count > (int)AV_AGENT_MAX_ENTRIES) {
            count = (int)AV_AGENT_MAX_ENTRIES;
        }
    }
    selected = s_selected;
    AGENT_UNLOCK();
    return agent_clamp_selected(selected, count);
}

void av_agent_set_selected(int idx)
{
    AGENT_LOCK();
    int count = 0;
    const av_agent_snapshot_t *snap = s_active_snapshot;
    if (snap != NULL) {
        count = (int)snap->count;
        if (count > (int)AV_AGENT_MAX_ENTRIES) {
            count = (int)AV_AGENT_MAX_ENTRIES;
        }
    }
    s_selected = agent_clamp_selected(idx, count);
    AGENT_UNLOCK();
}

void av_agent_next(void)
{
    AGENT_LOCK();
    int count = 0;
    const av_agent_snapshot_t *snap = s_active_snapshot;
    if (snap != NULL) {
        count = (int)snap->count;
        if (count > (int)AV_AGENT_MAX_ENTRIES) {
            count = (int)AV_AGENT_MAX_ENTRIES;
        }
    }
    if (count <= 0) {
        s_selected = 0;
    } else if (s_selected < 0 || s_selected >= count) {
        s_selected = 0;
    } else {
        s_selected = (s_selected + 1) % count;
    }
    AGENT_UNLOCK();
}

bool av_agent_request_action(uint8_t code)
{
    if (code == 0u) {
        return false;
    }
    AGENT_LOCK();
    int count = 0;
    const av_agent_snapshot_t *snap = s_active_snapshot;
    if (snap != NULL) {
        count = (int)snap->count;
        if (count > (int)AV_AGENT_MAX_ENTRIES) {
            count = (int)AV_AGENT_MAX_ENTRIES;
        }
    }
    int selected = agent_clamp_selected(s_selected, count);
    s_action_code = code;
    s_action_index = (uint8_t)selected;
    s_action_seq++;
    AGENT_UNLOCK();
    return true;
}

/* ------------------------------------------------------------------------- */
/* AGP1 poll                                                                 */
/* ------------------------------------------------------------------------- */
void av_agent_poll(uint8_t out[AV_AGENT_POLL_SIZE])
{
    if (out == NULL) {
        return;
    }
    memset(out, 0, AV_AGENT_POLL_SIZE);
    out[0] = 'A';
    out[1] = 'G';
    out[2] = 'P';
    out[3] = '1';
    out[4] = (uint8_t)AGENT_VERSION;

    /* Voice getters own their own state/locks; call them outside ours. */
    uint8_t voice_flags = 0u;
    if (av_voice_recording()) {
        voice_flags |= (uint8_t)AV_AGENT_VOICE_FLAG_RECORDING;
    }
    if (av_voice_clip_ready()) {
        voice_flags |= (uint8_t)AV_AGENT_VOICE_FLAG_CLIP_READY;
    }
    uint32_t voice_len = av_voice_clip_len();
    uint32_t voice_seq = av_voice_voice_seq();

    uint8_t count = 0u;
    uint32_t sync_seq = 0u;
    int selected = 0;
    uint32_t action_seq = 0u;
    uint8_t action_code = 0u;
    uint8_t action_index = 0u;

    AGENT_LOCK();
    const av_agent_snapshot_t *snap = s_active_snapshot;
    if (snap != NULL) {
        count = snap->count;
        if (count > (uint8_t)AV_AGENT_MAX_ENTRIES) {
            count = (uint8_t)AV_AGENT_MAX_ENTRIES;
        }
        sync_seq = snap->sync_seq;
    }
    selected = s_selected;
    action_seq = s_action_seq;
    action_code = s_action_code;
    action_index = s_action_index;
    AGENT_UNLOCK();

    out[5] = voice_flags;
    out[6] = 0xFFu; /* no selection when empty */
    if (count > 0u) {
        selected = agent_clamp_selected(selected, (int)count);
        out[6] = (uint8_t)selected;
    }
    out[7] = count;
    agent_put_u32le(out + 8, sync_seq);
    agent_put_u32le(out + 12, action_seq);
    out[16] = action_code;
    out[17] = action_index;
    /* 18..19 reserved = 0 (from memset) */
    agent_put_u32le(out + 20, voice_len);
    agent_put_u32le(out + 24, voice_seq);
    /* 28..31 reserved = 0 (from memset) */
}

/* ------------------------------------------------------------------------- */
/* RPC handlers (exposed entries + device adapter)                           */
/* ------------------------------------------------------------------------- */
int av_agent_rpc_sync_handler(const void *request, uint8_t *response,
                              size_t response_capacity, size_t *response_size)
{
    if (response_size == NULL) {
        return -1;
    }
    *response_size = 0u;
    if (request == NULL) {
        return -1;
    }

    const agent_rpc_request_t *req =
        (const agent_rpc_request_t *)request;
    uint8_t status = (uint8_t)AV_AGENT_RPC_REJECTED;
    if (req->payload != NULL && req->payload_size > 0u) {
        status = agent_apply_sync_request(req->payload, req->payload_size);
    }
    if (response != NULL && response_capacity >= 1u) {
        response[0] = status;
        *response_size = 1u;
    }
    return 0;
}

int av_agent_rpc_poll_handler(const void *request, uint8_t *response,
                              size_t response_capacity, size_t *response_size)
{
    if (response_size == NULL) {
        return -1;
    }
    *response_size = 0u;
    if (request == NULL) {
        return -1;
    }

    const agent_rpc_request_t *req =
        (const agent_rpc_request_t *)request;
    if (req->payload_size != 0u) {
        return -1; /* AGENT_POLL request must be empty. */
    }
    uint8_t block[AV_AGENT_POLL_SIZE];
    av_agent_poll(block);
    if (response != NULL &&
        response_capacity >= (size_t)AV_AGENT_POLL_SIZE) {
        memcpy(response, block, sizeof(block));
        *response_size = (size_t)AV_AGENT_POLL_SIZE;
    }
    return 0;
}

/* ------------------------------------------------------------------------- */
/* Init / shutdown (device: ESP-Iris handlers; host: test reset)             */
/* ------------------------------------------------------------------------- */
static void agent_reset_state(void)
{
    memset(s_snapshots, 0, sizeof(s_snapshots));
    agent_reset_sync_assembly();
    AGENT_LOCK();
    s_active_snapshot = &s_snapshots[0];
    s_last_sync_seq = 0u;
    s_selected = 0;
    s_action_seq = 0u;
    s_action_code = 0u;
    s_action_index = 0u;
    AGENT_UNLOCK();
}

#if defined(ESP_PLATFORM)
static esp_err_t agent_iris_rpc_handler(const esp_iris_rpc_request_t *request,
                                        uint8_t *response,
                                        size_t response_capacity,
                                        size_t *response_size,
                                        void *user_ctx)
{
    (void)user_ctx;
    size_t written = 0u;
    int rc = -1;
    if (request != NULL) {
        if (request->method_id == (uint16_t)AV_AGENT_METHOD_SYNC) {
            rc = av_agent_rpc_sync_handler(request, response,
                                           response_capacity, &written);
        } else if (request->method_id == (uint16_t)AV_AGENT_METHOD_POLL) {
            rc = av_agent_rpc_poll_handler(request, response,
                                           response_capacity, &written);
        }
    }
    if (response_size != NULL) {
        *response_size = written;
    }
    return rc == 0 ? ESP_OK : ESP_ERR_INVALID_ARG;
}
#endif

void av_agent_init(void)
{
    agent_reset_state();
#if defined(ESP_PLATFORM)
    for (size_t i = 0u; i < sizeof(s_methods) / sizeof(s_methods[0]); ++i) {
        if (s_registered[i]) {
            continue;
        }
        /* Duplicate/already-registered, disabled Iris, table full, etc. are
         * non-fatal and silent (mirrors av_remote_init / av_live_init). */
        if (esp_iris_rpc_register(AV_AGENT_SERVICE_ID, s_methods[i],
                                  agent_iris_rpc_handler, NULL) == ESP_OK) {
            s_registered[i] = true;
        }
    }
#endif
}

void av_agent_shutdown(void)
{
#if defined(ESP_PLATFORM)
    for (size_t i = 0u; i < sizeof(s_methods) / sizeof(s_methods[0]); ++i) {
        if (!s_registered[i]) {
            continue;
        }
        esp_err_t err = esp_iris_rpc_unregister(AV_AGENT_SERVICE_ID,
                                                s_methods[i]);
        /* Keep the flag on busy (ESP_ERR_INVALID_STATE) so a later shutdown
         * can retry; every other result means the entry is gone or cannot
         * exist (mirrors av_remote_shutdown / av_live_shutdown). */
        if (err != ESP_ERR_INVALID_STATE) {
            s_registered[i] = false;
        }
    }
#else
    /* Host: no ESP-Iris RPC service to unregister. */
#endif
}
