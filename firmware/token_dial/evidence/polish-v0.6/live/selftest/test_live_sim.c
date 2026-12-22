/* Device-branch host simulation for av_live.c compiled with -DESP_PLATFORM
 * against stubbed esp_iris.h / esp_err.h / freertos/FreeRTOS.h.
 * Covers registration lifecycle, RPC adapter roundtrip/status bytes, capacity
 * edges, deferred tick stamping, staleness and a writer/reader concurrency run
 * that exercises the portMUX critical section placement. */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <windows.h>

#include "av_live.h"
#include "esp_iris.h"

#define CHECK(cond) do { \
        if (!(cond)) { \
            fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
            exit(1); \
        } \
    } while (0)

enum {
    OFF_MAGIC = 0,
    OFF_VERSION = 4,
    OFF_PROVIDER = 6,
    OFF_PHASE = 7,
    OFF_HERO = 8,
    OFF_WEEK = 10,
    OFF_ETA = 12,
    OFF_OVERAGE = 14,
    OFF_AGE = 16,
    OFF_FLAGS = 18,
    OFF_RESET_SECONDS = 20,
    OFF_BATTERY = 24,
    OFF_RESERVED0 = 25,
    OFF_RESET_CLOCK = 26,
    OFF_WEEK_CLOCK = 34,
    OFF_SEQUENCE = 50,
    OFF_OBSERVED_UNIX = 54,
    OFF_RESERVED = 58
};

/* ------------------------------------------------------------------------- */
/* Stub ESP-Iris RPC registry                                                */
/* ------------------------------------------------------------------------- */
static esp_err_t g_reg_err;
static esp_err_t g_unreg_err;
static int g_reg_calls;
static int g_unreg_calls;
static uint16_t g_reg_service;
static uint16_t g_reg_method;
static uint16_t g_unreg_service;
static uint16_t g_unreg_method;
static esp_iris_rpc_handler_t g_handler;
static void *g_ctx = (void *)0x1;

static void stub_reset(void)
{
    g_reg_err = ESP_OK;
    g_unreg_err = ESP_OK;
    g_reg_calls = 0;
    g_unreg_calls = 0;
    g_reg_service = 0;
    g_reg_method = 0;
    g_unreg_service = 0;
    g_unreg_method = 0;
    g_handler = NULL;
    g_ctx = (void *)0x1;
}

esp_err_t esp_iris_rpc_register(uint16_t service_id, uint16_t method_id,
                                esp_iris_rpc_handler_t handler,
                                void *user_ctx)
{
    g_reg_calls++;
    g_reg_service = service_id;
    g_reg_method = method_id;
    if (g_reg_err == ESP_OK) {
        g_handler = handler;
        g_ctx = user_ctx;
    }
    return g_reg_err;
}

esp_err_t esp_iris_rpc_unregister(uint16_t service_id, uint16_t method_id)
{
    g_unreg_calls++;
    g_unreg_service = service_id;
    g_unreg_method = method_id;
    if (g_unreg_err == ESP_OK) {
        g_handler = NULL;
    }
    return g_unreg_err;
}

static esp_err_t call_rpc(const uint8_t *payload, size_t payload_size,
                          uint8_t *resp, size_t cap, size_t *out_size)
{
    esp_iris_rpc_request_t req = {
        .service_id = AV_LIVE_SERVICE_ID,
        .method_id = AV_LIVE_METHOD_ID,
        .request_id = 11u,
        .deadline_ms = 0u,
        .payload = payload,
        .payload_size = payload_size,
    };
    CHECK(g_handler != NULL);
    return g_handler(&req, resp, cap, out_size, NULL);
}

/* ------------------------------------------------------------------------- */
/* Packet builder                                                            */
/* ------------------------------------------------------------------------- */
static void put_u16(uint8_t *p, uint16_t v)
{
    p[0] = (uint8_t)(v & 0xFFu);
    p[1] = (uint8_t)((v >> 8) & 0xFFu);
}

static void put_i16(uint8_t *p, int16_t v)
{
    put_u16(p, (uint16_t)v);
}

