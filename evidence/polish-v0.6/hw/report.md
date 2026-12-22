# Token Dial v0.6 · D7 硬件与构建预检报告

> 日期：2026-12-22（静态预检，不刷机、不跑共享 build/sim、不触碰设备）。
> 范围：`D:\Mosaico\agent_vane_ws`（wrapper/project）、`D:\Mosaico\token_dial`（产品文档/证据）、`D:\Mosaico\docs\mosaico-tech`。
> 本报告及 `static_preflight.py` 只写入 `D:\Mosaico\token_dial\evidence\polish-v0.6\hw\**`。
> 采集时刻说明：D1/D2 在预检期间并行落盘；本次最终运行已看到 `av_live.c`、`av_hw.c`、v0.6 `CMakeLists.txt`、`game.sim.json` 与 `app_game_runtime.c`。**主代理在 14:16 完成了 wrapper reconfigure**：`project_description.json`/`compile_commands.json` 已包含 `av_live.c`/`av_hw.c` 与 ESP-Iris include；但 `av_live.c.obj`/`av_hw.c.obj` 尚未生成，`libapp_game_runtime.a`（13:15）、`token_dial.elf/bin`（13:16）仍是 v0.5 产物——**实际编译/链接待主代理执行**，预检的 1 条 warning 就是这一点。

## 0. 结论速览

- **构建依赖**：wrapper 构建（174 个组件，target `esp32s31`）已有 `esp_iris`（本地组件，`include/esp_iris.h`）、`espressif__esp_board_manager` 0.7.6、`examples_common`（本地工具链组件，`include/raylib_lite_example_board.h`）、`nvs_flash`（IDF 组件，已链接且 include 路径已在 `app_game_runtime` 编译命令中）。`app_game_runtime/CMakeLists.txt` 已加入 `av_live.c`/`av_hw.c`、`PRIV_REQUIRES ... nvs_flash esp_iris`，`game.sim.json` 已加入两文件；14:16 reconfigure 后的 `compile_commands.json` 已包含 `av_live.c`/`av_hw.c` 条目和 `ESP-Iris/components/esp_iris/include`。**剩余阻塞是实际 compile/link 尚未运行**（v0.5 归档/ELF 尚未更新）。
- **ESP-Iris RPC**：`0x2001/1` **无冲突**；产品已用 4/8 个 RPC 处理器槽位（OTA `0x1200/1`、`0x1200/2`、Recovery `0x7fff/2`、Pointer `0x1001/1`），加 live 后为 5/8。`esp_iris_rpc_register` 可在 `esp_iris_start()` 之前或之后调用；实际产品启动顺序是 `esp_iris_boot_probe()` → `iris_ota_support_start()`（注册 3 个 RPC 并 `esp_iris_start()`）→ board create/attach（注册 pointer）→ game `initialize()` → `av_live_init()` 注册 `0x2001/1`，Iris 已运行。RPC body 上限 `CONFIG_ESP_IRIS_RPC_BODY_BYTES=1024`，64B 包与 1B status 响应均安全；handler 在 Iris worker 上**不能阻塞**。注意 `av_live.h` 的 5 参数 `av_live_rpc_handler` 与 ESP-Iris 6 参数 `esp_iris_rpc_handler_t` 不一致，D1 已在 `av_live.c` 中用 `live_iris_rpc_handler` 适配器注册（已静态验证）。
- **Host 推包**：推荐 `python mosaico.py --json iris rpc 0x2001 1 --project projects/token_dial --device-id <id> --payload-hex <128 hex>`（`--payload-hex` 已在 `mosaico_cli` 实现，会自动启动/复用项目 Gateway）。直接 `esp_iris.py ctl ... rpc-raw` **只支持 `--payload`（UTF-8 文本）或 `--payload-base64-stdin`（base64 stdin），没有 `--payload-hex`**，且**必须已有 Gateway** 在监听（默认 `http://127.0.0.1:8443` 或 `--url`）。
- **触觉**：`examples_common/include/raylib_lite_example_board.h` 声明 `raylib_lite_example_board_haptic_init/set`（`esp_err_t`，强度 `uint8_t 0..100`），实现在 board 组件 `esp-mosaico` 的 `board.c` → `mosaico_hardware_haptic_set`（GPIO8，LEDC 20 kHz/10-bit，>`100` 返回 `ESP_ERR_INVALID_ARG`，**没有时长参数**）。`app_game_runtime` 的 `REQUIRES examples_common` 已导出头文件，最终 ELF 链接 board 库（`libesp-mosaico.a`，map/nm 已验证）。host sim 不链接 `board.c` 也不提供 IDF 头，必须 `#if defined(ESP_PLATFORM)` 全 no-op。30 Hz tick 粒度约 ±33 ms；如需更准可复用已编译的 `examples_common/native_feedback.c`（`esp_timer` 控制关断，`native_feedback.h` 可见）。
- **IMU**：wrapper 使用 `native_module_main.c` 的 weak 默认板配置：`enable_imu=true`、`imu_sample_ms=20`（50 Hz）、`touch_points=2`；项目内无强覆盖。事件路径：BMI270（探 0x69→0x68，100 Hz，±4 g）→ `mosaico_hardware_imu_read` g → `board.c` IMU event 发 `x/y/value = (int32_t)(g*1000)` → `native_module_main.c` 填 `raylib_lite_game_input_v1_t` 的 `type=RAYLIB_LITE_GAME_INPUT_IMU`、`value_x/value_y/value_z`（`/1000.0f`，单位 **g**）。`docs/hardware-fusion.md` 依据：官方示例 `az <= -0.70 g`、持续 `0.8 s`；轴映射未在真机标定（旧 claw 有 90° 旋转），需物理翻面验证。D2 当前用 30 Hz `clock_ticks` 计 24/9 ticks（不是按 50 Hz 事件计数），逻辑正确；建议补 ax/ay 平面门限、唤醒后再武装延迟与休眠时停马达。
- **仍未接硬件**：BQ27220（board devices 无 battery，wrapper 无 BSP/battery 组件，packet 的 `battery_soc` 来自 host）、CO5300 AOD/亮度（display 由 raylib presenter 独占，board 无亮度/AOD API）、AI 按键（board devices 无 button，board.c 不发 button 事件）、声音（ES8311/NS4150B 在 devices 但 `init_skip=true`，`board.c .audio=NULL`，runtime 未调用任何音频 API，所以实际未初始化/无声）。
- **Preflight 结果**：`status=pass`，`26 pass / 1 warn / 0 fail`，exit 0；唯一 warning 是 `wrapper.build_artifacts_freshness`：reconfigure 已包含 v0.6 源/Iris include，但 `av_live.c.obj`/`av_hw.c.obj` 缺失、`libapp_game_runtime.a` 与 `token_dial.elf/bin` 仍早于 v0.6 源码；主代理实际编译/链接后复跑即可消除。

---

## 1. 构建依赖核实

### 1.1 Wrapper 构建事实（`project_description.json` / `dependencies.lock` / `CMakeCache.txt`）

