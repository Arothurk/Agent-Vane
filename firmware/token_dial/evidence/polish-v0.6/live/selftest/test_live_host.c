/* Host-branch self-test for av_live.c compiled WITHOUT ESP_PLATFORM.
 * Covers layout, validation boundaries, sequence rules, freshness/countdown,
 * unsigned tick wrap-around, host RPC handler wrapper and NULL/capacity edges. */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "av_live.h"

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

typedef struct {
    uint16_t service_id;
    uint16_t method_id;
    uint32_t request_id;
    uint32_t deadline_ms;
    const uint8_t *payload;
    size_t payload_size;
} test_rpc_request_t;

static uint32_t g_last_seq;
static bool g_have_seq;

static uint32_t alloc_seq(void)
{
    if (!g_have_seq) {
        g_have_seq = true;
        g_last_seq = 0u;
        return 0u;
    }
    g_last_seq++;
    return g_last_seq;
}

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

static void test_layout(void)
{
    _Static_assert(sizeof(av_live_packet_t) == 64, "packet must be 64 bytes");
    CHECK(offsetof(av_live_packet_t, magic) == OFF_MAGIC);
    CHECK(offsetof(av_live_packet_t, version) == OFF_VERSION);
    CHECK(offsetof(av_live_packet_t, provider) == OFF_PROVIDER);
    CHECK(offsetof(av_live_packet_t, phase) == OFF_PHASE);
    CHECK(offsetof(av_live_packet_t, hero_left_pct) == OFF_HERO);
    CHECK(offsetof(av_live_packet_t, week_left_pct) == OFF_WEEK);
    CHECK(offsetof(av_live_packet_t, eta_minutes) == OFF_ETA);
    CHECK(offsetof(av_live_packet_t, overage_pct) == OFF_OVERAGE);
    CHECK(offsetof(av_live_packet_t, age_minutes) == OFF_AGE);
    CHECK(offsetof(av_live_packet_t, flags) == OFF_FLAGS);
    CHECK(offsetof(av_live_packet_t, reset_seconds) == OFF_RESET_SECONDS);
    CHECK(offsetof(av_live_packet_t, battery_soc) == OFF_BATTERY);
    CHECK(offsetof(av_live_packet_t, reserved0) == OFF_RESERVED0);
    CHECK(offsetof(av_live_packet_t, reset_clock) == OFF_RESET_CLOCK);
    CHECK(offsetof(av_live_packet_t, week_reset_clock) == OFF_WEEK_CLOCK);
    CHECK(offsetof(av_live_packet_t, sequence) == OFF_SEQUENCE);
    CHECK(offsetof(av_live_packet_t, observed_unix) == OFF_OBSERVED_UNIX);
    CHECK(offsetof(av_live_packet_t, reserved) == OFF_RESERVED);
    puts("PASS layout_offsets_match_64b_wire_format");
}

static void test_initial_and_null(void)
{
    uint8_t buf[64];
    av_game_view_t out;
    av_game_view_t before;
    uint8_t resp[4] = { 0xEE, 0xEE, 0xEE, 0xEE };
    size_t sz = 123u;
    test_rpc_request_t req;

    av_live_init();
    av_live_init();
    av_live_shutdown();
    av_live_shutdown();

    CHECK(av_live_age_ticks(0u) == 0xFFFFFFFFu);
    CHECK(av_live_age_ticks(0xFFFFFFFFu) == 0xFFFFFFFFu);

    memset(&out, 0xA5, sizeof(out));
    before = out;
    CHECK(!av_live_get_view(&out, 100u));
    CHECK(memcmp(&out, &before, sizeof(out)) == 0);
    CHECK(!av_live_get_view(NULL, 100u));

    make_packet(buf, 0u);
    CHECK(!av_live_set_packet(NULL, 64u, 0u));
    CHECK(!av_live_set_packet(buf, 0u, 0u));
    CHECK(!av_live_set_packet(buf, 63u, 0u));
    CHECK(!av_live_set_packet(buf, 65u, 0u));
    CHECK(!av_live_set_packet(NULL, 0u, 0u));

    req = (test_rpc_request_t){ AV_LIVE_SERVICE_ID, AV_LIVE_METHOD_ID, 1u, 0u,
                                buf, 64u };
    CHECK(av_live_rpc_handler(NULL, resp, sizeof(resp), &sz) != 0);
    CHECK(sz == 0u);
    CHECK(resp[0] == 0xEEu);
    CHECK(av_live_rpc_handler(&req, resp, sizeof(resp), NULL) != 0);
    CHECK(resp[0] == 0xEEu);

    /* No rejected call above mutated live state. */
    CHECK(av_live_age_ticks(100u) == 0xFFFFFFFFu);
    CHECK(!av_live_get_view(&out, 100u));
    puts("PASS initial_no_snapshot_nulls_and_host_noop_init");
}