static void put_u32(uint8_t *p, uint32_t v)
{
    p[0] = (uint8_t)(v & 0xFFu);
    p[1] = (uint8_t)((v >> 8) & 0xFFu);
    p[2] = (uint8_t)((v >> 16) & 0xFFu);
    p[3] = (uint8_t)((v >> 24) & 0xFFu);
}

static void put_i32(uint8_t *p, int32_t v)
{
    put_u32(p, (uint32_t)v);
}

static void put_str_field(uint8_t *p, size_t cap, const char *s)
{
    memset(p, 0, cap);
    size_t n = strlen(s);
    if (n >= cap) {
        n = cap - 1u;
    }
    memcpy(p, s, n);
}

static void make_packet(uint8_t buf[64], uint32_t seq)
{
    memset(buf, 0, 64u);
    memcpy(buf + OFF_MAGIC, "AVL1", 4u);
    put_u16(buf + OFF_VERSION, 1u);
    buf[OFF_PROVIDER] = (uint8_t)AV_PROVIDER_CODEX;
    buf[OFF_PHASE] = (uint8_t)AV_PHASE_PACE;
    put_i16(buf + OFF_HERO, 42);
    put_i16(buf + OFF_WEEK, 77);
    put_i16(buf + OFF_ETA, 15);
    put_i16(buf + OFF_OVERAGE, 0);
    put_i16(buf + OFF_AGE, 0);
    put_u16(buf + OFF_FLAGS, 1u);
    put_i32(buf + OFF_RESET_SECONDS, 300);
    buf[OFF_BATTERY] = 82;
    buf[OFF_RESERVED0] = 0;
    put_str_field(buf + OFF_RESET_CLOCK, 8u, "22:40");
    put_str_field(buf + OFF_WEEK_CLOCK, 16u, "MON 00:00");
    put_u32(buf + OFF_SEQUENCE, seq);
    put_u32(buf + OFF_OBSERVED_UNIX, 1700000000u);
}

/* ------------------------------------------------------------------------- */
/* Tests                                                                     */
/* ------------------------------------------------------------------------- */
static void test_registration_lifecycle(void)
{
    stub_reset();
    av_live_shutdown(); /* no-op before init */
    CHECK(g_unreg_calls == 0);

    av_live_init();
    CHECK(g_reg_calls == 1);
    CHECK(g_reg_service == AV_LIVE_SERVICE_ID);
    CHECK(g_reg_service == 0x2001u);
    CHECK(g_reg_method == AV_LIVE_METHOD_ID);
    CHECK(g_reg_method == 1u);
    CHECK(g_handler != NULL);
    CHECK(g_ctx == NULL);

    av_live_init(); /* repeat is idempotent, no second register call */
    CHECK(g_reg_calls == 1);

    av_live_shutdown();
    CHECK(g_unreg_calls == 1);
    CHECK(g_unreg_service == 0x2001u);
    CHECK(g_unreg_method == 1u);
    av_live_shutdown();
    CHECK(g_unreg_calls == 1);

    /* Registration failures are silent and do not claim ownership. */
    stub_reset();
    g_reg_err = ESP_ERR_INVALID_STATE;
    av_live_init();
    CHECK(g_reg_calls == 1);
    av_live_shutdown();
    CHECK(g_unreg_calls == 0);

    stub_reset();
    g_reg_err = ESP_ERR_NOT_SUPPORTED;
    av_live_init();
    CHECK(g_reg_calls == 1);
    av_live_shutdown();
    CHECK(g_unreg_calls == 0);

    stub_reset();
    g_reg_err = ESP_ERR_NO_MEM;
    av_live_init();
    CHECK(g_reg_calls == 1);
    av_live_shutdown();
    CHECK(g_unreg_calls == 0);

    /* Busy unregister (ESP_ERR_INVALID_STATE) keeps ownership for retry. */
    stub_reset();
    av_live_init();
    CHECK(g_reg_calls == 1 && g_handler != NULL);
    g_unreg_err = ESP_ERR_INVALID_STATE;
    av_live_shutdown();
    CHECK(g_unreg_calls == 1);
    g_unreg_err = ESP_OK;
    av_live_shutdown();
    CHECK(g_unreg_calls == 2);
    av_live_shutdown();
    CHECK(g_unreg_calls == 2);

    /* Re-init after a clean shutdown registers again. */
    av_live_init();
    CHECK(g_reg_calls == 2 && g_handler != NULL);
    puts("PASS device_registration_idempotent_and_silent_errors");
}