Wrapper build 路径：
`D:\Mosaico\agent_vane_ws\.codex-runs\mosaico\raylib-iris\token_dial-bmgr-e2412caf0226\project\build\`
（14:16 reconfigure 后 `project_description.json`/`compile_commands.json` 已含 `av_live.c`/`av_hw.c` 源码条目与 ESP-Iris include；`dependencies.lock` 12-21 22:26；`CMakeCache.txt` 12-21 22:50；但 `libapp_game_runtime.a` 13:15、`token_dial.elf/bin` 13:16 仍是旧产物，需实际 compile/link。）

| 组件 | 类型 / 来源 | 头文件 / 库 | 核实结果 |
| --- | --- | --- | --- |
| `esp_iris` | 本地组件，`raylib_lite_iris_app.cmake:69` 通过 `EXTRA_COMPONENT_DIRS` 加入 `submodule/esp-mosaico-utils/ESP-Iris/components/esp_iris`；不在 `dependencies.lock` 的 registry 依赖里，无需加 `idf_component.yml` | `include/esp_iris.h`；`build/esp-idf/esp_iris/libesp_iris.a` | 已链接；`build_components` 含 `esp_iris`；`CONFIG_ESP_IRIS_ENABLE=1` |
| `espressif__esp_board_manager` | Registry `espressif/esp_board_manager` **0.7.6** | `managed_components/espressif__esp_board_manager/`；库已生成 | 已链接 |
| `examples_common` | 本地工具链组件 `...\.codex-runs\mosaico\toolchains\raylib-lite-engine\040b84e...\examples\common_components\examples_common` | `include/raylib_lite_example_board.h`、`include/native_feedback.h`、`native_module_main.c`、`native_feedback.c`；`libexamples_common.a` | 已链接；`build_component_info.examples_common.rsrcs` 含 `native_module_main.c`/`native_feedback.c` |
| `nvs_flash` | IDF 组件 `D:\Mosaico\esp-idf\components\nvs_flash` | `include/nvs_flash.h`；`build/esp-idf/nvs_flash/libnvs_flash.a` | 已链接；`app_game_runtime` 编译命令含 `-ID:/Mosaico/esp-idf/components/nvs_flash/include` |
| `esp-mosaico`（板级 adapter） | 工具链板目录 `examples/boards/esp-mosaico`，组件名 `esp-mosaico`（`RAYLIB_LITE_BOARD`） | `board.c`、`mosaico_hardware.c`、`mosaico_setup_imu.c`、`mosaico_audio_codec.c` 等；`libesp-mosaico.a` | 已链接；`main` 通过 `raylib_lite_iris_link_game_board()` 链接 |
| `esp_mosaico_raylib_iris` | 本地组件 `mosaico-tools/components/esp_mosaico_raylib_iris` | `native_services.c`、`iris_display_input.c` | 已链接（`native_module_main.c` 的 `RAYLIB_LITE_NATIVE_SERVICES_ENABLED=1` 已核实在编译命令中） |
| `esp_mosaico_app_recovery` | 本地组件 `mosaico-tools/components/esp_mosaico_app_recovery` | `iris_ota_support.c` | 已链接；负责 `esp_iris_start()` 与 3 个产品 RPC |

其他关键版本（`dependencies.lock`）：`espressif2022/raylib-lite-engine 0.1.1`、`espressif2022/bmi270 1.1.0~2`、`espressif/esp_codec_dev 2.0.0-rc2`、`espressif/esp_lcd_co5300 2.2.0`、`espressif/esp_display_present 1.0.2`、IDF `6.2.0`、CMake cache `IDF_VER="7b9cc1ac"`（与仓库 pin 的 `7b9cc1ac79f865983f59bb8ff3ff43eb74ff1dbe` 前 8 位一致）。**没有** `esp-mosaico-bsp`、battery、button 组件（`build_components` 未列出）。

### 1.2 `app_game_runtime/CMakeLists.txt` 确切要求与现状

当前文件已满足（预检通过）：

```cmake
idf_component_register(SRCS "app_game_runtime.c"
    ... "av_live.c" "av_hw.c"
    INCLUDE_DIRS "include"
    PRIV_INCLUDE_DIRS "private"
    REQUIRES examples_common
    PRIV_REQUIRES app_game raylib-lite-engine nvs_flash esp_iris)
target_compile_definitions(${COMPONENT_LIB} PRIVATE RAYLIB_LITE_GAME_NATIVE=1)
```

- **确切组件名**：`esp_iris`（不是 `ESP-Iris`/`esp_iris_component`）；头路径 `submodule/esp-mosaico-utils/ESP-Iris/components/esp_iris/include/esp_iris.h`；`PRIV_REQUIRES esp_iris` 足够，因为只有 `av_live.c` 私有包含 `esp_iris.h`（`av_live.h` 公开头不含 `esp_iris.h`，保持 host 可编译）。如果未来在公开头暴露 Iris 类型才需要移到 `REQUIRES`。
- **`nvs_flash` 现状**：保持 `PRIV_REQUIRES` 中，`av_prefs.c` 在 `#if defined(ESP_PLATFORM)` 下用 `nvs_flash_init/nvs_open/...`；编译命令已有 nvs include 路径。**不要**在加 `esp_iris` 时删掉 `nvs_flash`。
- **`examples_common` 现状**：在 `REQUIRES`（公开），`app_game_runtime` 的所有编译单元可见 `examples_common/include`；`av_hw.c` 设备分支包含 `raylib_lite_example_board.h` 的关系成立。`examples_common` 的 `native_module_main.c` 由 wrapper 的 `main` 使用；`main/CMakeLists.txt` 的 `PRIV_REQUIRES app_game_runtime examples_common ${RAYLIB_LITE_BOARD}` + wrapper cmake 的 `target_link_libraries(main PUBLIC board)` 负责链接 `libesp-mosaico.a`。
- **`game.sim.json`**：已加入 `av_live.c` 和 `av_hw.c`；host runner `host/run_game.py` 只编译 manifest 内的源码 + Engine host 源码，不链接 CMake 组件。
- **重建提示**：当前 `project_description.json`/`compile_commands.json` 是 v0.5 构建快照（`build_component_info.app_game_runtime.sources` 仍无 `av_live.c`/`av_hw.c`，编译命令无 ESP-Iris include）。主代理重建 wrapper 后，`preflight.py` 会验证 build 是否包含新源与 include；若构建时报缺失头，先确认 `PRIV_REQUIRES esp_iris` 生效、然后核对新的 `compile_commands.json`。

### 1.3 Host sim vs Iris target 条件编译

| 维度 | Host sim（`host/run_game.py:158-206`，`game_cli.py sim`） | Iris/IDF wrapper 编译（`compile_commands.json` 实测） |
| --- | --- | --- |
| 平台宏 | **无** `-DESP_PLATFORM`；有 `-DRAYLIB_LITE_HOST_SIMULATION=1` | **有** `-DESP_PLATFORM`、`-DRAYLIB_LITE_GAME_NATIVE=1`、`-DIDF_VER="7b9cc1ac"`；IDF 编译确实定义 `ESP_PLATFORM`（不是猜测，已在 `app_game_runtime.c`/`av_live.c`/`native_module_main.c`/`esp_iris` 编译命令行确认） |
| 标准/告警 | `-std=c11 -Wall -Wextra -Werror -O3` | `-std=gnu23 -Wall -Werror`（外加 `-Wextra`、若干 `-Wno-error=...`，见 §1.4） |
| include | Engine host + `examples/common_components/examples_common/include`；**无 ESP-IDF / board 库** | `config/`、项目组件、`examples_common/include`、`raylib_lite`、`nvs_flash/include`、**`ESP-Iris/components/esp_iris/include`**（14:16 reconfigure 后已确认） |
| 设备符号 | 无 `board.c`/`esp_iris`/ESP-IDF 符号 | `libesp-mosaico.a`、`libesp_iris.a`、`libexamples_common.a` 在最终链接命令中（map 已验证 `raylib_lite_example_board_haptic_*`、`esp_iris_start` 等） |

条件编译风险（已核对当前 D1/D2 代码，均通过预检）：
- `av_live.c`：`#if defined(ESP_PLATFORM)` 内才 include `esp_iris.h`/`esp_err.h`/FreeRTOS 头，并定义 `live_iris_rpc_handler`；host 分支提供无 IDF 版本。`av_live_rpc_handler` 在 host 用布局镜像结构体，device 传 `esp_iris_rpc_request_t*`；字段顺序/类型一致（device 32-bit 下同布局，host 测试用镜像结构体）。
- `av_hw.c`：同样仅在 `ESP_PLATFORM` 分支 include `esp_err.h` / `raylib_lite_example_board.h` 并调用 `raylib_lite_example_board_haptic_*`；host 分支 `hw_write` no-op、`s_available=false`。**注意** host 的 include 路径里虽然有 `examples_common/include`，但 `raylib_lite_example_board.h` 自身 `#include "esp_err.h"`，host 没有 IDF，所以即使头文件可见也绝不能无条件 include。
- 共享源码需兼容 host 的 `-std=c11`（不要用 C23 专属语法）；`av_live.h` 的 `_Static_assert` 在 C11 合法。
- host 下 `av_live_init/shutdown` 是空函数，`av_live_set_packet/get_view` 仍可纯 C 测试（tick 由调用方给）；host `av_hw_*` 全部 no-op，不产生符号依赖。

