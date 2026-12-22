# Reproducible self-test for A5 av_prefs.c (run from any directory).
# Exit code 0 = all host, stub-NVS simulation, and riscv32 syntax checks passed.
$selftest = Split-Path -Parent $MyInvocation.MyCommand.Path
$comp = 'D:\Mosaico\agent_vane_ws\projects\token_dial\components\app_game_runtime'
$cc = 'D:\Mosaico\agent_vane_ws\.tools\host-cc\bin\cc.cmd'
$gcc = 'D:\Espressif\tools\riscv32-esp-elf\esp-12.2.0_20230208\riscv32-esp-elf\bin\riscv32-esp-elf-gcc.exe'
$idf = 'D:\Mosaico\esp-idf\components'
$work = 'C:\Windows\Temp\opencode\av_prefs_a5\run'

if (Test-Path $work) { Remove-Item -Recurse -Force $work }
New-Item -ItemType Directory -Force -Path $work | Out-Null
Set-Location $work
$failed = $false

Write-Host '== 1. host branch (no ESP_PLATFORM): strict C11 compile, zero warnings =='
& $cc -std=c11 -Wall -Wextra -Werror -I"$comp" -c "$comp\av_prefs.c" -o av_prefs_host.o
if ($LASTEXITCODE -ne 0) { $failed = $true } else { Write-Host 'PASS: cc -std=c11 -Wall -Wextra -Werror (exit 0)' }
& $cc -std=c11 -Wall -Wextra -Wpedantic -Werror -I"$comp" -c "$comp\av_prefs.c" -o av_prefs_pedantic.o
if ($LASTEXITCODE -ne 0) { $failed = $true } else { Write-Host 'PASS: cc -std=c11 -Wall -Wextra -Wpedantic -Werror (exit 0)' }

Write-Host '== 2. host branch: link with av_ui_state.c and run no-op test =='
& $cc -std=c11 -Wall -Wextra -Werror -I"$comp" "$comp\av_prefs.c" "$comp\av_ui_state.c" "$selftest\test_host.c" -o test_host.exe
if ($LASTEXITCODE -ne 0) { $failed = $true }
& .\test_host.exe
if ($LASTEXITCODE -ne 0) { $failed = $true }

Write-Host '== 3. device branch simulation: -DESP_PLATFORM + stub nvs.h/nvs_flash.h/esp_err.h =='
& $cc -std=c11 -Wall -Wextra -Werror -DESP_PLATFORM -I"$selftest\stub" -I"$comp" "$comp\av_prefs.c" "$comp\av_ui_state.c" "$selftest\test_prefs_sim.c" -o test_prefs_sim.exe
if ($LASTEXITCODE -ne 0) { $failed = $true }
& .\test_prefs_sim.exe
if ($LASTEXITCODE -ne 0) { $failed = $true }
& $cc -std=c11 -Wall -Wextra -Wpedantic -Werror -DESP_PLATFORM -I"$selftest\stub" -I"$comp" -c "$comp\av_prefs.c" -o av_prefs_pedantic_dev.o
if ($LASTEXITCODE -ne 0) { $failed = $true } else { Write-Host 'PASS: device-branch stub compile pedantic strict (exit 0)' }

Write-Host '== 4. riscv32-esp-elf-gcc -fsyntax-only with real IDF 7b9cc1ac headers =='
& $gcc -fsyntax-only -std=gnu17 -Wall -Wextra -Werror -DESP_PLATFORM -I"$comp" -I"$idf\nvs_flash\include" -I"$idf\esp_common\include" -I"$idf\esp_partition\include" -I"$idf\esp_blockdev\include" -I"$selftest\idfstub" "$comp\av_prefs.c"
if ($LASTEXITCODE -ne 0) { $failed = $true } else { Write-Host 'PASS: riscv32-esp-elf-gcc -fsyntax-only -std=gnu17 -Wall -Wextra -Werror (exit 0)' }

Write-Host '== 5. evidence sha256 (source copy hash recorded in README separately) =='
if ($failed) { Write-Host 'SELFTEST RESULT: FAIL'; exit 1 }
Write-Host 'SELFTEST RESULT: ALL PASS'
exit 0