static void test_first_packet_and_fields(void)
{
    uint8_t buf[64];
    av_game_view_t out;
    uint32_t seq = alloc_seq();
    CHECK(seq == 0u);

    make_packet(buf, seq);
    buf[OFF_PROVIDER] = (uint8_t)AV_PROVIDER_CLAUDE;
    buf[OFF_PHASE] = (uint8_t)AV_PHASE_NORMAL;
    put_i16(buf + OFF_HERO, 42);
    put_i16(buf + OFF_WEEK, 77);
    put_i16(buf + OFF_ETA, 15);
    put_i16(buf + OFF_OVERAGE, 3);
    put_i16(buf + OFF_AGE, 7);
    put_u16(buf + OFF_FLAGS, 0x8001u); /* upper bits ignored */
    put_i32(buf + OFF_RESET_SECONDS, 300);
    buf[OFF_BATTERY] = 55;
    buf[OFF_RESERVED0] = 0x5Au; /* not forced zero */
    memset(buf + OFF_RESERVED, 0xA5, 6u); /* not forced zero */
    put_str_field(buf + OFF_RESET_CLOCK, 8u, "22:40");
    put_str_field(buf + OFF_WEEK_CLOCK, 16u, "MON 00:00");
    put_u32(buf + OFF_OBSERVED_UNIX, 0x12345678u);

    CHECK(av_live_set_packet(buf, 64u, 1000u));
    CHECK(av_live_age_ticks(1000u) == 0u);

    memset(&out, 0xA5, sizeof(out));
    CHECK(av_live_get_view(&out, 1000u));
    CHECK(out.provider == AV_PROVIDER_CLAUDE);
    CHECK(out.phase == AV_PHASE_NORMAL);
    CHECK(out.demo == false);
    CHECK(out.hero_left_pct == 42);
    CHECK(out.week_left_pct == 77);
    CHECK(out.eta_minutes == 15);
    CHECK(out.overage_pct == 3);
    CHECK(out.age_minutes == 7);
    CHECK(out.reset_seconds == 300);
    CHECK(out.battery_soc == 55);
    CHECK(out.on_battery == false);
    CHECK(out.charging == false);
    CHECK(strcmp(out.reset_clock, "22:40") == 0);
    CHECK(strcmp(out.week_reset_clock, "MON 00:00") == 0);
    puts("PASS first_packet_sequence_zero_and_field_mapping");
}

