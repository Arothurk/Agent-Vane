# D1 · Live 设备模块 (`av_live.c`) — 自检证据

范围：只新建 `projects/token_dial/components/app_game_runtime/av_live.c`，在
`av_live.h` 仅补充了 `av_live_rpc_handler` 的注释（签名/结构体/常量未改），以及本
`evidence/polish-v0.6/live/` 目录。未改 CMake/runtime/其它源文件，未运行共享 build，
未接触设备，未 git commit。

Source SHA-256：
- `av_live.c`：`11581eac9dc2971a0fabcdb79874a13a6d2d4eb7b4f65cfccd0ff08f04c82013`
- `av_live.h`：`266be8b5feabe4bba87140303998c94a886fdae8300918fb75914a4ff0a1cf30`

## 实现契约

### 设备 / host 分支

- `#if defined(ESP_PLATFORM)`：include `"esp_err.h"`、`"esp_iris.h"`、
  `"freertos/FreeRTOS.h"`（只用到 `portMUX_TYPE` / `taskENTER_CRITICAL`）。
  `av_live_init()` 调 `esp_iris_rpc_register(AV_LIVE_SERVICE_ID(0x2001), AV_LIVE_METHOD_ID(1),
  live_iris_rpc_handler, NULL)`；`av_live_shutdown()` 调
  `esp_iris_rpc_unregister(0x2001, 1)`。
- 无 `ESP_PLATFORM`（host）：不 include 任何 IDF/ESP-Iris 头；`av_live_init/shutdown` 为
  no-op（无 IDF 符号引用）；包校验、状态、view/age、`av_live_rpc_handler` 均可测。
- 无堆分配、无日志、无全局大数组；静态状态约 80 字节（64B 包 + 若干标量）。

### 注册幂等与错误策略

- `av_live_init()`：内部 `s_registered` 标志；已注册时直接返回。重复调用安全。
  `esp_iris_rpc_register` 返回 `ESP_ERR_INVALID_STATE`（已被占用）、
  `ESP_ERR_NOT_SUPPORTED`（Iris disabled）、`ESP_ERR_NO_MEM` 等一律静默忽略，
  不置 `s_registered`（不会在 shutdown 时误 unregister 别人的 handler）。
- `av_live_shutdown()`：未注册时 no-op；`esp_iris_rpc_unregister` 返回
  `ESP_ERR_INVALID_STATE`（executor busy）时保留 `s_registered`，之后可再次调用重试；
  其它返回值（`ESP_OK` / `ESP_ERR_NOT_FOUND` 等）清标志。
- `av_live_init/shutdown` 不清理已接收快照；生命周期由 runtime 单一所有者调用。

### 64B 包格式（与 `av_live.h` 打包结构一致，小端）

| offset | size | field | 校验规则 |
| --- | --- | --- | --- |
| 0 | 4 | `magic` | 必须逐字节 `'A','V','L','1'` |
| 4 | 2 | `version` | 必须 `1` |
| 6 | 1 | `provider` | `0..2`（`AV_PROVIDER_COUNT-1`） |
| 7 | 1 | `phase` | `0..8`（`AV_PHASE_COUNT-1`） |
| 8 | 2 | `hero_left_pct` | `-1` 或 `0..100` |
| 10 | 2 | `week_left_pct` | `0..100` |
| 12 | 2 | `eta_minutes` | `-1..100000`（线上为 int16，实际可达 `-1..32767`） |
| 14 | 2 | `overage_pct` | `0..100` |
| 16 | 2 | `age_minutes` | `0..100000`（int16，实际可达 `0..32767`） |
| 18 | 2 | `flags` | 必须 `flags & 1`（live）；其它位忽略 |
| 20 | 4 | `reset_seconds` | `0..10000000` |
| 24 | 1 | `battery_soc` | `0..100` |
| 25 | 1 | `reserved0` | 不强制 0 |
| 26 | 8 | `reset_clock` | 清洗后复制（见下） |
| 34 | 16 | `week_reset_clock` | 清洗后复制（见下） |
| 50 | 4 | `sequence` | 必须严格大于上一次**已接受**包的 sequence |
| 54 | 4 | `observed_unix` | 任意，不校验 |
| 58 | 6 | `reserved` | 不强制 0 |

- `data == NULL` 或 `len != 64` → 拒绝。
- 校验全在局部变量完成，通过后才在临界区内一次性提交（包 + `rx_tick` +
  `last_sequence` + `valid`）。拒绝不改任何状态，不消耗 candidate sequence。
- `av_live_set_packet()` 直接记录传入的 `tick`（host 测试/直接调用者的 tick 域）。
- **时钟清洗**：`reset_clock[8]`、`week_reset_clock[16]` 取源字段直到首个 NUL 或字段末尾，
  仅保留可打印 ASCII `32..126`（丢弃控制字符/高位字节），最多保存 `cap-1` 字符并强制
  NUL 终止；若结果为空串回退为 `"--:--"`（两个字段一致，与 `app_game` 现有空视图测试一致）。
