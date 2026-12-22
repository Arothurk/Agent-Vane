// SPDX-License-Identifier: Apache-2.0
/* v0.5 settings persistence (ESP-IDF NVS on device; no-op on host). */
#pragma once

#include "av_ui_state.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Load persisted user preferences (lang, large_type, reduce_motion,
 * aod_enabled, brightness, sound/haptics/focus settings) into ui, keeping
 * transient demo state (screen, power preview, battery demo, rows) untouched.
 * Safe no-op on host simulator, missing namespace, first boot, or corrupted
 * data; never erases the global NVS partition. */
void av_prefs_load(av_ui_state_t *ui);

/* Persist the same user preference subset. Fire-and-forget; errors ignored. */
void av_prefs_save(const av_ui_state_t *ui);

#ifdef __cplusplus
}
#endif