static void test_accepted_boundaries(void)
{
    uint8_t buf[64];
    av_game_view_t out;
    uint32_t seq;

    /* Lower bounds: hero/eta -1, zero week/overage/age/reset/battery. */
    seq = alloc_seq();
    make_packet(buf, seq);
    buf[OFF_PROVIDER] = 0;
    buf[OFF_PHASE] = 0;
    put_i16(buf + OFF_HERO, -1);
    put_i16(buf + OFF_WEEK, 0);
    put_i16(buf + OFF_ETA, -1);
    put_i16(buf + OFF_OVERAGE, 0);
    put_i16(buf + OFF_AGE, 0);
    put_u16(buf + OFF_FLAGS, 1u);
    put_i32(buf + OFF_RESET_SECONDS, 0);
    buf[OFF_BATTERY] = 0;
    CHECK(av_live_set_packet(buf, 64u, 2000u));
    CHECK(av_live_get_view(&out, 2000u));
    CHECK(out.hero_left_pct == -1);
    CHECK(out.week_left_pct == 0);
    CHECK(out.eta_minutes == -1);
    CHECK(out.overage_pct == 0);
    CHECK(out.age_minutes == 0);
    CHECK(out.reset_seconds == 0);
    CHECK(out.battery_soc == 0);
    CHECK(out.provider == AV_PROVIDER_CLAUDE);
    CHECK(out.phase == AV_PHASE_NORMAL);
    CHECK(out.demo == false);

    /* Upper bounds; flags upper bits ignored; reserved ignored. */
    seq = alloc_seq();
    make_packet(buf, seq);
    buf[OFF_PROVIDER] = 2;
    buf[OFF_PHASE] = 8; /* AV_PHASE_DEMO */
    put_i16(buf + OFF_HERO, 100);
    put_i16(buf + OFF_WEEK, 100);
    put_i16(buf + OFF_ETA, 32767);
    put_i16(buf + OFF_OVERAGE, 100);
    put_i16(buf + OFF_AGE, 32767);
    put_u16(buf + OFF_FLAGS, 0xFFFFu);
    put_i32(buf + OFF_RESET_SECONDS, 10000000);
    buf[OFF_BATTERY] = 100;
    CHECK(av_live_set_packet(buf, 64u, 3000u));
    CHECK(av_live_get_view(&out, 3000u));
    CHECK(out.provider == AV_PROVIDER_OPENCODE);
    CHECK(out.phase == AV_PHASE_DEMO);
    CHECK(out.demo == true);
    CHECK(out.hero_left_pct == 100);
    CHECK(out.week_left_pct == 100);
    CHECK(out.eta_minutes == 32767);
    CHECK(out.overage_pct == 100);
    CHECK(out.age_minutes == 32767);
    CHECK(out.reset_seconds == 10000000);
    CHECK(out.battery_soc == 100);
    CHECK(out.on_battery == false);
    CHECK(out.charging == false);

    /* Non-DEMO phase keeps demo=false. */
    seq = alloc_seq();
    make_packet(buf, seq);
    buf[OFF_PROVIDER] = 1;
    buf[OFF_PHASE] = (uint8_t)AV_PHASE_OVER;
    put_i32(buf + OFF_RESET_SECONDS, 1);
    CHECK(av_live_set_packet(buf, 64u, 3100u));
    CHECK(av_live_get_view(&out, 3100u));
    CHECK(out.provider == AV_PROVIDER_CODEX);
    CHECK(out.phase == AV_PHASE_OVER);
    CHECK(out.demo == false);
    CHECK(out.reset_seconds == 1);

    /* Clocks: embedded NUL truncates, trailing bytes ignored. */
    seq = alloc_seq();
    make_packet(buf, seq);
    memset(buf + OFF_RESET_CLOCK, 'X', 8u);
    memcpy(buf + OFF_RESET_CLOCK, "12:34", 5u);
    buf[OFF_RESET_CLOCK + 5] = '\0';
    memset(buf + OFF_WEEK_CLOCK, 'Y', 16u);
    memcpy(buf + OFF_WEEK_CLOCK, "MON 00:00", 9u);
    buf[OFF_WEEK_CLOCK + 9] = '\0';
    CHECK(av_live_set_packet(buf, 64u, 3200u));
    CHECK(av_live_get_view(&out, 3200u));
    CHECK(strcmp(out.reset_clock, "12:34") == 0);
    CHECK(strcmp(out.week_reset_clock, "MON 00:00") == 0);

    /* Clocks: non-printable bytes dropped, result NUL-terminated. */
    seq = alloc_seq();
    make_packet(buf, seq);
    const uint8_t dirty_reset[8] = { '2', '2', 0x01, ':', '4', '0', 0x7f, 'Z' };
    memcpy(buf + OFF_RESET_CLOCK, dirty_reset, 8u);
    const uint8_t dirty_week[16] = {
        'M', 'O', 'N', 0x80, ' ', '0', '0', ':', '0', '0',
        0xFF, '\n', 'A', 'B', 'C', 'D'
    };
    memcpy(buf + OFF_WEEK_CLOCK, dirty_week, 16u);
    CHECK(av_live_set_packet(buf, 64u, 3300u));
    CHECK(av_live_get_view(&out, 3300u));
    CHECK(strcmp(out.reset_clock, "22:40Z") == 0);
    CHECK(strcmp(out.week_reset_clock, "MON 00:00ABCD") == 0);

    /* Clocks: all non-printable or empty -> "--:--". */
    seq = alloc_seq();
    make_packet(buf, seq);
    memset(buf + OFF_RESET_CLOCK, 0x7f, 8u);
    memset(buf + OFF_WEEK_CLOCK, 0x01, 16u);
    CHECK(av_live_set_packet(buf, 64u, 3400u));
    CHECK(av_live_get_view(&out, 3400u));
    CHECK(strcmp(out.reset_clock, "--:--") == 0);
    CHECK(strcmp(out.week_reset_clock, "--:--") == 0);

    /* Clocks: unterminated printable fields truncate to capacity-1 + NUL. */
    seq = alloc_seq();
    make_packet(buf, seq);
    memset(buf + OFF_RESET_CLOCK, '1', 8u);
    memset(buf + OFF_WEEK_CLOCK, 'A', 16u);
    CHECK(av_live_set_packet(buf, 64u, 3500u));
    CHECK(av_live_get_view(&out, 3500u));
    CHECK(strlen(out.reset_clock) == 7u);
    CHECK(strcmp(out.reset_clock, "1111111") == 0);
    CHECK(strlen(out.week_reset_clock) == 15u);
    for (int i = 0; i < 15; ++i) {
        CHECK(out.week_reset_clock[i] == 'A');
    }
    CHECK(out.week_reset_clock[15] == '\0');

    /* Empty first byte falls back too; reset_seconds=0 for the next test. */
    seq = alloc_seq();
    make_packet(buf, seq);
    memset(buf + OFF_RESET_CLOCK, 0, 8u);
    memset(buf + OFF_WEEK_CLOCK, 0, 16u);
    put_i32(buf + OFF_RESET_SECONDS, 0);
    CHECK(av_live_set_packet(buf, 64u, 3600u));
    CHECK(av_live_get_view(&out, 3600u));
    CHECK(strcmp(out.reset_clock, "--:--") == 0);
    CHECK(strcmp(out.week_reset_clock, "--:--") == 0);
    CHECK(out.reset_seconds == 0);
    puts("PASS accepted_boundaries_clocks_and_ignored_fields");
}