- **sequence**：首次接受任意 uint32（含 0）；之后要求无符号严格 `>`，重复/更小均拒绝；
  到达 `0xFFFFFFFF` 后没有更大值，后续全部拒绝（不回绕）。

### `av_live_get_view(out, tick)` / `av_live_age_ticks(tick)`

- 无已接受包：`age_ticks` 返回 `0xFFFFFFFF`；`get_view` 返回 false 且不改 `*out`。
- 年龄计算为无符号差 `(uint32_t)(tick - rx_tick)`，回绕安全；`age > 450
  (AV_LIVE_STALE_TICKS)` → `get_view` 返回 false 且 `*out` 保持原样（先局部
  `av_game_view_t` 全零初始化并填完，最后才 `*out = view`）。
- 新鲜时填充：`provider/phase`（强转枚举）、`hero/week/eta/overage/age`（取包字段）、
  `reset_seconds = packet.reset_seconds - (age / 30)`（clamp ≥ 0）、两个 clock 字符串、
  `battery_soc`、`on_battery=false`、`charging=false`、`demo = (phase == AV_PHASE_DEMO)`
  （live 快照非 demo 相位为 false）。
- `NULL` 参数安全。

### 线程安全

- 设备：`static portMUX_TYPE s_lock = portMUX_INITIALIZER_UNLOCKED;`，用
  `taskENTER_CRITICAL(&s_lock)` / `taskEXIT_CRITICAL(&s_lock)` 保护全部读写
  （提交、view 快照复制 + 过期判定 + pending tick 锚定、age 读取）。临界区只做
  64B `memcpy` 与几个整型比较，不做分配/日志/耗时操作。
- host：单线程，无锁宏为空。
- 并发测试见下（device-branch 模拟里用 C11 原子自旋锁 stub 复现 portMUX 语义，
  两个线程 30000 次 RPC 写 + 持续读，0 失败）。

### RPC handler 与 tick 域（重要集成说明）

- 暴露入口 `int av_live_rpc_handler(const void *request, uint8_t *response,
  size_t response_capacity, size_t *response_size)`：
  - `request` 指向与 `esp_iris_rpc_request_t` 布局一致的结构体（设备端为真实类型，
    host 端用同字段镜像；`av_live.h` 注释已写明）。
  - 返回 `0` 表示 RPC 已处理；`response != NULL && capacity >= 1` 时写 1 字节状态：
    `0x00` = 接受，`0x01` = 拒绝（magic/范围/长度/sequence 任一失败），
    `*response_size = 1`；`capacity == 0` 或 `response == NULL` 时不写字节、
    `*response_size = 0` 且仍正常处理（安全）。
  - `request == NULL` 或 `response_size == NULL`：返回非 0（-1），不改状态。
  - `request->payload_size != 64`、`payload == NULL`：状态字节 `0x01`。
- 设备包装 `live_iris_rpc_handler` 签名严格匹配 `esp_iris_rpc_handler_t`，调用暴露入口
  并把 `0` 映射为 `ESP_OK`、非 0 映射为 `ESP_ERR_INVALID_ARG`。
- **tick 域桥接（D2 集成关键）**：RPC handler 运行在 Iris worker task，无法读主循环的
  `clock_ticks`；若 handler 用设备自己的时基写 `rx_tick`，而 `av_live_get_view` 收到的是
  runtime 的 `clock_ticks`，两者不同源会导致永久误判过期。因此 handler 接受的包先标记
  `s_rx_pending`，由主循环任务第一次调用 `av_live_get_view(out, tick)` 或
  `av_live_age_ticks(tick)` 时把 `rx_tick` 锚定为该 `tick`（延迟 ≤1 帧）。之后的新鲜度
  边界（450 tick）、倒计时（`age/30`）全部在 runtime 自己的 30 Hz tick 域内计算，
  D2 直接传 `state->clock_ticks` 即可。若主循环长期不轮询，包在首次被观察前不会老化
  （正常每帧轮询无影响）。
- `av_live_set_packet(data, len, tick)` 不走 pending，直接以传入 tick 锚定（host 测试与
  直接调用语义保持契约原文）。

## 自检