static void test_rpc_roundtrip_and_edges(void)
{
    uint8_t buf[64];
    uint8_t resp[8];
    size_t sz;
    esp_err_t err;
    av_game_view_t out;
    av_game_view_t before;

    /* Valid packet (first accepted sequence may be zero) via real signature. */
    make_packet(buf, 0u);
    put_i32(buf + OFF_RESET_SECONDS, 250);
    put_i16(buf + OFF_HERO, 58);
    memset(resp, 0xEE, sizeof(resp));
    sz = 99u;
    err = call_rpc(buf, 64u, resp, sizeof(resp), &sz);
    CHECK(err == ESP_OK);
    CHECK(sz == 1u && resp[0] == 0x00u && resp[1] == 0xEEu);
    /* RPC handler stamps on first loop observation: any runtime tick base. */
    CHECK(av_live_age_ticks(7000u) == 0u);
    CHECK(av_live_get_view(&out, 7030u));
    CHECK(out.hero_left_pct == 58);
    CHECK(out.reset_seconds == 249);

    /* Invalid magic: ESP_OK + status 0x01, live state untouched. */
    make_packet(buf, 1u);
    put_i32(buf + OFF_RESET_SECONDS, 999);
    buf[OFF_MAGIC] = 'Z';
    memset(resp, 0, sizeof(resp));
    err = call_rpc(buf, 64u, resp, sizeof(resp), &sz);
    CHECK(err == ESP_OK && sz == 1u && resp[0] == 0x01u);
    CHECK(av_live_get_view(&out, 7030u));
    CHECK(out.hero_left_pct == 58 && out.reset_seconds == 249);

    /* Wrong payload size / NULL payload are rejected (sequence not consumed). */
    make_packet(buf, 1u);
    err = call_rpc(buf, 63u, resp, sizeof(resp), &sz);
    CHECK(err == ESP_OK && sz == 1u && resp[0] == 0x01u);
    err = call_rpc(buf, 65u, resp, sizeof(resp), &sz);
    CHECK(err == ESP_OK && sz == 1u && resp[0] == 0x01u);
    err = call_rpc(NULL, 64u, resp, sizeof(resp), &sz);
    CHECK(err == ESP_OK && sz == 1u && resp[0] == 0x01u);
    CHECK(av_live_get_view(&out, 7030u));
    CHECK(out.hero_left_pct == 58);

    /* Capacity 0: safe, no byte written, *size = 0, packet still accepted. */
    make_packet(buf, 1u);
    put_i16(buf + OFF_HERO, 43);
    resp[0] = 0xABu;
    sz = 77u;
    err = call_rpc(buf, 64u, resp, 0u, &sz);
    CHECK(err == ESP_OK && sz == 0u && resp[0] == 0xABu);
    CHECK(av_live_get_view(&out, 8000u));
    CHECK(out.hero_left_pct == 43 && out.reset_seconds == 300);

    /* Invalid packet with capacity 0 then valid same sequence accepted. */
    make_packet(buf, 2u);
    buf[OFF_PHASE] = 9u;
    sz = 55u;
    err = call_rpc(buf, 64u, resp, 0u, &sz);
    CHECK(err == ESP_OK && sz == 0u);
    make_packet(buf, 2u);
    put_i16(buf + OFF_HERO, 59);
    err = call_rpc(buf, 64u, resp, sizeof(resp), &sz);
    CHECK(err == ESP_OK && sz == 1u && resp[0] == 0x00u);
    CHECK(av_live_get_view(&out, 8100u));
    CHECK(out.hero_left_pct == 59);

    /* NULL response buffer (capacity 0) is safe and still accepts. */
    make_packet(buf, 3u);
    put_i16(buf + OFF_HERO, 60);
    err = call_rpc(buf, 64u, NULL, 4u, &sz);
    CHECK(err == ESP_OK && sz == 0u);
    CHECK(av_live_get_view(&out, 8200u));
    CHECK(out.hero_left_pct == 60);

    /* Adapter tolerates NULL caller response_size. */
    make_packet(buf, 4u);
    put_i16(buf + OFF_HERO, 61);
    esp_iris_rpc_request_t req = {
        .service_id = AV_LIVE_SERVICE_ID,
        .method_id = AV_LIVE_METHOD_ID,
        .request_id = 5u,
        .deadline_ms = 10u,
        .payload = buf,
        .payload_size = 64u,
    };
    CHECK(g_handler(&req, resp, sizeof(resp), NULL, NULL) == ESP_OK);
    CHECK(av_live_get_view(&out, 8300u));
    CHECK(out.hero_left_pct == 61);

    /* Stale snapshot: out untouched; newer packet recovers. */
    make_packet(buf, 5u);
    put_i32(buf + OFF_RESET_SECONDS, 30);
    put_i16(buf + OFF_HERO, 62);
    err = call_rpc(buf, 64u, resp, sizeof(resp), &sz);
    CHECK(err == ESP_OK && sz == 1u && resp[0] == 0x00u);
    CHECK(av_live_get_view(&out, 9000u));
    CHECK(out.hero_left_pct == 62 && out.reset_seconds == 30);
    CHECK(av_live_get_view(&out, 9450u));
    CHECK(out.reset_seconds == 15);
    memset(&out, 0x5A, sizeof(out));
    before = out;
    CHECK(!av_live_get_view(&out, 9451u));
    CHECK(memcmp(&out, &before, sizeof(out)) == 0);
    CHECK(av_live_age_ticks(9451u) == 451u);

    make_packet(buf, 6u);
    put_i32(buf + OFF_RESET_SECONDS, 12);
    put_i16(buf + OFF_HERO, 63);
    err = call_rpc(buf, 64u, resp, sizeof(resp), &sz);
    CHECK(err == ESP_OK && sz == 1u && resp[0] == 0x00u);
    CHECK(av_live_get_view(&out, 9500u));
    CHECK(out.hero_left_pct == 63 && out.reset_seconds == 12);
    puts("PASS device_rpc_roundtrip_status_capacity_and_staleness");
}

