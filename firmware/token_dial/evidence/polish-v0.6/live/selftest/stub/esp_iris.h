#pragma once
/* Host-side stub of the ESP-Iris RPC registration surface used by av_live.c.
 * The request descriptor and handler typedef mirror the public esp_iris.h
 * signatures from the pinned ESP-Iris checkout. Only the symbols av_live.c
 * references are declared; the test provides the implementations. */
#include <stddef.h>
#include <stdint.h>

#include "esp_err.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    uint16_t service_id;
    uint16_t method_id;
    uint32_t request_id;
    uint32_t deadline_ms;
    const uint8_t *payload;
    size_t payload_size;
} esp_iris_rpc_request_t;

typedef esp_err_t (*esp_iris_rpc_handler_t)(
    const esp_iris_rpc_request_t *request, uint8_t *response,
    size_t response_capacity, size_t *response_size, void *user_ctx);

esp_err_t esp_iris_rpc_register(uint16_t service_id, uint16_t method_id,
                                esp_iris_rpc_handler_t handler,
                                void *user_ctx);
esp_err_t esp_iris_rpc_unregister(uint16_t service_id, uint16_t method_id);

#ifdef __cplusplus
}
#endif