static void test_rejections(void)
{
    uint8_t buf[64];
    av_game_view_t out;
    uint32_t candidate = g_last_seq + 1u;

#define REJECT(stmt) do { \
        make_packet(buf, candidate); \
        stmt; \
        CHECK(!av_live_set_packet(buf, 64u, 0u)); \
    } while (0)

    REJECT(buf[OFF_MAGIC + 0] = 'a');
    REJECT(buf[OFF_MAGIC + 1] = 'v');
    REJECT(buf[OFF_MAGIC + 2] = 'l');
    REJECT(buf[OFF_MAGIC + 3] = '2');
    REJECT(buf[OFF_MAGIC + 0] = '\0');

    REJECT(put_u16(buf + OFF_VERSION, 0u));
    REJECT(put_u16(buf + OFF_VERSION, 2u));
    REJECT(put_u16(buf + OFF_VERSION, 0xFFFFu));
    REJECT(put_u16(buf + OFF_VERSION, 0x0101u));

    REJECT(buf[OFF_PROVIDER] = 3u);
    REJECT(buf[OFF_PROVIDER] = 255u);

    REJECT(buf[OFF_PHASE] = 9u);
    REJECT(buf[OFF_PHASE] = 255u);

    REJECT(put_i16(buf + OFF_HERO, -2));
    REJECT(put_i16(buf + OFF_HERO, 101));
    REJECT(put_i16(buf + OFF_HERO, -32768));
    REJECT(put_i16(buf + OFF_HERO, 32767));

    REJECT(put_i16(buf + OFF_WEEK, -1));
    REJECT(put_i16(buf + OFF_WEEK, 101));
    REJECT(put_i16(buf + OFF_WEEK, -32768));
    REJECT(put_i16(buf + OFF_WEEK, 32767));

    REJECT(put_i16(buf + OFF_ETA, -2));
    REJECT(put_i16(buf + OFF_ETA, -32768));

    REJECT(put_i16(buf + OFF_OVERAGE, -1));
    REJECT(put_i16(buf + OFF_OVERAGE, 101));
    REJECT(put_i16(buf + OFF_OVERAGE, 32767));

    REJECT(put_i16(buf + OFF_AGE, -1));
    REJECT(put_i16(buf + OFF_AGE, -32768));

    REJECT(put_u16(buf + OFF_FLAGS, 0u));
    REJECT(put_u16(buf + OFF_FLAGS, 0x0002u));
    REJECT(put_u16(buf + OFF_FLAGS, 0x8000u));
    REJECT(put_u16(buf + OFF_FLAGS, 0xFFFEu));

    REJECT(put_i32(buf + OFF_RESET_SECONDS, -1));
    REJECT(put_i32(buf + OFF_RESET_SECONDS, 10000001));
    REJECT(put_i32(buf + OFF_RESET_SECONDS, INT32_MIN));
    REJECT(put_i32(buf + OFF_RESET_SECONDS, INT32_MAX));

    REJECT(buf[OFF_BATTERY] = 101u);
    REJECT(buf[OFF_BATTERY] = 255u);

    /* Wrong lengths and NULL payload. */
    make_packet(buf, candidate);
    CHECK(!av_live_set_packet(buf, 63u, 0u));
    CHECK(!av_live_set_packet(buf, 65u, 0u));
    CHECK(!av_live_set_packet(buf, 0u, 0u));
    CHECK(!av_live_set_packet(NULL, 64u, 0u));

