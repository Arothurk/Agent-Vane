# A5 · NVS preference persistence (`av_prefs.c`) — self-check evidence

Source: `projects/token_dial/components/app_game_runtime/av_prefs.c` (new file only;
`sdkconfig.defaults` already has the `nvs` data partition at 0x200000 / 0x10000 and
`nvs_flash` is available in the pinned ESP-IDF checkout `7b9cc1ac79f865983f59bb8ff3ff43eb74ff1dbe`).

Only `av_prefs.c` and this `evidence/polish-v0.5/prefs/` folder were written.
No other source, CMake, `game.sim.json`, device, build output or git state was touched.
`av_prefs.h` was not modified.

Source SHA-256:
`b58cbd7cd2f26027a4bde77bffec503e4177ae2e2dae48b014f58e55b3a1029d`

## Contract implemented

- Namespace: `"token_dial"`, key: `"prefs"`, single NVS blob, fixed **28 bytes**.
- Persisted fields only (13):
  `lang`, `large_type`, `reduce_motion`, `aod_enabled`, `brightness`, `sound_on`,
  `sound_volume`, `sound_tone`, `adaptive_chime`, `haptics_on`,
  `haptics_strength`, `dnd`, `face_dnd`.
- Never persisted and never written by `av_prefs_load()`:
  `screen`, `tab`, `hub_row`, `subpage`, `sub_row`, `power`, `battery_demo`.
- Host (`!defined(ESP_PLATFORM)`): both functions are no-ops (only `(void)ui;`).
  No IDF headers are included and no IDF symbols are referenced.
- Device (`defined(ESP_PLATFORM)`): includes `"esp_err.h"`, `"nvs.h"`,
  `"nvs_flash.h"`. No heap, no globals, no logging / console output.

## Blob format v1 (28 bytes, fixed serialization buffer, not a C struct)

Multi-byte integers are little-endian. A fixed byte buffer is used instead of
writing a struct, so padding/ABI/compiler differences cannot affect the stored
length or layout.

| Offset | Size | Field | Legal values / encoding |
| --- | --- | --- | --- |
| 0 | 4 | `magic` | `0x54444C31` ("TDL1"; file bytes `31 4C 44 54`) |
| 4 | 4 | `version` | `1` |
| 8 | 1 | `lang` | `0` = EN, `1` = ZH |
| 9 | 1 | `large_type` | `0` / `1` |
| 10 | 1 | `reduce_motion` | `0` / `1` |
| 11 | 1 | `aod_enabled` | `0` / `1` |
| 12 | 1 | `brightness` | `20..100` |
| 13 | 1 | `sound_on` | `0` / `1` |
| 14 | 1 | `sound_volume` | `20..100` |
| 15 | 1 | `sound_tone` | `0` = RELAY, `1` = SOFT |
| 16 | 1 | `adaptive_chime` | `0` / `1` |
| 17 | 1 | `haptics_on` | `0` / `1` |
| 18 | 1 | `haptics_strength` | `0` = LIGHT, `1` = STANDARD |
| 19 | 1 | `dnd` | `0` / `1` |
| 20 | 1 | `face_dnd` | `0` / `1` |
| 21 | 3 | `reserved` | must be `00 00 00` |
| 24 | 4 | `crc32` | IEEE 802.3 CRC-32 (init `0xFFFFFFFF`, reflected poly `0xEDB88320`, final xor `0xFFFFFFFF`) over bytes `0..23` |

### Validation / clamping

- Load rejects the whole blob (leaves `*ui` byte-for-byte untouched) when:
  `nvs_get_blob` fails, length `!= 28` (short or oversized), `magic` mismatch,
  `version` mismatch, any reserved byte nonzero, or CRC mismatch.
- After header/CRC validation, fields are clamped into locals first and only
  then assigned, so a rejected load is all-or-nothing and touches only the 13
  persisted fields:
  - `brightness`, `sound_volume`: clamped to `20..100`;
  - `lang`, `sound_tone`, `haptics_strength`: clamped to `0..1`;
  - booleans: normalized `0` / nonzero → `false` / `true` (0/1 range clamp).
- Save clamps the same way before writing (`brightness`/`volume` 20..100,
  enums 0..1, booleans 0/1), so a corrupt in-memory value cannot persist an
  out-of-range byte. Reserved bytes are always zero.
- `av_prefs_load(NULL)` and `av_prefs_save(NULL)` return immediately without
  touching NVS (0 `nvs_flash_init`/`nvs_open` calls).

## NVS error handling

- Every device call first runs `nvs_flash_init()` (through `prefs_nvs_ready()`).
  It is idempotent in ESP-IDF: if the default `"nvs"` partition was already
  initialized by the framework / Vibe Mode, it returns `ESP_OK` immediately
  (verified against IDF `nvs_partition_manager.cpp`: existing storage →
  `ESP_OK`). No separate "already initialized" flag is kept.
