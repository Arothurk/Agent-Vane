// SPDX-License-Identifier: Apache-2.0
/* v0.9 settings persistence (ESP-IDF NVS v2 on device; no-op on host). */
#pragma once

#include "av_ui_state.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Load persisted user preferences (lang, large_type, reduce_motion,
 * aod_enabled, brightness, sound/haptics/focus settings, accent_theme,
 * show_30d, default_lens) into ui, keeping transient demo state (screen,
 * power preview, battery demo, rows, lens) untouched.
 * Reads the 32-byte v2 blob and remains compatible with legacy 28-byte v1
 * blobs (the v2-only fields keep their defaults). Safe no-op on host
 * simulator, missing namespace, first boot, or corrupted data; never erases
 * the global NVS partition. */
void av_prefs_load(av_ui_state_t *ui);

/* Persist the same user preference subset, always writing the 32-byte v2
 * blob. Fire-and-forget; errors ignored. */
void av_prefs_save(const av_ui_state_t *ui);

#ifdef __cplusplus
}
#endif