#undef REJECT

    /* Last accepted packet (seq g_last_seq at tick 3600) is untouched. */
    CHECK(av_live_age_ticks(3600u) == 0u);
    CHECK(av_live_get_view(&out, 3600u));
    CHECK(out.hero_left_pct == 42);
    CHECK(out.reset_seconds == 0);
    CHECK(out.phase == AV_PHASE_PACE);
    CHECK(av_live_get_view(&out, 3601u));
    CHECK(out.reset_seconds == 0);

    /* Rejected packets did not consume the candidate sequence. */
    CHECK(alloc_seq() == candidate);
    make_packet(buf, candidate);
    CHECK(av_live_set_packet(buf, 64u, 3700u));
    CHECK(av_live_get_view(&out, 3700u));
    CHECK(out.reset_seconds == 300);
    puts("PASS all_validation_rejections_are_atomic");
}

static void test_sequence_rules(void)
{
    uint8_t buf[64];
    av_game_view_t out;
    uint32_t accepted_seq = g_last_seq;

    /* Same sequence as last accepted is rejected. */
    make_packet(buf, accepted_seq);
    put_i32(buf + OFF_RESET_SECONDS, 999);
    CHECK(!av_live_set_packet(buf, 64u, 3800u));
    CHECK(av_live_age_ticks(3700u) == 0u);
    CHECK(av_live_get_view(&out, 3700u));
    CHECK(out.reset_seconds == 300);

    /* Lower sequences are rejected (including zero). */
    const uint32_t lowers[3] = { 0u, accepted_seq - 1u, accepted_seq / 2u };
    for (size_t i = 0; i < 3u; ++i) {
        make_packet(buf, lowers[i]);
        CHECK(!av_live_set_packet(buf, 64u, 3800u));
    }

    /* Invalid packet with a much higher sequence must not consume it. */
    uint32_t next = g_last_seq + 1u;
    make_packet(buf, next + 50u);
    buf[OFF_MAGIC] = 'Z';
    CHECK(!av_live_set_packet(buf, 64u, 3800u));

    CHECK(alloc_seq() == next);
    make_packet(buf, next);
    CHECK(av_live_set_packet(buf, 64u, 3800u));
    CHECK(alloc_seq() == next + 1u);
    make_packet(buf, next + 1u);
    CHECK(av_live_set_packet(buf, 64u, 3801u));
    CHECK(av_live_get_view(&out, 3801u));
    CHECK(out.phase == AV_PHASE_PACE);
    puts("PASS sequence_strictly_increasing_and_rejected_not_consumed");
}