复现脚本：`evidence/polish-v0.6/live/selftest/run_selftest.ps1`
（输出保存于 `selftest/selftest.log`，exit 0，末行 `SELFTEST RESULT: ALL PASS`；
临时目录 `C:\Windows\Temp\opencode\av_live_d1\`）。

1. **host 分支**（`.tools/host-cc/bin/cc.cmd`，无 `ESP_PLATFORM`）：
   - `-std=c11 -Wall -Wextra -Werror` 与加 `-Wpedantic` 编译 `av_live.c` 均 exit 0，零警告。
   - 链接 `test_live_host.c` 运行：10 组全 PASS —
     packet 64B 偏移断言；初始无包/NULL/init-shutdown no-op；首包 sequence 0 + 全字段映射；
     接受边界（含 `hero/eta=-1`、int16 max、`flags` 高位忽略、reserved 非零接受、
     clocks NUL 截断/非可打印清理/空串 `--:--`/无 NUL 截断到 cap-1）；全部边界拒绝
     （magic/version/provider/phase/hero/week/eta/overage/age/flags/reset_seconds/battery/
     长度/NULL，拒绝不消耗 sequence 且状态不变）；sequence 严格递增/重复拒绝/无效高序号
     不占用；新鲜度 450/451 边界、`*out` 字节不变、倒计时按 30 tick/秒递减与 clamp 0、
     过期后新包恢复；无符号 tick 回绕；host `av_live_rpc_handler` 请求镜像、状态字节、
     cap=0/NULL response/NULL 参数；uint32 最大 sequence 封顶。
2. **device 分支模拟**（`-DESP_PLATFORM` + `selftest/stub/{esp_iris.h,esp_err.h,freertos/FreeRTOS.h}`）：
   - 编译 `av_live.c`（含 `-Wpedantic -Werror`）零警告。
   - `test_live_sim.c` 提供 `esp_iris_rpc_register/unregister` stub 与原子自旋锁
     `portMUX_TYPE`：注册/注销幂等、参数 0x2001/1、ctx=NULL、重复 init 不重复注册、
     注册失败静默、busy 注销保留状态可重试、shutdown 后重 init；真实
     `esp_iris_rpc_handler_t` 签名调用往返、status 0x00/0x01、payload_size 63/65、
     NULL payload、capacity 0、NULL response、NULL response_size、过期与恢复；并发测试
     写线程 30000 个合法包全部接受、读线程持续 `get_view`/`age_ticks` 校验
     view 字段自洽（hero==week==overage==age==battery、eta==hero*10 等），
     reader_views ≈ 8.9 万，failures=0。
3. **RISC-V 真实头语法检查**：`riscv32-esp-elf-gcc`（`esp-12.2.0_20230208`）
   `-fsyntax-only -std=gnu17 -Wall -Wextra -Werror -DESP_PLATFORM`，使用
   `D:\Mosaico\esp-idf`（HEAD `7b9cc1ac79f865983f59bb8ff3ff43eb74ff1dbe`）真实
   `esp_err.h` / FreeRTOS 头（`FreeRTOS-Kernel`、riscv port、config、esp_additions），
   真实 `ESP-Iris/components/esp_iris/include/esp_iris.h` 与 `esp_iris_protocol.h`；
   仅 `sdkconfig.h` 与 `esp_newlib.h` 为最小语法 stub（`selftest/idfstub/`）。
   exit 0，零警告。**未做完整 IDF 固件构建**（CMake 加 `av_live.c` 与 `esp_iris`
   依赖归 D2 / 主代理）。

## 风险与给 D2 / D4 / 主代理的提示

1. **D2 CMake**：当前 `components/app_game_runtime/CMakeLists.txt` 尚未包含
   `av_live.c`，也未加 `esp_iris` 到 `PRIV_REQUIRES`（按分工由 D2 修改；若未改则链接缺符号）。
   `av_live.c` 设备分支 include `"freertos/FreeRTOS.h"`（IDF 默认可用）、`"esp_err.h"`、
   `"esp_iris.h"`。
2. **D2 tick**：请直接传 `state->clock_ticks`（30 Hz）给 `av_live_get_view`；首次
   `get_view`/`age` 会锚定 RPC 包，无需在 handler 侧读时间。`av_live_init()` 在
   runtime `initialize` 调一次，`shutdown` 调一次；`reset_session_state` 不需要清
   live 状态（新包 sequence 更高即覆盖；旧包 15s 后自动过期）。
3. **D4 sequence 必须跨进程单调**：服务端严格拒绝 `sequence <= 上次已接受`。`push_device.py`
   每次独立进程运行若从 0/1 重新计数，在设备已接受过更大 sequence 后会被拒绝
   （status 0x01）；请让 D4 使用跨调用递增来源（如 Unix 秒/毫秒或持久化计数）并保持
   心跳递增，或确保每次启动 base 大于之前。达到 `0xFFFFFFFF` 后无新包可接受（不回绕）。
4. **包字段物理范围**：`eta_minutes`/`age_minutes` 线上是 int16，最大 32767；
   `av_live.c` 校验常量按契约写 100000，但负值以下限为准（`eta >= -1`、`age >= 0`）。
   D4 打包时需 clamp 到 int16/契约范围。
5. **clocks 回退**：空/全非可打印回退 `"--:--"`（两字段相同），与仓库现有
   `av_game`/屏幕 fallback 一致；如 UI 期望 `week_reset_clock` 空串需由 D2/D3 明确。
6. **握手/超时**：live 过期仅由 `av_live_get_view` 的 `450` tick 判定；`av_live_rpc_handler`
   的外层 ESP-Iris `response_size` 为 1 字节，未写满/容量 0 均安全。
7. `av_live_rpc_handler` 的 host 调用者需按 `av_live.h` 注释构造与
   `esp_iris_rpc_request_t` 同布局的请求描述符（见 `test_live_host.c` 的
   `test_rpc_request_t`）；不要直接传裸 64B 包指针（设备端真实入口接受的是 request 结构）。
