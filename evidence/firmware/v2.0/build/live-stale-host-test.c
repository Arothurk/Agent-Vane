#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include "av_live.h"

static int checks = 0;
static int failures = 0;
#define CHECK(c) do { checks++; if (!(c)) { failures++; printf("FAIL line %d: %s\n", __LINE__, #c); } } while (0)

static void fill_packet(uint8_t out[64], uint32_t seq)
{
    memset(out, 0, 64);
    memcpy(out, "AVL1", 4);
    out[4] = 1;              /* version lo */
    out[5] = 0;
    out[6] = 2;              /* provider opencode */
    out[7] = 0;              /* phase normal */
    out[8] = 77; out[9] = 0;   /* hero 77 */
    out[10] = 70; out[11] = 0; /* week 70 */
    out[12] = 35; out[13] = 0; /* eta 35 */
    out[14] = 0; out[15] = 0;  /* overage */
    out[16] = 0; out[17] = 0;  /* age minutes */
    out[18] = 1; out[19] = 0;  /* flags live */
    out[20] = 0x2c; out[21] = 0x01; out[22] = 0; out[23] = 0; /* reset 300 */
    out[24] = 82;            /* battery */
    out[25] = 0;             /* reserved0 */
    memcpy(out + 26, "17:02", 5);
    memcpy(out + 34, "MON 00:00", 9);
    out[50] = (uint8_t)(seq & 0xFF);
    out[51] = (uint8_t)((seq >> 8) & 0xFF);
    out[52] = (uint8_t)((seq >> 16) & 0xFF);
    out[53] = (uint8_t)((seq >> 24) & 0xFF);
    out[54] = 0; out[55] = 0; out[56] = 0; out[57] = 0;
    out[58] = 40;            /* extra 30D left 40% */
    out[59] = 0x80;          /* extension marker */
    out[60] = 0; out[61] = 0; /* extra hours */
    out[62] = 100; out[63] = 0; /* week hours */
}

int main(void)
{
    av_game_view_t v;
    uint8_t pkt[64];

    av_live_init();
    CHECK(!av_live_get_view(&v, 0));
    CHECK(!av_live_get_last_view(&v, 0));

    fill_packet(pkt, 1);
    CHECK(av_live_set_packet(pkt, sizeof(pkt), 10));
    CHECK(av_live_get_view(&v, 10));
    CHECK(v.phase == AV_PHASE_NORMAL);
    CHECK(v.hero_left_pct == 77);
    CHECK(!v.demo);

    /* 450 ticks = 15 s still fresh; 451 ticks is stale but retained. */
    CHECK(av_live_get_view(&v, 10 + 450));
    CHECK(v.phase == AV_PHASE_NORMAL);
    CHECK(!av_live_get_view(&v, 10 + 451));
    CHECK(av_live_get_last_view(&v, 10 + 451));
    CHECK(v.phase == AV_PHASE_STALE);
    CHECK(v.demo == false);
    CHECK(v.hero_left_pct == 77);
    CHECK(v.week_left_pct == 70);
    CHECK(v.extra_left_pct == 40);
    CHECK(v.eta_minutes == -1);
    CHECK(v.age_seconds == 15);
    CHECK(v.age_minutes == 0);
    CHECK(v.reset_seconds == 285);

    /* 125 s after the last packet -> 2 whole minutes of staleness. */
    CHECK(av_live_get_last_view(&v, 10 + 30 * 125));
    CHECK(v.phase == AV_PHASE_STALE);
    CHECK(v.age_seconds == 125);
    CHECK(v.age_minutes == 2);
    CHECK(v.hero_left_pct == 77);

    /* A newer live packet replaces the stale view. */
    fill_packet(pkt, 2);
    pkt[8] = 44;
    CHECK(av_live_set_packet(pkt, sizeof(pkt), 10 + 30 * 130));
    CHECK(av_live_get_view(&v, 10 + 30 * 130 + 5));
    CHECK(v.phase == AV_PHASE_NORMAL);
    CHECK(v.hero_left_pct == 44);

    printf("live stale host test: %d checks, %d failures\n", checks, failures);
    return failures ? 1 : 0;
}