static void test_countdown_and_staleness(void)
{
    uint8_t buf[64];
    av_game_view_t out;
    av_game_view_t before;
    uint32_t seq = alloc_seq();
    uint32_t rx = 100000u;

    make_packet(buf, seq);
    put_i32(buf + OFF_RESET_SECONDS, 300);
    put_i16(buf + OFF_HERO, 61);
    CHECK(av_live_set_packet(buf, 64u, rx));
    CHECK(av_live_age_ticks(rx) == 0u);
    CHECK(av_live_get_view(&out, rx));
    CHECK(out.reset_seconds == 300);
    CHECK(av_live_get_view(&out, rx + 29u));
    CHECK(out.reset_seconds == 300);
    CHECK(av_live_get_view(&out, rx + 30u));
    CHECK(out.reset_seconds == 299);
    CHECK(av_live_get_view(&out, rx + 449u));
    CHECK(out.reset_seconds == 286);
    CHECK(av_live_get_view(&out, rx + 450u));
    CHECK(out.reset_seconds == 285);
    CHECK(av_live_age_ticks(rx + 450u) == 450u);

    /* 451 ticks is stale: out is left byte-for-byte untouched. */
    memset(&out, 0x5A, sizeof(out));
    before = out;
    CHECK(!av_live_get_view(&out, rx + 451u));
    CHECK(memcmp(&out, &before, sizeof(out)) == 0);
    CHECK(av_live_age_ticks(rx + 451u) == 451u);
    CHECK(!av_live_get_view(NULL, rx));

    /* Countdown clamps at zero. */
    seq = alloc_seq();
    make_packet(buf, seq);
    put_i32(buf + OFF_RESET_SECONDS, 5);
    put_i16(buf + OFF_HERO, 70);
    CHECK(av_live_set_packet(buf, 64u, rx + 500u));
    CHECK(av_live_get_view(&out, rx + 949u)); /* age 449, elapsed 14 */
    CHECK(out.reset_seconds == 0);
    CHECK(out.hero_left_pct == 70);
    CHECK(av_live_get_view(&out, rx + 950u)); /* age 450, elapsed 15 */
    CHECK(out.reset_seconds == 0);

    /* New packet after freshness window restores fresh snapshot. */
    seq = alloc_seq();
    make_packet(buf, seq);
    put_i32(buf + OFF_RESET_SECONDS, 100);
    put_i16(buf + OFF_HERO, 80);
    CHECK(av_live_set_packet(buf, 64u, rx + 2000u));
    CHECK(av_live_get_view(&out, rx + 2450u));
    CHECK(out.hero_left_pct == 80);
    CHECK(out.reset_seconds == 85);
    CHECK(!av_live_get_view(&out, rx + 2451u));

    seq = alloc_seq();
    make_packet(buf, seq);
    put_i32(buf + OFF_RESET_SECONDS, 1);
    put_i16(buf + OFF_HERO, 81);
    put_i16(buf + OFF_ETA, -1);
    CHECK(av_live_set_packet(buf, 64u, rx + 2500u));
    CHECK(av_live_get_view(&out, rx + 2500u));
    CHECK(out.hero_left_pct == 81);
    CHECK(out.eta_minutes == -1);
    CHECK(out.reset_seconds == 1);
    puts("PASS freshness_boundary_countdown_and_stale_recovery");
}