/* ------------------------------------------------------------------------- */
/* Concurrency: RPC writer thread vs main-loop reader thread                 */
/* ------------------------------------------------------------------------- */
typedef struct {
    int failures;
    int accepted;
    int views;
} thread_ctx_t;

static volatile LONG g_writer_done;
static uint32_t g_concurrency_last_seq;
static thread_ctx_t g_writer_ctx;

static int view_invariant_ok(const av_game_view_t *v)
{
    if (v->hero_left_pct < 0 || v->hero_left_pct > 100) {
        return 0;
    }
    if (v->week_left_pct != v->hero_left_pct ||
        v->overage_pct != v->hero_left_pct ||
        v->age_minutes != v->hero_left_pct ||
        v->battery_soc != v->hero_left_pct ||
        v->eta_minutes != v->hero_left_pct * 10) {
        return 0;
    }
    if (v->demo) {
        return 0;
    }
    if (v->provider < AV_PROVIDER_CLAUDE || v->provider >= AV_PROVIDER_COUNT) {
        return 0;
    }
    if (v->phase < AV_PHASE_NORMAL || v->phase >= AV_PHASE_DEMO) {
        return 0;
    }
    if (v->reset_seconds < 0 || v->reset_seconds > 999) {
        return 0;
    }
    if (v->on_battery || v->charging) {
        return 0;
    }
    if (strcmp(v->reset_clock, "22:40") != 0 ||
        strcmp(v->week_reset_clock, "MON 00:00") != 0) {
        return 0;
    }
    return 1;
}