- If `nvs_flash_init()` returns anything other than `ESP_OK`
  (`ESP_ERR_NVS_NO_FREE_PAGES`, `ESP_ERR_NVS_NEW_VERSION_FOUND`,
  `ESP_ERR_NVS_NOT_INITIALIZED`, …), load returns keeping the caller's current
  values and save returns without writing. **Nothing is erased or reformatted.**
  The source never calls `nvs_flash_erase()`, `nvs_flash_erase_partition()`,
  `nvs_flash_deinit()`, or `nvs_erase_key()`.
- Load: `nvs_open("token_dial", NVS_READONLY, &h)` failure (missing namespace on
  first boot, NVS unavailable, …) → silent return, current values kept.
  `nvs_get_blob()` failure or wrong length → silent return. `nvs_close()` is
  called on every opened handle before returning.
- Save: `nvs_open("token_dial", NVS_READWRITE, &h)` creates the namespace on
  first commit. Flow: `nvs_set_blob` → (only if `ESP_OK`) `nvs_commit` →
  `nvs_close`. All errors are ignored (fire-and-forget); no log output.
- The blob is only ever read with a stack buffer (`uint8_t blob[28]`), so an
  oversized stored blob returns `ESP_ERR_NVS_INVALID_LENGTH` and is rejected
  without overflow.
- Default partition is the project's `nvs` partition (64 KiB); `sysmeta` /
  Vibe Mode data is not addressed or touched.

## Verification (all commands run 2026-12-22, workspace `D:\Mosaico\agent_vane_ws`)

Reproduce with `evidence/polish-v0.5/prefs/selftest/run_selftest.ps1`
(captured output: `selftest/selftest.log`; exit code 0; final line
`SELFTEST RESULT: ALL PASS`). Temp working directory:
`C:\Windows\Temp\opencode\av_prefs_a5\`.

### 1. Host branch, no `ESP_PLATFORM` (zig via `.tools/host-cc/bin/cc.cmd`)

```
cc.cmd -std=c11 -Wall -Wextra -Werror -I<component> -c av_prefs.c
cc.cmd -std=c11 -Wall -Wextra -Wpedantic -Werror -I<component> -c av_prefs.c
cc.cmd -std=c11 -Wall -Wextra -Werror -I<component> av_prefs.c av_ui_state.c test_host.c -o test_host.exe
```

- Compile: exit 0, **zero warnings** (also with `-Wpedantic`).
- Linked with real `av_ui_state.c` + `test_host.c`; ran exit 0:
  `host no-op test PASS` — `av_prefs_save` did not persist, `av_prefs_load`
  left a non-default `ui` unchanged, NULL calls safe.

### 2. Device branch simulation on host (`-DESP_PLATFORM` + stub NVS headers)

Compiled and linked the real `av_prefs.c` + `av_ui_state.c` with
`selftest/stub/{esp_err.h,nvs.h,nvs_flash.h}` and `selftest/test_prefs_sim.c`:
`cc.cmd -std=c11 -Wall -Wextra -Werror -DESP_PLATFORM -Istub -I<component> ...`
(also `-Wpedantic` compile: exit 0, zero warnings). The stub simulates NVS
init/open/get/set/commit error codes and counts any erase calls.

Result: **10/10 test groups PASS** (`ALL PREFS SIM TESTS PASS`, exit 0):

| Test | What it proves |
| --- | --- |
| `nulls_safe_no_nvs_access` | NULL load/save make zero NVS calls |
| `first_boot_missing_namespace_keeps_state` | `nvs_flash_init` runs, `nvs_open` missing namespace ignored, no state change |
| `roundtrip_format_and_transient_preserved` | All 13 fields roundtrip; blob bytes/magic/version/CRC verified independently; transient fields in saved `ui` do not enter blob; load preserves sentinel `screen=SUBPAGE, tab=LOG, hub_row=4, subpage=SYSTEM, sub_row=2, power=AOD, battery_demo=4%` |
| `bad_blobs_rejected(magic/version/crc/reserved/len/zero)` | 8 malformed blobs (bad magic with fixed CRC, version=2 with fixed CRC, flipped field/CRC, nonzero reserved with fixed CRC, 27-byte, 40-byte oversized, all-zero, 1-byte) all leave `ui` untouched |
| `clamp_on_load_high_low_and_atomic_reject` | Valid-CRC blobs with out-of-range bytes clamp correctly on both ends (e.g. brightness 250→100, 3→20, volume 1→20, 101→100, lang 7→1, tone 9→1, strength 200→1, bools 2/255→true); bad CRC with valid fields rejects atomically |
| `clamp_on_save` | Out-of-range in-memory values saved clamped (lang 9→1, brightness 5→20, volume 250→100, tone -3→0, strength 42→1) and reload correctly |
| `init_failure_no_erase_no_touch(safe default fallback)` | `ESP_ERR_NVS_NO_FREE_PAGES`, `ESP_ERR_NVS_NEW_VERSION_FOUND`, `ESP_ERR_NVS_NOT_INITIALIZED`, `ESP_FAIL`: load keeps sentinel state, save does not open/write, stored blob byte-identical, zero erase calls, and after a later successful init the original blob still loads |
| `missing_key_keeps_state` | Namespace exists but key missing → untouched |
| `save_errors_silent` | `nvs_set_blob` failure → no commit, stored blob unchanged, silent; `nvs_commit` failure → silent, no crash, zero erase |
| `first_save_creates_namespace_roundtrip` | First save on empty NVS creates namespace/key and reloads into sentinel state correctly |

### 3. Device syntax check with the real RISC-V toolchain + real IDF headers

```
D:\Espressif\tools\riscv32-esp-elf\esp-12.2.0_20230208\riscv32-esp-elf\bin\riscv32-esp-elf-gcc.exe ^
  -fsyntax-only -std=gnu17 -Wall -Wextra -Werror -DESP_PLATFORM ^
  -I<component> ^
  -ID:\Mosaico\esp-idf\components\nvs_flash\include ^
  -ID:\Mosaico\esp-idf\components\esp_common\include ^
  -ID:\Mosaico\esp-idf\components\esp_partition\include ^
  -ID:\Mosaico\esp-idf\components\esp_blockdev\include ^
  -I<selftest>\idfstub ^
  av_prefs.c