static void test_tick_wrap(void)
{
    uint8_t buf[64];
    av_game_view_t out;
    av_game_view_t before;
    uint32_t seq = alloc_seq();
    uint32_t rx = 0xFFFFFFF0u;

    make_packet(buf, seq);
    put_i32(buf + OFF_RESET_SECONDS, 100);
    put_i16(buf + OFF_HERO, 55);
    CHECK(av_live_set_packet(buf, 64u, rx));
    CHECK(av_live_age_ticks(rx) == 0u);

    CHECK(av_live_get_view(&out, 0x00000010u)); /* age 32 across wrap */
    CHECK(out.hero_left_pct == 55);
    CHECK(out.reset_seconds == 99);
    CHECK(av_live_age_ticks(0x000001B2u) == 450u);
    CHECK(av_live_get_view(&out, 0x000001B2u)); /* rx + 450 wraps to 0x1B2 */
    CHECK(out.reset_seconds == 85);

    memset(&out, 0xA5, sizeof(out));
    before = out;
    CHECK(!av_live_get_view(&out, 0x000001B3u)); /* rx + 451 stale across wrap */
    CHECK(memcmp(&out, &before, sizeof(out)) == 0);
    CHECK(av_live_age_ticks(0x000001B3u) == 451u);

    seq = alloc_seq();
    make_packet(buf, seq);
    put_i32(buf + OFF_RESET_SECONDS, 30);
    put_i16(buf + OFF_HERO, 33);
    CHECK(av_live_set_packet(buf, 64u, 0x000001C0u));
    CHECK(av_live_get_view(&out, 0x000001C0u));
    CHECK(out.hero_left_pct == 33);
    CHECK(out.reset_seconds == 30);
    CHECK(av_live_get_view(&out, 0x000001C0u + 30u));
    CHECK(out.reset_seconds == 29);
    puts("PASS unsigned_tick_wrap_around");
}

static void test_rpc_handler_host(void)
{
    uint8_t buf[64];
    uint8_t resp[4];
    size_t sz;
    av_game_view_t out;
    uint32_t candidate;
    test_rpc_request_t req;

    /* Accepted via RPC handler; tick is stamped by the first view/age call. */
    candidate = g_last_seq + 1u;
    make_packet(buf, candidate);
    put_i32(buf + OFF_RESET_SECONDS, 200);
    put_i16(buf + OFF_HERO, 64);
    req = (test_rpc_request_t){ AV_LIVE_SERVICE_ID, AV_LIVE_METHOD_ID, 7u,
                                100u, buf, 64u };
    memset(resp, 0xEE, sizeof(resp));
    sz = 123u;
    CHECK(av_live_rpc_handler(&req, resp, sizeof(resp), &sz) == 0);
    CHECK(sz == 1u);
    CHECK(resp[0] == 0x00u);
    CHECK(resp[1] == 0xEEu);
    CHECK(alloc_seq() == candidate);
    CHECK(av_live_age_ticks(50000u) == 0u);
    CHECK(av_live_age_ticks(50030u) == 30u);
    CHECK(av_live_get_view(&out, 50030u));
    CHECK(out.hero_left_pct == 64);
    CHECK(out.reset_seconds == 199);

    /* Accepted via handler, first observation is get_view. */
    candidate = g_last_seq + 1u;
    make_packet(buf, candidate);
    put_i32(buf + OFF_RESET_SECONDS, 50);
    put_i16(buf + OFF_HERO, 65);
    req.payload = buf;
    req.payload_size = 64u;
    CHECK(av_live_rpc_handler(&req, resp, sizeof(resp), &sz) == 0);
    CHECK(sz == 1u && resp[0] == 0x00u);
    CHECK(alloc_seq() == candidate);
    CHECK(av_live_get_view(&out, 51000u));
    CHECK(out.hero_left_pct == 65);
    CHECK(out.reset_seconds == 50);
    CHECK(av_live_get_view(&out, 51030u));
    CHECK(out.reset_seconds == 49);

    /* Invalid packet via handler: status rejected, state/sequence untouched. */
    candidate = g_last_seq + 1u;
    make_packet(buf, candidate);
    put_i32(buf + OFF_RESET_SECONDS, 999);
    buf[OFF_MAGIC] = 'X';
    req.payload = buf;
    req.payload_size = 64u;
    memset(resp, 0, sizeof(resp));
    CHECK(av_live_rpc_handler(&req, resp, 1u, &sz) == 0);
    CHECK(sz == 1u && resp[0] == 0x01u);
    CHECK(av_live_get_view(&out, 51030u));
    CHECK(out.hero_left_pct == 65);
    CHECK(out.reset_seconds == 49);

    /* Wrong payload sizes / NULL payload are rejected. */
    make_packet(buf, candidate);
    req.payload = buf;
    req.payload_size = 63u;
    CHECK(av_live_rpc_handler(&req, resp, 1u, &sz) == 0);
    CHECK(sz == 1u && resp[0] == 0x01u);
    req.payload_size = 65u;
    CHECK(av_live_rpc_handler(&req, resp, 1u, &sz) == 0);
    CHECK(sz == 1u && resp[0] == 0x01u);
    req.payload = NULL;
    req.payload_size = 64u;
    CHECK(av_live_rpc_handler(&req, resp, 1u, &sz) == 0);
    CHECK(sz == 1u && resp[0] == 0x01u);
    CHECK(av_live_get_view(&out, 51030u));
    CHECK(out.hero_left_pct == 65);
    CHECK(out.reset_seconds == 49);

    /* Capacity 0 is safe: handled, no byte written, size reported 0. */
    candidate = g_last_seq + 1u;
    make_packet(buf, candidate);
    put_i32(buf + OFF_RESET_SECONDS, 70);
    put_i16(buf + OFF_HERO, 66);
    req.payload = buf;
    req.payload_size = 64u;
    sz = 77u;
    resp[0] = 0xABu;
    CHECK(av_live_rpc_handler(&req, resp, 0u, &sz) == 0);
    CHECK(sz == 0u && resp[0] == 0xABu);
    CHECK(alloc_seq() == candidate);
    CHECK(av_live_get_view(&out, 52000u));
    CHECK(out.hero_left_pct == 66);
    CHECK(out.reset_seconds == 70);

    /* NULL response buffer is safe too. */
    candidate = g_last_seq + 1u;
    make_packet(buf, candidate);
    put_i16(buf + OFF_HERO, 67);
    req.payload = buf;
    req.payload_size = 64u;
    sz = 55u;
    CHECK(av_live_rpc_handler(&req, NULL, 4u, &sz) == 0);
    CHECK(sz == 0u);
    CHECK(alloc_seq() == candidate);
    CHECK(av_live_get_view(&out, 52100u));
    CHECK(out.hero_left_pct == 67);

    /* Invalid arguments: non-zero return, no state or sequence change. */
    candidate = g_last_seq + 1u;
    make_packet(buf, candidate);
    put_i16(buf + OFF_HERO, 68);
    req.payload = buf;
    req.payload_size = 64u;
    sz = 42u;
    CHECK(av_live_rpc_handler(NULL, resp, 1u, &sz) != 0);
    CHECK(sz == 0u);
    CHECK(av_live_rpc_handler(&req, resp, 1u, NULL) != 0);
    CHECK(av_live_get_view(&out, 52100u));
    CHECK(out.hero_left_pct == 67);
    CHECK(alloc_seq() == candidate);
    CHECK(av_live_set_packet(buf, 64u, 52200u));
    CHECK(av_live_get_view(&out, 52200u));
    CHECK(out.hero_left_pct == 68);
    puts("PASS rpc_handler_host_roundtrip_status_and_edges");
}