### 1.4 编译/链接/告警风险与规避

1. **`-Werror` 与 `-Wformat-truncation`**：设备编译命令含 `-Wall -Werror -Wextra`，且未禁用 `format-truncation`（也没有 `-Wno-error=format-truncation`）；GCC 的 `-Wformat-truncation` 在 `-Wall` 下启用，`snprintf` 到定长字段可能直接变 error。host 也是 `-Wall -Wextra -Werror`。规避：
   - 新代码不要用未检查返回值的 `snprintf` 写 `reset_clock[8]`/`week_reset_clock[16]`/小 buffer；用 `snprintf` 并检查 `n < 0 || n >= cap`，或像 D1 `av_live.c` 那样手写定界循环；避免 `strncpy`/`strncat` 截断告警（`-Wstringop-truncation` 同样在 `-Wall` 下）。
   - `state_json()` 里已有 `snprintf` 并检查 `size < 0 || size >= capacity`（v0.5 已通过），新增字段时保持检查。
2. **`esp_iris.h` 可见性**：缺少 `PRIV_REQUIRES esp_iris` 时编译直接 `fatal error: esp_iris.h: No such file or directory`；当前源码 CMake 已加，14:16 reconfigure 后 `compile_commands.json` 已出现 `-I.../ESP-Iris/components/esp_iris/include` 与 `av_live.c`/`av_hw.c` 条目。不要把 `esp_iris` 加到 `REQUIRES`（公开暴露 IDF 类型会破坏 host sim / 公共头最小化）。
3. **RPC handler 签名不匹配**：`av_live.h:61-62` 公开的是 5 参数 `int (*)(const void*, uint8_t*, size_t, size_t*)`，而 `esp_iris_rpc_register` 要求 6 参数 `esp_err_t (*)(const esp_iris_rpc_request_t*, uint8_t*, size_t, size_t*, void*)`。直接传会编译失败（`-Werror` incompatible pointer）或 UB。D1 已实现 `live_iris_rpc_handler` 适配器（`av_live.c:358-367`）；保持它不要删。
4. **链接**：`av_hw.c` 调用 `raylib_lite_example_board_haptic_*`，符号在 `libesp-mosaico.a`（`board.c` 定义、`mosaico_hardware.c` 实现 motor 控制）。当前通过 `main` 的 `raylib_lite_iris_link_game_board()` 与 `WHOLE_ARCHIVE` 链接；若未来调整 `main` 依赖或 wrapper cmake，需保持 board 库链接。`examples_common` 已在 `REQUIRES`，头文件路径无需额外 include dirs。
5. **`av_live.c` 设备分支**：用了 `portMUX_TYPE`/`taskENTER_CRITICAL`（include `freertos/FreeRTOS.h`）与 `heap`/`esp_iris`；IDF 组件 build 提供 FreeRTOS include（当前 reconfigure 已生成 `av_live.c`/`av_hw.c` 编译条目，但对象尚未编译；实际 build 时如果报 FreeRTOS 头缺失，检查 `esp_iris`/`freertos` 的传递 include 并考虑在 `PRIV_REQUIRES` 加 `freertos`，通常 IDF 已全局给出）。`av_live.c` 没有 `snprintf`，无 format-truncation 风险。
6. **reconfigure 已完成、实际编译/链接未完成**：`project_description.json`/`compile_commands.json`（14:16）已更新，但 `av_live.c.obj`/`av_hw.c.obj` 尚未生成，`libapp_game_runtime.a`（13:15）、`token_dial.elf/bin`（13:16）仍是旧产物；静态预检只能验证配置/源码/头/旧构建基线，**不能**替代主代理的 `python mosaico.py game build --target iris ...` 实际编译链接。构建后应检查 `av_live.c.obj`/`av_hw.c.obj` 存在、`token_dial.elf` mtime 更新且 `token_dial.map` 含 `av_live_init`/`av_hw_init`/`live_iris_rpc_handler`/`raylib_lite_example_board_haptic_set` 等符号；复跑 `static_preflight.py` 让 `wrapper.build_artifacts_freshness` 从 warn 变 pass。
7. **设备/刷机边界**（来自 `docs/mosaico-tech` 与仓库规则）：本预检不运行 `idf.py flash`/`esptool`/直接串口；设备安装/恢复走 `python mosaico.py`（Vibe Mode/Recovery）。`hardware-and-runtime-facts.md` 的显示独占/刷机注意事项仍适用于真机验证；不要触碰受保护 Desk/启动规则。

---

## 2. ESP-Iris RPC

### 2.1 `esp_iris_rpc_register` 前提与生命周期

- API（`esp_iris.h:237-242`）：`esp_err_t esp_iris_rpc_register(uint16_t service_id, uint16_t method_id, esp_iris_rpc_handler_t handler, void *user_ctx)`；handler 类型 `esp_err_t (*)(const esp_iris_rpc_request_t *request, uint8_t *response, size_t response_capacity, size_t *response_size, void *user_ctx)`（`esp_iris.h:68-79`）。
- 实现（`esp_iris_services.c:497-532`）：
  - `service_id == 0 || method_id == 0 || handler == NULL` → `ESP_ERR_INVALID_ARG`。
  - 重复 `(service_id, method_id)` → `ESP_ERR_INVALID_STATE`；表满（`CONFIG_ESP_IRIS_MAX_RPC_HANDLERS=8`）→ `ESP_ERR_NO_MEM`。
  - 通过 `service_state(true)` **惰性分配** service state（`CONFIG_ESP_IRIS_SERVICE_STATE_PSRAM=1`，PSRAM 分配；`esp_iris_services.c:162-191`）；**不要求 `esp_iris_start()` 已调用**，也不检查 lifecycle。注册表项在后续请求分发时按需查表，所以 **start 前/后注册都合法**；状态在无 handler 且无资源时由 `maybe_release_state()` 释放，但只要有注册 handler 就保留。
  - 调用是短临界区；建议仅在启动/初始化路径注册（产品注释也如此），不要在高频循环注册/注销。
  - `esp_iris_rpc_unregister` 在 executor busy（有 RPC/服务执行中）返回 `ESP_ERR_INVALID_STATE`（`esp_iris_services.c:534-560`）；D1 `av_live_shutdown()` 在收到 `INVALID_STATE` 时保留 `s_registered` 以便重试（`av_live.c:387-395` 附近）。
- **产品启动顺序（已核实源码）**：
  1. `native_module_main.c:215` `app_main()` → `if (RAYLIB_LITE_NATIVE_SERVICES_ENABLED)`：`raylib_lite_native_services_get()->boot()`（`native_services.c:11-17`）。
  2. `boot()`：`esp_iris_boot_probe()` → `iris_ota_support_start()`（`iris_ota_support.c:341-354`）：初始化 NVS partitions、注册 `0x1200/1`、`0x1200/2`、`0x7fff/2`，然后 **`esp_iris_start()`**。
  3. `raylib_lite_example_board_create()`（`native_module_main.c:243`）→ `s_services->attach()`（`:264`）→ `mosaico_iris_display_input_register()` 注册 screen backend 与 pointer RPC `0x1001/1`（`iris_display_input.c:236-244`）。
  4. `raylib_lite_game_app_run()` → `game_start()` → `module->initialize()`（`app_game_runtime.c:688-707`）→ `av_live_init()`（`:698`）注册 `0x2001/1`。**此时 Iris 已经 start**；注册后立即可被 RPC 调度查到。
  5. `av_live_init()` 失败（表满/重复/disabled）当前静默忽略；`av_live_available` 没有外显。若排障需要可在设备分支加 `ESP_LOGW`，但不是功能阻塞。
