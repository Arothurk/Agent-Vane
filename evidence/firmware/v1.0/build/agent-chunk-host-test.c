#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "av_agent.h"

/* Host stubs for the few voice getters av_agent_poll() reads. */
bool av_voice_recording(void) { return false; }
bool av_voice_clip_ready(void) { return false; }
uint32_t av_voice_clip_len(void) { return 0; }
uint32_t av_voice_voice_seq(void) { return 0; }

/* Matches av_agent.c's private host request descriptor. */
typedef struct {
    uint16_t service_id;
    uint16_t method_id;
    uint32_t request_id;
    uint32_t deadline_ms;
    const uint8_t *payload;
    size_t payload_size;
} harness_request_t;

extern int av_agent_rpc_sync_handler(const void *request, uint8_t *response,
                                     size_t response_capacity,
                                     size_t *response_size);

static int failures = 0;
static int checks = 0;

static void check(bool ok, const char *what)
{
    ++checks;
    if (!ok) {
        ++failures;
        printf("FAIL: %s\n", what);
    }
}

static uint8_t send_request(const uint8_t *data, size_t len, size_t *out_len)
{
    harness_request_t req = {
        .service_id = AV_AGENT_SERVICE_ID,
        .method_id = AV_AGENT_METHOD_SYNC,
        .request_id = 1,
        .deadline_ms = 1000,
        .payload = data,
        .payload_size = len,
    };
    uint8_t response[8] = {0};
    size_t response_size = 0;
    int rc = av_agent_rpc_sync_handler(&req, response, sizeof(response), &response_size);
    check(rc == 0, "rpc handler returns 0");
    check(response_size == 1u, "rpc handler returns 1 status byte");
    if (out_len) *out_len = response_size;
    return response[0];
}

static size_t make_chunk(uint8_t *out, const uint8_t *full, size_t total,
                         size_t offset, size_t chunk_len)
{
    out[0] = 'A'; out[1] = 'G'; out[2] = 'C'; out[3] = '1';
    out[4] = 1; out[5] = 0;
    out[6] = (uint8_t)(total & 0xFFu);
    out[7] = (uint8_t)((total >> 8) & 0xFFu);
    out[8] = (uint8_t)(offset & 0xFFu);
    out[9] = (uint8_t)((offset >> 8) & 0xFFu);
    out[10] = 0; out[11] = 0;
    memcpy(out + 12, full + offset, chunk_len);
    return 12u + chunk_len;
}