```

- Compiler: `riscv32-esp-elf-gcc (crosstool-NG esp-12.2.0_20230208) 12.2.0`.
- Headers: real IDF `nvs.h`, `nvs_flash.h`, `esp_err.h`, `esp_attr.h`,
  `esp_partition.h`, `esp_blockdev.h` from checkout
  `7b9cc1ac79f865983f59bb8ff3ff43eb74ff1dbe`. `selftest/idfstub/sdkconfig.h` is an
  empty placeholder only to satisfy `#include "sdkconfig.h"` from `esp_attr.h` /
  `esp_compiler.h`; no project-generated config values are needed by this
  translation unit.
- Result: **exit 0, zero warnings**.
- First run caught `-Werror=enum-compare` in one `_Static_assert` comparing
  constants from two anonymous enums (Clang did not flag it); fixed with
  `(int)` casts, then re-ran all checks above.
- Scope note: this is a **syntax-only** check of `av_prefs.c`; no full firmware
  compile/link, no `idf.py`/shared build, and no device flashing were run (per
  instructions). CMake/link integration is A1's responsibility.

## Integration notes / risks for the main agent

1. **CMake / sim sources (A1)**: add `av_prefs.c` to the component `SRCS` and
   `av_prefs.c` to `projects/token_dial/game.sim.json` host sources (host branch
   needs no IDF headers/libs). Add `nvs_flash` to the component's
   `PRIV_REQUIRES` (or `REQUIRES`) so `nvs.h` / `nvs_flash.h` includes and
   `nvs_flash_init`, `nvs_open`, `nvs_get_blob`, `nvs_set_blob`, `nvs_commit`,
   `nvs_close` resolve at link time. `esp_err.h`, `esp_partition.h`,
   `esp_blockdev.h` come transitively from `nvs_flash`.
2. **Runtime call sites (A1)**: `av_prefs_load(&ui)` after
   `av_ui_state_init(&ui)` at initialize, and after RESET if defaults should be
   restored visually (then `av_prefs_save(&ui)` to persist defaults); call
   `av_prefs_save(&ui)` after each successful `av_ui_setting_adjust()`. On host
   both are no-ops, so existing host replay/state/screenshot behavior cannot
   change.
3. **Ownership of NVS**: only namespace `token_dial`, key `prefs` is read/written.
   The default `nvs` partition is initialized via `nvs_flash_init()`; `sysmeta`
   (ESP-Iris/Vibe) is untouched. No erase path exists in this file.
4. **No migration**: format changes must bump `AV_PREFS_VERSION` and add an
   explicit migration path; today an older/newer version or bad blob is ignored
   and defaults are kept (the old blob is left in NVS, not erased, until the
   next save overwrites it).
5. **Device validation still required**: persistence across a real reboot and
   coexistence with the Vibe/framework NVS initialization were not tested on
   hardware here. Suggested post-integration device check: change language /
   brightness / a sound or focus toggle → reboot app → confirm values restored
   and screen returns to default MAIN (transient state not restored) → RESET →
   confirm default state is saved and restored after another reboot.
6. **Write frequency**: `av_prefs_save()` commits NVS on each setting change.
   Settings change only on user tap/swipe, so write amplification is negligible
   for this UI; do not call it per frame.