- `esp_iris_start()` **由系统产品 glue（`esp_mosaico_raylib_iris`/`esp_mosaico_app_recovery`）负责**；`app_game_runtime`/`av_live` 不应调用/停止 Iris。
- 验证标志：`compile_commands.json` 中 `native_module_main.c` 有 `-DRAYLIB_LITE_NATIVE_SERVICES_ENABLED=1`；`native_services.c`/`iris_ota_support.c`/`iris_display_input.c` 均已链接（map 有 `iris_ota_support_start`、`mosaico_iris_display_input_register`）。

### 2.2 Service ID `0x2001` 冲突检查

- 框架保留/产品注册的 RPC 对（静态扫描）：
  - ESP-Iris profiles（`esp_iris_service_profiles.h:9-13`）：Pointer `0x1001/1`、Recovery `0x7fff/2`。
  - 产品 recovery（`iris_ota_support.c:40-44,347-353`）：OTA state `0x1200/1`、OTA accept `0x1200/2`、enter-recovery `0x7fff/2`。
  - 产品 pointer（`iris_display_input.c:236-240`）：`0x1001/1`。
  - 结论：产品实际 4 个 RPC 槽，`0x2001/1` 未占用；注册后 5/8，剩 3 槽。
- 全量扫描 `ESP-Iris/components/esp_iris/{include,src,protocol}` 未发现 `0x2001`；examples 使用 `0x1100`/`0x1200`/`0x1300`/`0x1400`，test app 用 `0x7ffe`，均非产品路径。
- `CONFIG_ESP_IRIS_MAX_RPC_HANDLERS=8`、`CONFIG_ESP_IRIS_RPC_BODY_BYTES=1024`、`CONFIG_ESP_IRIS_SERVICE_STATE_PSRAM=1`、`CONFIG_ESP_IRIS_TRANSPORT_USB=1` 均在 build `sdkconfig.h` 确认；`CONFIG_ESP_IRIS_TRANSPORT_TCP` 未定义（当前 wrapper 只启用 USB Iris，与 `raylib_lite_iris.defaults` 一致）。

### 2.3 RPC 请求/响应规则（`esp_iris_services.c:1280-1391`，`protocol/spec.md:482-495`）

- **请求**：wire payload 前 12 字节头 `service_id:u16, method_id:u16, deadline_ms:u32, body_size:u16, reserved:u16`；必须 `payload_size == 12 + body_size`、reserved=0、`body_size <= CONFIG_ESP_IRIS_RPC_BODY_BYTES`（1024）。handler 收到的 `request->payload` 是 body 起始，`payload_size` 是 body 字节数（`esp_iris_rpc_request_t` 还带 `service_id/method_id/request_id/deadline_ms`）。64B AVL1 包完全在 1024B 内。
- **响应**：调用 handler 前 `response_size=0`；handler 得到 `response_capacity = 1024`。handler 返回 `esp_err_t`；若 `*response_size > 1024` 或超 wire 上限，被改为 `ESP_ERR_INVALID_SIZE` 且 size=0；超过 `deadline_ms` 也会改为 `ESP_ERR_TIMEOUT` 并丢响应。响应 wire `service_id:u16, method_id:u16, result:i32, body_size:u16, reserved:u16, body[]`。handler 在 **Iris worker 任务**执行，`protocol/spec.md:493-494` 明确不得阻塞。
- `av_live.c` 适配器行为：`esp_iris_rpc_request_t*` → `av_live_rpc_handler()`；检查 `payload_size == 64`，校验 magic/version/range/flags/sequence；合法且 sequence 递增才提交，写 `response[0] = 0x00`（accepted）或 `0x01`（rejected），`*response_size=1`；返回 `0` → 适配器 `ESP_OK`。即应用级拒绝也以 `ESP_OK` + status 0x01 返回；客户端要解码 body。
- **D1 校验要点（`av_live.c:live_validate/live_commit`）**：magic 必须 `AVL1`，version=1，provider 0..2，phase 0..8，hero_left_pct -1..100，week 0..100，eta -1..100000，overage 0..100，age 0..100000，**flags bit0 必须为 1**（`LIVE_FLAG_LIVE`；其他位忽略），reset_seconds 0..10000000，battery_soc 0..100；`reset_clock`/`week_reset_clock` 清洗为可打印 ASCII、遇到 NUL 停止、空则回退 `--:--`；`sequence` 首次任意、之后必须**严格递增**；reserved 被清零/忽略。RPC 接收包先标记 `s_rx_pending`，主循环首次 `av_live_get_view/age_ticks` 时用主循环 tick 锚定 `rx_tick`，fresh 判定 `age <= 450`（15s@30Hz），倒计时由 `reset_seconds - age_ticks/30` 计算，回绕安全。

### 2.4 Host 端发送命令（已验证 CLI 参数）

#### A. 推荐：`mosaico.py iris rpc`（自动管理项目 Gateway）

参数来自 `mosaico_cli/cli.py:533-551` 和 `commands.py:338-375`（已本地跑 `python mosaico.py iris rpc --help` 验证）：
`mosaico.py iris rpc <service_id> <method_id> [--device-id ID] [--project PROJECT] [--payload-hex HEX | --payload TEXT] [--deadline-ms MS] [--gateway-profile P]`，全局 `--json` 可放任意位置（`_normalize_globals`）。`invoke_rpc` 内部把 `--payload-hex` 解码为 bytes，再转 base64 通过 stdin 传给 `iris_gateway/cli.py ctl rpc-raw`，并先 `ensure_gateway()` 启动/复用**项目 Gateway**（无需手动起 Gateway；项目 Gateway 端口是随机/项目会话管理的，例如历史日志中 `127.0.0.1:58282`）。

可直接复制的示例（工作区根目录执行；`<DEVICE_ID>` 可省略当只有一台 owned/connected 设备）：

```powershell
cd D:\Mosaico\agent_vane_ws
python mosaico.py --json iris rpc 0x2001 1 `
  --project projects/token_dial `
  --device-id <DEVICE_ID> `
  --payload-hex 41564c3101000101350046007800000000000100100e0000570032323a34300000004d4f4e2030303a3030000000000000000100000000204969000000000000 `
  --deadline-ms 3000
```

上面 hex 是 `preflight.py` 生成的合法 64B 样例：`AVL1`、version 1、provider 1（CODEX）、phase 1（PACE）、hero 53%、week 70%、eta 120、overage 0、age 0、flags 1、reset_seconds 3600、battery_soc 87、`22:40`、`MON 00:00`、sequence 1、observed_unix 1766400000（小端）。

返回 JSON 形状（`commands.py:368-375` + `gateway.py:1194-1195` + `cli.py:932-933`）：
`{"ok": true, "command": "rpc", "status": "succeeded", "device_id": "...", "response": {"operation": {...}, "payload_base64": "...", "response_bytes": 1}, "gateway_started": ..., "log": ...}`。解码 body：

```powershell
python mosaico.py --json iris rpc 0x2001 1 --project projects/token_dial --payload-hex <hex> --deadline-ms 3000 |
  python -c "import sys,json,base64; d=json.load(sys.stdin); r=d['response']; b=base64.b64decode(r.get('payload_base64') or ''); print('bytes=',len(b),'status=',b.hex() if b else None,'op=',r.get('operation',{}).get('status'))"
```

`status=00` 表示包被接受并提交（UI 下一次渲染显示 LIVE）；`01` 表示应用层拒绝（magic/version/范围/flags bit0/sequence 非递增等），此时**不会**刷新 live 年龄。注意：**每次心跳/重发必须递增 `sequence`**，重复发同一 sequence 会被 0x01 拒绝，也不会延长 15s fresh 窗口；D4 的 `push_device.py` 负责递增。

#### B. 直接 `esp_iris.py ctl rpc-raw`（需要已有 Gateway，且只支持 base64 stdin）