static void test_max_sequence(void)
{
    uint8_t buf[64];
    av_game_view_t out;
    uint32_t tick = 60000u;
    uint32_t seq = 0xFFFFFFFFu;

    make_packet(buf, seq);
    put_i16(buf + OFF_HERO, 99);
    put_i32(buf + OFF_RESET_SECONDS, 10);
    CHECK(av_live_set_packet(buf, 64u, tick));
    CHECK(av_live_get_view(&out, tick));
    CHECK(out.hero_left_pct == 99);
    CHECK(out.reset_seconds == 10);

    make_packet(buf, seq);
    put_i16(buf + OFF_HERO, 98);
    CHECK(!av_live_set_packet(buf, 64u, tick));

    make_packet(buf, 0u);
    CHECK(!av_live_set_packet(buf, 64u, tick));
    make_packet(buf, 0xFFFFFFFEu);
    CHECK(!av_live_set_packet(buf, 64u, tick));

    CHECK(av_live_get_view(&out, tick));
    CHECK(out.hero_left_pct == 99);
    puts("PASS sequence_max_uint32_locks_out_lower_and_duplicates");
}

int main(void)
{
    test_layout();
    test_initial_and_null();
    test_first_packet_and_fields();
    test_accepted_boundaries();
    test_rejections();
    test_sequence_rules();
    test_countdown_and_staleness();
    test_tick_wrap();
    test_rpc_handler_host();
    test_max_sequence();
    puts("ALL LIVE HOST TESTS PASS");
    return 0;
}
