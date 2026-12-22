# Reproducible self-test for Token Dial v0.6 D1 av_live.c (run from any directory).
# Exit code 0 = host branch, device-branch stub simulation (incl. concurrency)
# and riscv32 syntax check with real IDF 7b9cc1ac headers all passed.
$selftest = Split-Path -Parent $MyInvocation.MyCommand.Path
$comp = 'D:\Mosaico\agent_vane_ws\projects\token_dial\components\app_game_runtime'
$cc = 'D:\Mosaico\agent_vane_ws\.tools\host-cc\bin\cc.cmd'
$gcc = 'D:\Espressif\tools\riscv32-esp-elf\esp-12.2.0_20230208\riscv32-esp-elf\bin\riscv32-esp-elf-gcc.exe'
$idf = 'D:\Mosaico\esp-idf\components'
$iris = 'D:\Mosaico\agent_vane_ws\submodule\esp-mosaico-utils\ESP-Iris\components\esp_iris\include'
$work = 'C:\Windows\Temp\opencode\av_live_d1\run'

if (Test-Path $work) { Remove-Item -Recurse -Force $work }
New-Item -ItemType Directory -Force -Path $work | Out-Null
Set-Location $work
$failed = $false

Write-Host '== 1. host branch (no ESP_PLATFORM): strict C11 compile, zero warnings =='
& $cc -std=c11 -Wall -Wextra -Werror -I"$comp" -c "$comp\av_live.c" -o av_live_host.o
if ($LASTEXITCODE -ne 0) { $failed = $true } else { Write-Host 'PASS: cc -std=c11 -Wall -Wextra -Werror (exit 0)' }
& $cc -std=c11 -Wall -Wextra -Wpedantic -Werror -I"$comp" -c "$comp\av_live.c" -o av_live_host_pedantic.o
if ($LASTEXITCODE -ne 0) { $failed = $true } else { Write-Host 'PASS: cc -std=c11 -Wall -Wextra -Wpedantic -Werror (exit 0)' }

Write-Host '== 2. host branch: link with test_live_host.c and run =='
& $cc -std=c11 -Wall -Wextra -Werror -I"$comp" "$comp\av_live.c" "$selftest\test_live_host.c" -o test_live_host.exe
if ($LASTEXITCODE -ne 0) { $failed = $true }
& .\test_live_host.exe
if ($LASTEXITCODE -ne 0) { $failed = $true }

Write-Host '== 3. device-branch simulation: -DESP_PLATFORM + stub esp_iris/esp_err/freertos headers =='
& $cc -std=c11 -Wall -Wextra -Werror -DESP_PLATFORM -I"$selftest\stub" -I"$comp" -c "$comp\av_live.c" -o av_live_dev.o
if ($LASTEXITCODE -ne 0) { $failed = $true } else { Write-Host 'PASS: device-branch stub compile -Wall -Wextra -Werror (exit 0)' }
& $cc -std=c11 -Wall -Wextra -Wpedantic -Werror -DESP_PLATFORM -I"$selftest\stub" -I"$comp" -c "$comp\av_live.c" -o av_live_dev_pedantic.o
if ($LASTEXITCODE -ne 0) { $failed = $true } else { Write-Host 'PASS: device-branch stub compile pedantic strict (exit 0)' }
& $cc -std=c11 -Wall -Wextra -Werror -DESP_PLATFORM -I"$selftest\stub" -I"$comp" "$comp\av_live.c" "$selftest\test_live_sim.c" -o test_live_sim.exe
if ($LASTEXITCODE -ne 0) { $failed = $true }
& .\test_live_sim.exe
if ($LASTEXITCODE -ne 0) { $failed = $true }

Write-Host '== 4. riscv32-esp-elf-gcc -fsyntax-only with real IDF 7b9cc1ac + real esp_iris.h =='
$rt = "$idf\freertos"
$inc = @(
    "-I$comp",
    "-I$iris",
    "-I$selftest\idfstub",
    "-I$idf\esp_common\include",
    "-I$idf\esp_hw_support\include",
    "-I$idf\esp_rom\include",
    "-I$idf\heap\include",
    "-I$idf\esp_system\include",
    "-I$idf\soc\esp32s31\include",
    "-I$idf\soc\esp32s31\register",
    "-I$idf\soc\include",
    "-I$idf\riscv\include",
    "-I$rt\FreeRTOS-Kernel\include",
    "-I$rt\FreeRTOS-Kernel\portable\riscv\include",
    "-I$rt\FreeRTOS-Kernel\portable\riscv\include\freertos",
    "-I$rt\config\include",
    "-I$rt\config\include\freertos",
    "-I$rt\config\riscv\include",
    "-I$rt\config\riscv\include\freertos",
    "-I$rt\esp_additions\include",
    "-I$rt\esp_additions\include\freertos"
)
& $gcc -fsyntax-only -std=gnu17 -Wall -Wextra -Werror -DESP_PLATFORM @inc "$comp\av_live.c"
if ($LASTEXITCODE -ne 0) { $failed = $true } else { Write-Host 'PASS: riscv32-esp-elf-gcc -fsyntax-only -std=gnu17 -Wall -Wextra -Werror (exit 0)' }

Write-Host '== 5. source sha256 =='
Write-Host ("av_live.c  " + (Get-FileHash "$comp\av_live.c" -Algorithm SHA256).Hash.ToLower())
Write-Host ("av_live.h  " + (Get-FileHash "$comp\av_live.h" -Algorithm SHA256).Hash.ToLower())

if ($failed) { Write-Host 'SELFTEST RESULT: FAIL'; exit 1 }
Write-Host 'SELFTEST RESULT: ALL PASS'
exit 0