路径：`D:\Mosaico\agent_vane_ws\submodule\esp-mosaico-utils\ESP-Iris\components\esp_iris\tools\esp_iris.py`；实现 `iris_gateway/cli.py:697-714, 1082-1097`。`rpc-raw` 参数是 `device service_id method_id`，**没有 `--payload-hex`**；`--payload` 是 UTF-8 文本（不是 hex），二进制用 `--payload-base64-stdin`；`service_id/method_id` 用 `int(x, 0)` 支持 `0x2001`/`1`。`ctl` 的 `--url`/`--json` 必须放在 `ctl` 后、`rpc-raw` 前；`ctl` 只是 Gateway HTTP 客户端，**必须先有 Gateway 在运行并拥有该设备**（默认 profile URL `http://127.0.0.1:8443`，或 `--url`/`--profile`；若用项目 Gateway，其端口不是固定 8443，需从 `projects/token_dial/.gateway/gateway.log` 或连接信息取）：

```powershell
$irisPy = "C:\Users\16super\AppData\Local\esp-mosaico\runtimes\esp-iris\cf153d9cefa30290\py3.12\Scripts\python.exe"
$b64 = "QVZMMQEAAQE1AEYAeAAAAAAAAQAQDgAAVwAyMjo0MAAAAE1PTiAwMDowMAAAAAAAAAABAAAAACBJaQAAAAAAAA=="
$b64 | & $irisPy "D:\Mosaico\agent_vane_ws\submodule\esp-mosaico-utils\ESP-Iris\components\esp_iris\tools\esp_iris.py" `
  ctl --url http://127.0.0.1:8443 --json rpc-raw "DEVICE_ID" 0x2001 1 --payload-base64-stdin --deadline-ms 3000