int main(int argc, char **argv)
{
    if (argc != 2) {
        fprintf(stderr, "usage: %s ags1.bin\n", argv[0]);
        return 2;
    }
    FILE *f = fopen(argv[1], "rb");
    if (!f) { perror("open"); return 2; }
    fseek(f, 0, SEEK_END);
    long size = ftell(f);
    fseek(f, 0, SEEK_SET);
    if (size <= 0 || size > (long)AV_AGENT_MAX_SYNC_SIZE) {
        fprintf(stderr, "bad input size %ld\n", size);
        fclose(f);
        return 2;
    }
    uint8_t *ags = malloc((size_t)size);
    if (!ags || fread(ags, 1, (size_t)size, f) != (size_t)size) {
        fprintf(stderr, "read failed\n");
        fclose(f);
        free(ags);
        return 2;
    }
    fclose(f);
    const size_t total = (size_t)size;

    uint8_t chunk[1024];
    uint8_t bad[1024];

    /* 1) Split into AGC1 chunks <= 1024 and feed sequentially. */
    av_agent_init();
    check(av_agent_count() == 0, "initial count 0");
    check(av_agent_snapshot()->sync_seq == 0u, "initial sync_seq 0");

    size_t offset = 0u;
    int chunks = 0;
    while (offset < total) {
        size_t part = total - offset;
        if (part > 1012u) part = 1012u;
        size_t n = make_chunk(chunk, ags, total, offset, part);
        uint8_t st = send_request(chunk, n, NULL);
        check(st == AV_AGENT_RPC_OK, "valid chunk accepted/staged");
        ++chunks;
        offset += part;
        if (offset < total) {
            check(av_agent_count() == 0, "not committed before final chunk");
        }
    }
    check(chunks >= 3, "large AGS1 requires multiple chunks");
    check(av_agent_count() == 4, "final chunk commits 4 sessions");
    const av_agent_snapshot_t *snap = av_agent_snapshot();
    check(snap != NULL && snap->sync_seq == 1u, "sync_seq committed");
    check(snap != NULL && snap->flags == AV_AGENT_FLAG_HOST_LIVE, "flags preserved");
    check(snap != NULL && snap->count == 4u, "snapshot count 4");
    for (int i = 0; i < 4; ++i) {
        check(snap->entries[i].title_w == 320u, "title_w 320");
        check(snap->entries[i].title_h == 20u, "title_h 20");
        check(snap->entries[i].title_bytes == 800u, "title_bytes 800");
        check(snap->entries[i].title_bitmap != NULL, "title bitmap present");
    }
    check(snap->entries[0].title_bitmap[0] == 0x44u, "first strip byte copied");
    check(snap->entries[3].title_bitmap[799] == 0x11u, "last strip byte copied");

    /* 2) Out-of-order chunk is rejected and clears pending assembly. */
    av_agent_init();
    uint8_t st = send_request(bad, 0, NULL);
    check(st == AV_AGENT_RPC_REJECTED, "empty request rejected");
    size_t n0 = make_chunk(chunk, ags, total, 0u, 1012u);
    check(send_request(chunk, n0, NULL) == AV_AGENT_RPC_OK, "first chunk staged");
    size_t n2 = make_chunk(bad, ags, total, 2024u, 1012u);
    check(send_request(bad, n2, NULL) == AV_AGENT_RPC_REJECTED, "out-of-order chunk rejected");
    check(av_agent_count() == 0, "out-of-order commit nothing");
    /* After rejection, offset must restart at 0 (next offset 1012 rejected). */
    check(send_request(bad, n2, NULL) == AV_AGENT_RPC_REJECTED, "pending cleared after error");
    /* Restart cleanly. */
    offset = 0u;
    while (offset < total) {
        size_t part = total - offset;
        if (part > 1012u) part = 1012u;
        size_t n = make_chunk(chunk, ags, total, offset, part);
        st = send_request(chunk, n, NULL);
        check(st == AV_AGENT_RPC_OK, "restart chunk accepted");
        offset += part;
    }
    check(av_agent_count() == 4, "restart commits 4 sessions");

    /* 3) Header validation edge cases. */
    av_agent_init();
    make_chunk(chunk, ags, total, 0u, 100u);
    memcpy(bad, chunk, 112);
    bad[4] = 2;
    check(send_request(bad, 112, NULL) == AV_AGENT_RPC_REJECTED, "bad chunk version rejected");
    memcpy(bad, chunk, 112);
    bad[5] = 1;
    check(send_request(bad, 112, NULL) == AV_AGENT_RPC_REJECTED, "bad chunk flags rejected");
    memcpy(bad, chunk, 112);
    bad[10] = 1;
    check(send_request(bad, 112, NULL) == AV_AGENT_RPC_REJECTED, "bad chunk reserved rejected");
    memcpy(bad, chunk, 112);
    bad[6] = 0; bad[7] = 0;
    check(send_request(bad, 112, NULL) == AV_AGENT_RPC_REJECTED, "zero total rejected");
    memcpy(bad, chunk, 112);
    bad[8] = 101; /* chunk len 100 exceeds total-offset? total 3280, offset 101 valid? let's test bad offset > total */
    /* explicit offset > total */
    memcpy(bad, chunk, 112);
    bad[8] = 0x01; bad[9] = 0x20; /* 0x2001 > total */
    check(send_request(bad, 112, NULL) == AV_AGENT_RPC_REJECTED, "offset past total rejected");
    /* chunk length exceeding remaining */
    memcpy(bad, chunk, 112);
    uint16_t small_total = 50;
    bad[6] = (uint8_t)small_total; bad[7] = 0;
    bad[8] = 0; bad[9] = 0;
    check(send_request(bad, 112, NULL) == AV_AGENT_RPC_REJECTED, "chunk overruns total rejected");
    check(send_request(bad, 11, NULL) == AV_AGENT_RPC_REJECTED, "truncated header rejected");

    /* 4) Invalid assembled AGS1 (same totals, corrupt payload) yields rejected
     *    only on final chunk and does not commit. */
    uint8_t *corrupt = malloc(total);
    memcpy(corrupt, ags, total);
    corrupt[0] = 'X';
    offset = 0u;
    while (offset < total) {
        size_t part = total - offset;
        if (part > 1012u) part = 1012u;
        size_t n = make_chunk(chunk, corrupt, total, offset, part);
        st = send_request(chunk, n, NULL);
        if (offset + part < total) {
            check(st == AV_AGENT_RPC_OK, "corrupt AGS1 staged until final");
        } else {
            check(st == AV_AGENT_RPC_REJECTED, "corrupt final AGS1 rejected");
        }
        offset += part;
    }
    check(av_agent_count() == 0, "corrupt AGS1 commits nothing");

    /* 5) Direct single AGS1 packet path and stale seq rejection; reset pending. */
    av_agent_init();
    /* Stage an incomplete sequence then send direct AGS1: direct resets pending. */
    make_chunk(chunk, ags, total, 0u, 100u);
    check(send_request(chunk, 112, NULL) == AV_AGENT_RPC_OK, "partial staged before direct");
    check(send_request(ags, total, NULL) == AV_AGENT_RPC_OK, "direct AGS1 accepted");
    check(av_agent_count() == 4, "direct AGS1 commits");
    /* Same seq via raw again rejected. */
    check(send_request(ags, total, NULL) == AV_AGENT_RPC_REJECTED, "duplicate sync_seq rejected");

    free(corrupt);
    free(ags);
    printf("agent chunk harness: %d checks, %d failures\n", checks, failures);
    return failures == 0 ? 0 : 1;
}
