#pragma once
/* Host-side stub of FreeRTOS critical sections for the av_live device-branch
 * simulation. portMUX_TYPE behaves like an ESP-IDF spinlock: a very short
 * task-level critical section. A C11 atomic spinlock keeps the two simulation
 * threads mutually exclusive so the concurrency test exercises the same lock
 * placement as the firmware build. */
#include <stdatomic.h>

typedef struct {
    atomic_int held;
} portMUX_TYPE;

#define portMUX_INITIALIZER_UNLOCKED { 0 }

static inline void av_live_stub_enter(portMUX_TYPE *mux)
{
    while (atomic_exchange_explicit(&mux->held, 1, memory_order_acquire) != 0) {
        /* spin */
    }
}

static inline void av_live_stub_exit(portMUX_TYPE *mux)
{
    atomic_store_explicit(&mux->held, 0, memory_order_release);
}

#define taskENTER_CRITICAL(mux) av_live_stub_enter(mux)
#define taskEXIT_CRITICAL(mux)  av_live_stub_exit(mux)