```

（`$irisPy` 是 CMakeCache `ESP_IRIS_PYTHON` 路径，可按环境替换为已安装 Gateway 依赖的 Python；不要用不带 gateway 依赖的裸 Python 直接跑 `cli.py`。）`ctl rpc` 是给已编目 method 名的 JSON RPC，不适用于原始 0x2001，务必用 `rpc-raw`。建议优先用 A，避免手工管理 Gateway/端口/设备归属。

---

## 3. 硬件触觉（Haptic）

### 3.1 声明、可见性、链接

- 声明（`examples/common_components/examples_common/include/raylib_lite_example_board.h:46-48`）：
  `esp_err_t raylib_lite_example_board_haptic_init(void);`
  `esp_err_t raylib_lite_example_board_haptic_set(uint8_t strength);`
  注释明确 strength `0..100`，0 停；**无 duration 参数**。
- `app_game_runtime` 的 `REQUIRES examples_common` 导出该 include 路径（已在 `compile_commands.json` 看到 `.../examples_common/include`），所以设备上 `av_hw.c` 可以看到声明；host 上 header 虽在 include 路径里但依赖 `esp_err.h`（IDF），不能在 host 分支 include。
- 定义在板级组件 `esp-mosaico`：
  - `board.c:67-75`: `haptic_init()` → `mosaico_hardware_haptic_set(0)`；`haptic_set(strength)` → `mosaico_hardware_haptic_set(strength)`。
  - `mosaico_hardware.c:149-157`: `strength > 100` → `ESP_ERR_INVALID_ARG`；取 `"vibration_motor"` device handle；`ledc_set_duty_and_update(..., strength * 1023 / 100, 0)`；`MOTOR_MAX_DUTY=1023`。
  - `board_devices.yaml:97-102` + `board_peripherals.yaml:58-68`：`vibration_motor` LEDC low-speed channel 1 / timer 1，GPIO8，20 kHz，10-bit，默认 duty 0；**无 init_skip**。`esp_board_manager_init()`（`board.c:285`）会初始化它（实测 `esp_board_device_init_all` 跳过 `init_skip` 设备，`vibration_motor` 不在其中），因此 `initialize()` 调 `av_hw_init()` 时板级 motor handle 已就绪；`haptic_init` 写入 0 作为安全初始化。
  - 链接：`board.c`/`mosaico_hardware.c` 编译进 `libesp-mosaico.a`，`main` 通过 `raylib_lite_iris_link_game_board()` 链接，最终 map 含 `raylib_lite_example_board_haptic_init/set` 与 `mosaico_hardware_haptic_set`；无需把 `esp-mosaico` 加进 `app_game_runtime` 的 CMake 依赖（头在 examples_common，实现在最终链接的 board 库）。
- host sim：`host/run_game.py` 不含 `board.c`/ESP-IDF，也不链接 board 库；host 分支必须 no-op（verification passed）。`av_hw_haptic_available()` 在 host 返回 false。

### 3.2 调用时机、强度/时长、非阻塞与建议

- **建议调用时机**：
  - `av_hw_init()`：在模块 `initialize()` 里（board create 之后；D2 当前在 `app_game_runtime.c:699`）；设备分支调用 `raylib_lite_example_board_haptic_init()`，失败则置 unavailable（后续不调用 `haptic_set`，静默降级）。
  - 事件触发：用户 tap/设置调整/phase/provider 切换/告警跃迁；仅当 `ui.haptics_on` 为真，且受 `ui.haptics_strength`（LIGHT 35% / STANDARD 60%）与静音语义约束（D2 已实现 `haptics_pulse`/`haptic_*`，`haptics_on=false` 时 `av_hw_haptic_stop()`）。
  - `av_hw_tick()`：在 30 Hz `update()` 每 tick 调一次（D2 当前 `app_game_runtime.c:794`）。
  - `av_hw_shutdown()`：模块 `shutdown()` 调（`app_game_runtime.c:716`），必须先 `av_hw_haptic_stop()` 写 0；**生命周期已验证安全**：`native_module_main.c:289` `raylib_lite_game_app_run()` 返回前在 `game_app.c:215-219` 调 `on_stop` → `game_stop` → module `shutdown`，之后才 `cleanup_board` → `raylib_lite_example_board_destroy()`（board manager deinit）。不要在 board destroy 之后调用任何 haptic API（device handle 失效）；如果 `on_start` 中途失败，`started=true` 仍会调用 `on_stop`（game_app.c:173-178），所以 `av_hw_shutdown` 必须对“init 未成功”幂等（当前 D2 实现幂等）。
- **强度/时长语义**：
  - `av_hw_haptic_pulse(strength_pct, duration_ms)` 应先 clamp：strength 0（或 0..100 外）→ 截到 0/100，duration<=0 → 立即 stop，duration 上限按 `av_hw.h` 注释 `<= 600ms`；`av_hw_haptic_stop` 立即写 0 并清状态；后来的 pulse 覆盖前一个（重新设强度/截止）。
  - **时长由软件负责**，board 没有硬件定时；板级 API 只写 LEDC duty。
- **30 Hz tick 粒度**：`av_hw_tick` 若按每次调用减 1 tick 计数，则实际脉冲持续时间为 `ceil(duration_ms * 30 / 1000)` 个 tick（约 33.3 ms 每 tick）：
  - 30 ms → 1 tick ≈33 ms；40 ms → 2 ticks ≈67 ms；50 ms → 2 ticks ≈67 ms；80 ms → 3 ticks ≈100 ms；120 ms → 4 ticks ≈133 ms；160 ms → 5 ticks ≈167 ms；200 ms → 6 ticks ≈200 ms；600 ms → 18 ticks =600 ms。
  - 相对 `hardware-fusion.md` 的“误差目标 ≤20 ms”，30 Hz tick 法最多偏差约 1 tick（33 ms），无法达到 ≤20 ms；若真机触感需要更精确，可复用 **已经编进 `examples_common` 的 `native_feedback.c`**（`include/native_feedback.h`：`raylib_lite_native_feedback_init/pulse/pattern/stop`，用 `esp_timer_start_once` 在毫秒截止时写 0；其他引擎示例也用它）。`native_feedback.c` 内部就是调用 `raylib_lite_example_board_haptic_init/set`；由于 `examples_common` 在 `REQUIRES`，`av_hw.c` 设备分支可直接使用（host 分支不调用）。若保持 `av_hw.h` 的 tick 契约，则可保留 tick 实现，并注明粒度限制；混合方案（tick 兜底 + esp_timer 精准关断）也可以，但必须保证 `av_hw_shutdown` 取消 timer 并写 0，避免 board teardown 后 timer 回调访问 device handle。
- **D2 当前 `av_hw.c` 观察（已通过预检，不改本文件）**：tick 计数实现（`s_ticks_left`，向上取整），强度截到 100、时长截到 600，`haptic_init` 失败则 unavailable，`shutdown` 停；host 分支 no-op。注意 `av_hw_tick(uint32_t tick)` 参数未使用，依赖“只能 30 Hz 每 update 调一次”的约定——当前 runtime 满足；若以后 update 频率变化需重算或使用 tick 差值。`av_hw_haptic_stop` 中 `(was || true)` 是冗余写法（无害，始终写 0；可在后续清理）。
- **进入 MUTE/睡眠/面翻时的安全**：`haptics_on=false` 已 stop；face-down 触发 SLEEP 当前只发生在连续 0.8 s 后且现有脉冲 ≤200 ms，通常已自然结束；若未来加长脉冲（如 600 ms）或静音规则扩展到 DND/SLEEP，建议在进入 `SLEEP`/`face_sleep_latched`/`ui.dnd` 时显式 `av_hw_haptic_stop()`，满足 `hardware-fusion.md` 的“翻面/静止/SLEEP 立即取消未完成振动”。

---

## 4. IMU（翻面 SLEEP / 唤醒）

### 4.1 事件字段与单位（源码实测）

- 板配置（`native_module_main.c:48-58`，weak 默认，**项目/Token Dial 无强覆盖**）：
  `.touch_points=2, .enable_imu=true, .imu_sample_ms=20, .drawbuf_lines=34, .drawbuf_count=2`。
  `native_module_main.c:236` 调用 `raylib_lite_example_game_board_config(&board_config)`；`main` 没有重定义该函数。
- board create（`board.c:344-349`）：`if (c->enable_imu)` 时 `esp_board_manager_init_device_by_name("imu_sensor")` + `get_device_handle`；**失败会 `goto failed` 导致 board create 失败**（设备整机不可用）。这是当前 wrapper 的真实行为（IMU 不可用时无优雅降级，v0.5 真机可启动说明现有板子 BMI270 正常）。`board_devices.yaml:104-108` 中 `imu_sensor` 是 `init_skip: true`，所以必须由上面显式初始化。
- 采样任务（`board.c:225-253, 423-426`）：`imu_worker` 周期 `imu_sample_ms=20`（50 Hz），调用 `mosaico_hardware_imu_read(p->imu,&x,&y,&z)`；驱动（`mosaico_setup_imu.c`）BMI270 先探测 `0x69`、失败切 `0x68`（`board_devices` 配 addr 105=0x69），accel/gyro ODR 100 Hz、accel ±4 g（`BMI2_ACC_ODR_100HZ`、`BMI2_ACC_RANGE_4G`），读数 scale `4.0f/32768.0f`（g）。
- 板级事件（`board.c:239-247`）：`type=RAYLIB_LITE_INPUT_IMU`，`.x = (int32_t)(x*1000)`、`.y = (int32_t)(y*1000)`、`.value = (int32_t)(z*1000)`（毫 g 整数，截断到 1 mg 分辨率）。
- 适配层（`native_module_main.c:150-155`）：转成 `raylib_lite_game_input_v1_t`：`input.type = RAYLIB_LITE_GAME_INPUT_IMU`，`input.value_x = event->x / 1000.0f`、`value_y = ...`、`value_z = event->value / 1000.0f`（**单位 g**；`raylib_lite_game_module.h` 定义字段 `value_x/y/z`）。运行时在 `input()` 分支 `event->type == RAYLIB_LITE_GAME_INPUT_IMU` 取 `event->value_z`（D2 `app_game_runtime.c:761-762`）。
- 注意：`imu_worker` 50 Hz 事件与 `update()` 30 Hz 逻辑 tick 不同步；**不能按 IMU 事件个数计 0.8 s**（24 个事件在 50 Hz 只是 0.48 s）。D2 实现用 `clock_ticks`（只随 30 Hz `update()` 递增）与 `face_down_since_tick` 比较 `>=24/9`，时长正确；但 host 合成事件测试也必须在事件之间推进 `update()` tick，否则 `clock_ticks` 不动不会触发。
- 板配置 `enable_imu=true` 被预检脚本确认；若未来要临时关闭/改采样率，必须在 `main` 或项目内提供强符号 `raylib_lite_example_game_board_config`（目前没有）。

### 4.2 `docs/hardware-fusion.md` 依据

- §2 IMU 行（`hardware-fusion.md:32`）：BMI270(0x69)；BSP 默认 accel/gyro 100 Hz、±4 g/±2000 dps；官方 `imu_gesture` 示例用 **`az <= -0.70 g`** 判 flip、40 ms 轮询、600 ms 冷却；**【测】屏幕法向轴映射（旧 claw 记录需 90° 旋转）、0.8 s 窗口与唤醒再武装阈值**；【缺】拿起/敲击无官方 API。
- §4.1（`hardware-fusion.md:164-172`）：`bsp_imu_init→start→get_accel`；判据参考 `az <= -0.70 g` 持续 **0.8 s**，建议 0.3–0.5 s 低通/去抖；翻面→SLEEP+DND（熄屏+静音+停提醒），不进 AOD；**唤醒再武装**：触摸/AI 唤醒后先返回非翻面稳定（例如 0.5 s）再等约 1.2 s 才重新允许翻面检测，防止手拿/翻转立刻再熄屏；传感器失败/I²C 错降级为仅 DIM/timeout，不阻塞启动；轴映射必须按 Token Dial 重新标定（H8），不能照抄旧代码；翻面只控制应用睡眠，无需硬件关机；不自动正面唤醒（但 v0.6 契约 D2 加入了 `value_z >= +0.30` 连续 0.3 s 或指针按下的唤醒，需真机确认）。
- §3.2（`hardware-fusion.md:85`）：任意态（含 ACTIVE/DIM/AOD）确认面朝下 0.8 s 立即 SLEEP+DND；取消尚未开始的提示音/振动与触摸事件；SLEEP 只由触摸/AI 唤醒（v0.6 实现增加了翻回唤醒作为产品选择，需记录与文档差异）。§3.1（`hardware-fusion.md:77`）：SLEEP 暂停动画/触摸外轮询、全静音/不振动；后台心跳继续。
- §2 引脚/硬件（`docs/mosaico-tech/design/hardware-and-runtime-facts.md`、`hardware/v1.2-user-guide.md`）：BMI270 I²C 0x69；v1.2 I²C0 内部（v1.1/1.2 使用 SDA56/SCL3，v1.0 SDA0/SCL1，`mosaico_hardware.c` 通过 eFuse 版本覆盖）；马达 GPIO8；AI 键 GPIO7 低有效；BQ27220 0x55；ES8311 0x19/PA GPIO45。

### 4.3 阈值/去抖/ax/ay 建议与当前 D2 实现

- 当前 D2（`app_game_runtime.c:33-36, 48-49, 643-685`）：进入阈值 `-0.70 g`（`z <= -0.70f`）、释放回差 `z > -0.55 g` 才重置 streak（好，避免临界抖动清零）、唤醒阈值 `z >= +0.30 g`；`FACE_DOWN_TICKS=24`（0.8 s@30Hz）、`FACE_UP_TICKS=9`（0.3 s@30Hz）；仅 `ui.face_dnd && ui.power == AV_POWER_ACTIVE` 时进入面朝下休眠；无 `ui.face_dnd` 或处于手动预览状态不触发；设置 `face_sleep_latched` 区分来自翻面的睡眠；任意 pointer press 在 `face_sleep_latched` 时唤醒并吞掉手势（不泄露点击）。逻辑与 v0.6 契约基本一致。
- 建议增强（按风险从高到低）：
  1. **ax/ay 平面度门限**：仅当 `|value_x|`、`|value_y|` 低于约 `0.5–0.6 g` 才累计面朝下 streak（与 `value_z <= -0.70` 联合），避免手持倾斜/裤兜/跌落瞬间只有 z 轴瞬时低于阈值造成误睡眠；阈值需真机 H8 标定。释放/唤醒条件也可加回差。
  2. **事件连续性/新鲜度**：IMU 50 Hz 事件驱动 `imu_handle`，若某次事件后传感器停止上报（读数失败），当前逻辑会保留 `face_down_active` 状态直到下一条读数；建议在 `update()` 里记录 `last_imu_tick`，超过 ~100–200 ms 无新事件则清 streak（同时避免把 50 Hz 当 tick）。
  3. **唤醒后再武装延迟**：当前“指针按下唤醒后清空 streak，下一条 z<=-0.70 事件立即重新累计，0.8 s 后又睡”在用户仍面朝下按屏时可能再次睡眠；按 hardware-fusion §4.1 建议唤醒后要求先进入非翻面稳定（例如 `z > -0.55` 持续 0.5 s）再等 1.2 s 才允许下一轮面朝下检测；或至少按契约明确“唤醒后 0.8s 仍面朝下会再睡”的预期并真机验证。
  4. **停马达/静音**：进入 SLEEP 时调用 `av_hw_haptic_stop()`（见 §3）。
  5. **休眠时是否停 IMU**：v0.6 为简化可继续 50 Hz 采样（`board.c` 无停/启接口），但真机 SLEEP 电流与唤醒延迟需测；hardware-fusion 建议后续 `bsp_imu_stop()`/降 ODR 并在唤醒恢复，需要板级 adapter 支持（当前 board.c 未暴露）。
- **宿主合成事件 vs 真机物理验证**：host sim 可以合成 `RAYLIB_LITE_GAME_INPUT_IMU` 事件（`value_x/y/z` 单位 g），并配合每帧 `update()` 推进 30 Hz tick 验证 24/9 tick 计数、去抖、唤醒/吞点击等逻辑；但 **host 不能验证** BMI270 物理轴向（z 正负是否对应屏幕朝下/朝上）、装配偏移、I²C 探测 0x69/0x68、真实翻面时长与误触发率。真机必须物理翻面验证并记录（H8），发现轴向相反需在 board/`mosaico_setup_imu.c` 或 runtime 中调整轴映射（不要改文档假装已知）；D2 当前假定 `value_z ≤ -0.70` 即面朝下，需在前述真机验证中确认。

---

## 5. 仍未接硬件的模块与 Wave 0 建议

| 模块 | 当前事实（源码/板配置） | 风险 | Wave 0 建议 |
| --- | --- | --- | --- |
| **BQ27220 电量计** | 手册 `v1.2-user-guide.md`：BQ27220 I²C `0x55`、65 mAh 电池、TP4057 充电、无公开 VBUS 检测；`board_devices.yaml` 只有 `board_power/lcd_power_ctrl/display_lcd/lcd_touch/audio_dac/vibration_motor/imu_sensor`，**无 battery/bq27220 设备**；wrapper `build_components` 无 `esp-mosaico-bsp`/battery 组件；live packet 的 `battery_soc` 来自 host 快照，D1 视图 `on_battery=false/charging=false`；D2 UI 电池演示仍是 demo selector。 | 把 host 电池值/演示值当真机 SOC 会误导；缺少欠压/充电判断；I²C0 与 touch/IMU/codec 共享，阻塞或重复初始化可能影响启动。 | 在 `board_devices.yaml` 增加只读 BQ27220 设备（I²C0 0x55）或薄 adapter，5 s 采样、校验电压/SOC（≤100）、充电态三拍锁存；注意 CEDV profile 80 mAh vs 整机 65 mAh 的精度标定；读失败/不存在显示 “—”，不要显示 0%；不自动关机、不依赖 VBUS 即时检测；先做真机 I²C 探测与功耗/精度记录（H11/H13）。 |
| **CO5300 AOD / 亮度 / 熄屏** | `display_lcd`（co5300）由 `board.c:292-341` 创建 `esp_display_presenter`，`mosaico_video_open` 持有显示传输；board adapter 头文件无亮度/AOD/off API；当前 v0.5/v0.6 UI 的 `AV_POWER_AOD/DIM/SLEEP` 只是**渲染预览**，并未改变面板亮度或断电。`hardware-fusion.md:29/93-96/57`：AOD 序列 `FE00→51 xx→39`（20% 用 `0x33`）、恢复 `FE00→38` 再还原用户亮度，非 BSP 公共 API；off=`28→10`；deep standby 需复位重初始化；wrapper 没有 `esp-mosaico-bsp`，只有 `esp_board_manager` + `esp_lcd_co5300`；`board.c` presenter 配置 `te_enabled=false`（而 sdkconfig `CONFIG_BSP_CO5300_ENABLE_TE=y`）。 | 从 runtime/av_hw 直接写 CO5300 命令会与 presenter DMA/刷新竞争、破坏显示所有权/时序，甚至花屏；把 UI 预览当作真熄屏/真 AOD 验收是虚假证据。 | 不要从 `app_game_runtime`/`av_hw` 直接访问 panel。Wave 0 在板级 adapter 增薄 API（暂停/同步 presenter、设置亮度/off/AOD、唤醒恢复并还原亮度），按 H3/H4/H5 验证序列可逆、恢复、功耗与 8 h 烧屏；v1 仅承诺 DIM/熄屏前先做安全测试；当前 v0.6 保持 UI 预览并明确未驱动面板。 |
| **AI 按键** | 手册/硬件事实：Function/AI 键 GPIO7，低有效，BSP `esp_iot_button` 可提供 down/up/single/double/long/repeat；`board_devices.yaml` **无 button 设备**；`espressif/button` 未出现在 build_components；`board.c` 没有推送 `RAYLIB_LITE_INPUT_BUTTON`；`native_module_main.c:145-149` 有 button→`RAYLIB_LITE_GAME_INPUT_ACTION`（`code=event->value`）的映射但无事件源；runtime 仅处理 `GAME_ACTION_RESET/PAUSE` 控制，没有单击/双击 280 ms/长按 1.2 s/唤醒消费逻辑。 | 用户以为 AI 键可用但实际完全无输入；若后续直接加键不注意启动按住（开机按住 AI 会由 bootloader 进 Vibe Mode，Token Dial 不运行）或把 BOOT/POWER 当应用键会违反平台契约。 | 在设备树/board adapter 加 GPIO7 button（去抖 30 ms，可选 device 缺失不影响 boot），board task 推送 `RAYLIB_LITE_INPUT_BUTTON`；runtime 实现 280 ms 双击窗、1.2 s 长按、启动 1500 ms/初始按住忽略、DIM/AOD/SLEEP 首次 AI 仅唤醒并消费；不要改 BOOT（GPIO61）/POWER（SAM8108）；保留 AI 键可选降级。真机标定时序（H7）。 |
| **声音（ES8311/NS4150B）** | 硬件事实：ES8311 @0x19、NS4150B 3 W、PA_CTRL GPIO45；`board_devices.yaml:77-95` 有 `audio_dac`（es8311）但 **`init_skip: true`**；板组件编入 `mosaico_audio_codec.c`（`platform_esp_audio_board_backend()`，24 kHz mono S16，`codec_start` 才 `init_device_by_name("audio_dac")` 并打开/vol 72）；`examples_audio` 已链接；但 `board.c:383` 的 platform services **`.audio = NULL`**，且 token_dial runtime 从未调用 `InitAudioDevice`/audio API，因此 ES8311 从未初始化，当前实际无声。 | 误以为已接音频；真机启用后可能有 pop/破音/PA 时序/功耗问题；任何默认发声或导航音违反产品“默认静音、仅可选提示音、MUTE/安静时段/面朝下/DEMO/STALE 不响”的规则。 | Wave 0 明确音频路线：复用 `examples_audio`（`raylib_lite_game_audio_*`）或新建独立 cue 模块，仅在用户显式开启 + 允许条件时初始化 codec，播放 ≤1 s 的 24 kHz mono S16 合成短音（软起落、低音量、PA 仅播放时开），并实现 MUTE/安静时段/面朝下/SLEEP/STALE/DEMO/UNPAIRED 抑制；`audio_dac init_skip` 保留按需初始化以避免无声游戏依赖 codec。真机听测 pop/音量/与麦克风/马达耦合（H9/H10/H17）；v0.6 不把声音纳入自动验收。 |

补充：board 配置里也无 CAMERA/BLE/NAND 日志接入；这些不在 v0.6 范围，按 `docs/hardware-fusion.md` 的拒绝/延后项保持不动。触屏、马达、IMU 当前是已接的三条输入/反馈路径（触屏 touch_worker、IMU imu_worker、马达 haptic）。

---

## 6. 风险清单（按优先级）

1. **v0.6 实际 compile/link 未完成**（高，已知且可消除）：14:16 reconfigure 已让 `compile_commands.json`/`project_description.json` 含 `av_live.c/av_hw.c` 与 ESP-Iris include，但对象/归档/ELF 还是 13:15–13:16 的旧产物；主代理必须实际运行 `python mosaico.py game build --target iris ...` 并复跑 `static_preflight.py`；关注首次编译 `av_live.c` 的 FreeRTOS/esp_iris 头可见性、`-Werror` 及链接（`esp_iris_rpc_register`、haptic 符号、map 中 `av_live_init`/`av_hw_init`）。
2. **心跳 sequence 必须递增**（高，功能）：D1 严格要求 `sequence > last`；重发相同包会被 `0x01` 拒绝且不刷新 15 s 窗口；D4 的 `--repeat` 必须每包 `sequence++`，并核对 `flags bit0=1`、64 字节精确长度。
3. **`-Werror=format-truncation`**（中高，编译）：v0.6 源码任何对定长 clock 字段的 `snprintf`/`strncpy` 都可能把警告变 error；当前 `av_live.c` 用定界手写循环通过预检；后续改 `state_json`/屏幕/新字段时保持返回值检查。
4. **Haptic 时间精度 vs 30 Hz tick**（中）：`av_hw_tick` 方案粒度 1 tick≈33 ms，与 `hardware-fusion.md` 的 ≤20 ms 目标有差距；若真机手感要求高，改用 `examples_common/native_feedback` 的 `esp_timer`（已链接、可复用），并保证 shutdown 停表/写 0。当前 D2 的 40 ms tap 实际约 67 ms（2 ticks），30 ms 调整实际约 33 ms。
5. **IMU 物理轴/误触发未真机验证**（中）：`-0.70 g` 与 `+0.30 g` 仅基于文档/官方示例，未确认 Token Dial 屏幕法向与 BMI270 安装方向；host 只能合成事件。需真机翻面测试、记录 H8；建议加 `|ax|,|ay|` 平面门限、事件 freshness、唤醒后再武装延迟、进入睡眠 `av_hw_haptic_stop()`。
6. **Board create 强依赖 IMU 成功**（中）：`enable_imu=true` 时 `imu_sensor` 初始化失败会使 `raylib_lite_example_board_create` 失败，应用无法启动；现有设备能跑说明 sensor 正常，但若未来硬件版本/传感器故障需优雅降级（在 wrapper/main 强覆盖 board config 或改 board adapter；目前不要关闭 `enable_imu`，否则翻面功能失效）。
7. **RPC handler 非阻塞/签名**（中）：`live_iris_rpc_handler` 适配器必须保留；handler 内不能阻塞或长临界区（D1 只做校验+短临界区 memcpy，OK）；`esp_iris_rpc_register` 返回错误当前静默，排障时可加点 `ESP_LOGW`。8 槽中剩 3，够用但别重复注册。
8. **直接 `esp_iris.py ctl` 的误用**（中）：它不含 `--payload-hex`，也不自动启动 Gateway；项目 Gateway 端口不是固定 8443（当前日志示例 58282），给他人复制命令时容易失败。统一用 `mosaico.py iris rpc`（A 方案）。
9. **硬件能力声明边界**（中）：v0.6 的 `● LIVE` 数据链路是真的（Iris RPC → av_live），但电池数据来自 host 快照、电源/亮度模式是 UI 预览、AI 键/声音/AOD 尚未接；不要在验收/文案中宣称真实 BQ27220 SOC、真实 AOD/熄屏、AI 键或声音已工作（见 §5）。
10. **host 条件编译**：新增 `.c` 必须加到 `game.sim.json`，设备专属头必须放在 `ESP_PLATFORM` 内；host 编译用 C11（不是设备 gnu23）、`-Werror`；`examples_common/include` 在 host include 路径但 `raylib_lite_example_board.h` 缺 `esp_err.h`，不能无条件 include。
11. **刷机/设备规则**：本预检不执行任何设备写入；真机安装/恢复走 `python mosaico.py`（Vibe Mode/Recovery），不要 `idf.py flash`/直接串口；不要触碰 Desk/启动规则；需要主代理统一安排 v0.6 刷机与 qa_v06 final。

---

## 7. Preflight 脚本与本次运行

- 脚本：`D:\Mosaico\token_dial\evidence\polish-v0.6\hw\static_preflight.py`（纯标准库、只读预检，默认写本目录 `preflight.json` / `preflight.log`）。
- 运行：`cd D:\Mosaico\token_dial\evidence\polish-v0.6\hw; python static_preflight.py` → exit 0。
- 本次结果（最终运行）：**`status=pass`，26 pass / 1 warn / 0 fail，exit 0**。
  - pass 覆盖：项目文件、`docs/hardware-fusion.md`、`app_game_runtime` CMake（`av_live.c/av_hw.c` + `esp_iris` + `nvs_flash` + `examples_common`）、`game.sim.json`、host 编译 flags、`av_live.h` 64B/18 字段偏移与 Python `<4sHBBhhhhhHIBB8s16sII6s` 完全一致、`av_live.c` 守卫/注册/adapter、`av_hw.c` 守卫/函数、wrapper 组件/路径/库、`dependencies.lock`/`CMakeCache`/`sdkconfig`、设备编译 flags（含 `-DESP_PLATFORM`、`-std=gnu23`、`-Werror`、`examples_common`/`nvs_flash`/`ESP-Iris` include）、配置元数据新鲜度、`0x2001/1` 无冲突、RPC 实现限制、启动顺序、CLI 能力、IMU 板配置/驱动、haptic 声明/实现链与 `native_feedback`、设备缺口清单。
  - 1 个 warning：`wrapper.build_artifacts_freshness`（reconfigure 已包含 v0.6 源与 Iris include，但 `av_live.c.obj`/`av_hw.c.obj` 缺失，`libapp_game_runtime.a`/`token_dial.elf/bin` 仍早于 v0.6 源码）；主代理实际编译链接后复跑即应消失。
  - 关键机器可读事实在 `preflight.json.facts`：`sample_packet.hex`（64B，hex 128 字符）、`sample_packet.base64`、`compile_flags`、`wrapper_build`、`wrapper_build_predates_sources`。
- 已有构建快照限制：14:16 reconfigure 后 `compile_commands.json` 与 `project_description.json` 已反映 v0.6 源码（`av_live.c`/`av_hw.c` 条目、`esp_iris` include），但 `libapp_game_runtime.a` 与 `token_dial.elf/bin` 尚未重编；预检不能代替实际编译。构建后应确认 `av_live.c.obj`/`av_hw.c.obj` 生成、`token_dial.elf` 更新且 map 含 `av_live_init`/`av_hw_init`/`live_iris_rpc_handler`/`raylib_lite_example_board_haptic_set`；脚本的 artifact freshness 会自动从 warning 变为 pass。
- 本次未运行：任何共享 build/sim、`mosaico.py game build/sim`、设备/Gateway、git commit；所有写操作仅限 `evidence/polish-v0.6/hw/**`。