static DWORD WINAPI writer_thread(LPVOID arg)
{
    thread_ctx_t *ctx = (thread_ctx_t *)arg;
    const int iterations = 30000;
    for (int i = 0; i < iterations; ++i) {
        uint32_t seq = 1000000u + (uint32_t)i;
        uint8_t buf[64];
        uint8_t resp[4];
        size_t sz = 0u;
        make_packet(buf, seq);
        uint8_t hero = (uint8_t)(seq % 101u);
        buf[OFF_PROVIDER] = (uint8_t)(seq % 3u);
        buf[OFF_PHASE] = (uint8_t)(seq % 8u); /* excludes AV_PHASE_DEMO (8) */
        put_i16(buf + OFF_HERO, (int16_t)hero);
        put_i16(buf + OFF_WEEK, (int16_t)hero);
        put_i16(buf + OFF_ETA, (int16_t)(hero * 10u));
        put_i16(buf + OFF_OVERAGE, (int16_t)hero);
        put_i16(buf + OFF_AGE, (int16_t)hero);
        put_u16(buf + OFF_FLAGS, 1u);
        put_i32(buf + OFF_RESET_SECONDS, (int32_t)(100u + (seq % 900u)));
        buf[OFF_BATTERY] = hero;
        esp_err_t err = call_rpc(buf, 64u, resp, sizeof(resp), &sz);
        if (err != ESP_OK || sz != 1u || resp[0] != 0x00u) {
            ctx->failures++;
            break;
        }
        ctx->accepted++;
        g_concurrency_last_seq = seq;
    }
    InterlockedExchange(&g_writer_done, 1);
    return 0u;
}

static DWORD WINAPI reader_thread(LPVOID arg)
{
    thread_ctx_t *ctx = (thread_ctx_t *)arg;
    uint32_t tick = 200000u;
    int extra = 0;
    for (;;) {
        int done = (int)InterlockedCompareExchange(&g_writer_done, 0, 0);
        if (done != 0) {
            extra++;
            if (extra > 5000) {
                break;
            }
        }
        tick++;
        (void)av_live_age_ticks(tick);
        av_game_view_t view;
        if (av_live_get_view(&view, tick)) {
            ctx->views++;
            if (!view_invariant_ok(&view)) {
                ctx->failures++;
                if (ctx->failures > 10) {
                    break;
                }
            }
        }
    }
    return 0u;
}

static void test_concurrency(void)
{
    thread_ctx_t rctx = { 0, 0, 0 };
    g_concurrency_last_seq = 0u;
    InterlockedExchange(&g_writer_done, 0);
    g_writer_ctx = (thread_ctx_t){ 0, 0, 0 };

    HANDLE writer = CreateThread(NULL, 0, writer_thread, &g_writer_ctx, 0, NULL);
    CHECK(writer != NULL);
    HANDLE reader = CreateThread(NULL, 0, reader_thread, &rctx, 0, NULL);
    CHECK(reader != NULL);
    DWORD wait_writer = WaitForSingleObject(writer, 30000u);
    DWORD wait_reader = WaitForSingleObject(reader, 30000u);
    CloseHandle(writer);
    CloseHandle(reader);
    CHECK(wait_writer == WAIT_OBJECT_0);
    CHECK(wait_reader == WAIT_OBJECT_0);
    CHECK(g_writer_ctx.failures == 0);
    CHECK(g_writer_ctx.accepted == 30000);
    CHECK(g_concurrency_last_seq == 1000000u + 29999u);
    CHECK(rctx.failures == 0);
    CHECK(rctx.views > 0);
    printf("PASS concurrency_writer=30000 reader_views=%d failures=0\n",
           rctx.views);
}

int main(void)
{
    test_registration_lifecycle();
    test_rpc_roundtrip_and_edges();
    test_concurrency();
    av_live_shutdown();
    puts("ALL LIVE SIM TESTS PASS");
    return 0;
}
