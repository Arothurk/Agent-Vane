# Token Dial v2.7 性能审计报告

- 日期：2027-01-01
- 范围：公开仓库 `D:\Mosaico\token_dial`（v2.6.0，`09a1dc8` + bridge 修复 `75ed2dd`）与真实构建源 `D:\Mosaico\agent_vane_ws\projects\token_dial\components\app_game_runtime`（两份源码逐文件 SHA-256 一致）。
- 边界：只读代码 + 在独立目录 `evidence/v27-agents/perf/` 编译/运行 Host 基准；**未修改生产源码、公开仓库、偏好或设备**。
- 证据根目录：`D:\Mosaico\agent_vane_ws\evidence\v27-agents\`（本报告 `performance-audit.md`，基准脚本/原始 TSV/`summary.json` 在 `perf/`）。

---

## 0. 结论摘要（按优先级）

1. **P0 真实 bug：`av_main_screen_animating()` 的静态 `s_anim.animating` 会卡死为 `true`。** 在 MAIN 弧扫 8 tick（267 ms）期间切到 DETAIL/HUB 等页面，`s_anim` 不再被推进/清除，`render()` 的 `full_rate` 和 `page_cache_try_blit_normal()` 永久放行/拒绝，导致其他页面以 **30 Hz 全屏矢量重绘**，直到回到 MAIN。Host 已复现：DETAIL 连续 40/40 tick 均为 vector（`pp=179,105`、`clear=230,400`），正常应为 10 Hz + 缓存 blit（1 次/秒 vector）。
2. **P0/P1 最大性能浪费：ACTIVE 方空闲时 10 Hz 重复提交相同缓存帧 + 每秒一次全屏矢量重绘。** MAIN/DETAIL 的 page cache 只在"整秒"刷新，同一秒内 9 次 cached blit 内容完全相同，却仍做 460,800 B PSRAM→FB 拷贝并提交显示；每秒边界又强制 `second != page_vector_second` → 全屏矢量（真机 v2.5 稳态 `avg_us 11,886–12,930`、`max_us 51,919–62,192`）。真机约 7 ms/次 cached 拷贝 + 25 ms/次 presenter release，重复 10 Hz 纯属浪费。
3. **P0/P1：HUB/SUBPAGE/ABOUT/AGENTS 完全不进 page cache，空闲 10 Hz、按住 30 Hz 全屏矢量重绘。** 真机 v2.5 日志中非缓存页 5 s 窗口 `avg_us 31,351–39,876`（即每帧 ~31–40 ms，持续 10 Hz），Host 像素量 HUB 150,875 px、DISPLAY 子页 155,995 px，均高于 MAIN LIVE 的 68,015 px；`pointer_down` 期间 30 Hz 全矢量超过 33.3 ms 预算。
4. **P1：弧扫（数据/换页触发）在 30 Hz 下连续全屏矢量，且换页后 `swipe settle` 也会触发一次 8 tick 弧扫。** Host：12 tick 窗口 10 帧 vector（2 skipped 是起播延迟/对齐），每次 `main_live_sweep` 约 63k–68k primitive pixels + 230,400 clear；真机单个矢量帧最大 52–68 ms，>33.3 ms 预算，正是掉帧/卡顿来源。
5. **P1：描边/斜线/圆环 SDF 的逐像素超越函数成本极高（STALE dashed、WARN/CRIT/OVER hatch）。** Host best-of-5：主圆环虚线 `ring_dashed_main_stale` 3,064 px 需 1,119 µs（全部逐像素 run），而实心 288° 弧 16,137 px 仅 305 µs；hatch 12,172 px 需 2,147 µs。真机 STALE/hatch 状态矢量帧更重。
6. **P1：prewarm 邻页整帧矢量 + 恢复整页（460,800 B）造成 63–68 ms 尖峰。** v2.5 90 个 5 s 窗口里 27 个有 prewarm（合计 76 帧），窗口 `max_us 61,523–68,030`，`avg_us` 被抬高到 14–36 ms。
7. **P1：v2.6 真机缺少 `av_perf` 数据，boot 30 Hz 预算未实测证明。** v2.6 证据中 `av_perf:`/`render_perf`/`raster_path`/`token_dial: logic=` 命中数均为 0；仅有时间戳：boot 普通 30 tick 用 1,003 ms（均 33.43 ms/tick，预算 33.33 ms）、reduce_motion 12 tick 422 ms；boot 源码也没有逐帧 `render_us` 日志，且 boot/standby 帧被 `perf_note_frame` 混入 `normal` 统计。
8. **P2 风险：亮度 0x51 写入在 `update()` 内同步 `port_flush(250 ms)`，且按每次 `update` 轮询。** 真机 `enter/wake -> brightness applied` 观测 1–14 ms、压力测试 120 次 6.13 s 无死锁，但面板正忙时可能阻塞主循环最多 250 ms；建议改为非阻塞/帧后安全点写入并保留 stress 回归。

---

## 1. 现有真机数据提取与基线

### 1.1 v2.6 真机日志中可用的性能数据（重要缺口）

扫描 `evidence/firmware/v2.6/**` 全部 `.log/.txt/.json/.md/.py`：**没有任何 `av_perf:`、`render_perf`、`raster_path`、`token_dial: logic=` 行**。v2.6 的 QA/验证脚本只快照过滤后的 boot/standby/brightness/audio 日志，且没有像 v2.5 那样保存 idle `av_perf` 快照；因此 **v2.6 没有可比的 5 s normal 窗口基线**，v2.6 QA 也没有 idle 性能数据。

v2.6 真机可用时间戳（均来自 `evidence/firmware/v2.6/device/`）：

| 场景 | 日志行号 | 时间/推断 | 说明 |
| --- | --- | --- | --- |
| 普通 boot 30 tick | `boot_standby_device.log:4` | `I (1366) av_boot: start tick=0` → `I (2369) handoff tick=30` = **1003 ms** | 30 tick 均 **33.43 ms**，仅比 33.33 ms 多 0.3%；无逐帧 us |
| reduce_motion 12 tick | `boot_standby_device.log:8` | `I (1316)` → `I (1738)` = **422 ms** | 12 tick 均 35.17 ms；同样无逐帧 us |
| 手动 LITE 进入（日） | `brightness_stress_logs.txt:2-5` | enter 35388 → set 35390 (+2 ms) → applied 35396 (+8 ms) → frame 35409 (+21 ms) | 亮度 20%；`frame mode=lite tick=896` |
| 手动 LITE 夜间 | `brightness_stress_logs.txt:6-8` | set 47288 → applied 47291 (+3 ms) → frame 47305 (+17 ms) | 亮度 15%，DND glyph |
| 手动 FULL 夜间 | `brightness_stress_logs.txt:9-12` | enter 58987 → set 58989 → applied 58995 (+8 ms) → frame 59010 (+23 ms) | 亮度 20% |
| 手动 FULL 日间 | `brightness_stress_logs.txt:13-15` | set 70288 → applied 70291 → frame 70306 (+18 ms) | 亮度 30% |
| 手动 SLEEP | `brightness_stress_logs.txt:16-19` | enter 82188 → set 82190 → applied 82196 → frame 82206 (+18 ms) | 恰 1 帧黑帧（`boot_standby_device.log:24-25`） |
| AI 键唤醒 SLEEP | `brightness_stress_logs.txt:20-21` | wake 97488 → set 97489 → applied 97494 (+6 ms) | 亮度恢复 100% |
| 自动 60 s → FULL | `brightness_stress_logs.txt:44-48` | enter 214721 → applied 214735 (+14 ms) → frame 214752 (+31 ms)；下一帧 220935（+6.18 s） | 自动 standby；下一帧为分钟边界/数值刷新 |
| 亮度压力 | `brightness_stress_console.log:1-2`；`brightness_stress_logs.txt:81-199` | 120/120 ok，err None，**6.13 s**；日志尾部 60 次 `set brightness`（506680→511826 = 5.146 s）且 60 次 applied，最小间隔 14 ms | 60/120 请求合并；无死锁，恢复原亮度 100% |

> 注意：v2.6 的 standby 帧门控从日志可见 PASS（SLEEP 1 帧后 0 帧、数据到达不增加），但 **缺少每帧耗时**；v2.6 的 `av_perf` 缺失应作为 v2.7 验收门禁补齐。

### 1.2 v2.5 真机基线（唯一完整的 5 s `av_perf` 数据）

来源：`evidence/firmware/v2.5/device/perf_idle_logs.txt`（v2.5 设备，90 个 normal 5 s 窗口 + 5 个 gesture 窗口；脚本解析结果与行号如下）。

| 类别 | 窗口数 | `frames` /5s | `avg_us` | `max_us` | 证据行 |
| --- | --- | --- | --- | --- | --- |
| 全部 normal 窗口 | 90 | 49–91 | **11,886–39,876** | **31,604–68,030** | 全文件 |
| MAIN/DETAIL 稳态（缓存 blit + 1 次/秒矢量） | 43 | 49–53 | **11,886–12,930** | **51,919–62,192** | 例如 :115 `frames=50 avg_us=11935 max_us=52181`、:439 `avg_us=11935 max_us=52129` |
| 非缓存页（HUB/子页等）连续矢量窗口 | 8 + 2 过渡 | 49–53 | **31,351–39,876** | 31,604–53,304 | :3 `avg=31448`、:21 `avg=31351`、:23 `avg=35312 max=52085`、:42 `avg=39876 max=53304`、:44、:66、:67、:89 `avg=38148` |
| 含 prewarm 的窗口 | 27（prewarm 合计 76 帧） | 49–57 | **14,092–36,137** | **61,523–68,030** | :92 `prewarm=2 max=65518`、:210 `prewarm=6 max=63370`、:387 `prewarm=8 max=65503`、:459 `prewarm=7 max=63907`、:619 `prewarm=0 avg=29516 max=65522` |
| 其它中等窗口（状态切换/动画） | 4 | 49–52 | 25,383–29,516 | 51,948–65,522 | :601、:619 等 |
| 拖拽缓存手势 | 4 | 4 | **7,932–8,171** | **8,663–9,133** | :518、:521、:541、:560（`cached=4 fallback=0`） |
| 拖拽 fallback（缓存未命中） | 1 | 1 | **33,387** | 33,387 | :2（`cached=0 fallback=1`） |

从 v2.5 日志的 `token_dial: logic=30.0 display=10.0 ... render=0us/7340us/38084us ... release=25357us` 可交叉看到的两个事实：
- 稳态页面 `display=10.0`，每帧 presenter release 约 **25.4 ms**（全屏 QSPI 提交周期），空闲仍以 10 Hz 提交；
- 缓存 blit 帧的内核 `render` 约 **7.3 ms**（PSRAM 460,800 B 拷贝），全屏矢量帧 `render=38,084 µs` 量级（:49; 与 `av_perf` max 52 ms 一致）。
- `raster_path` 采样可见空闲 cached 帧 `primitive_pixels=0 clear_pixels=0`，矢量帧 `primitive_pixels≈145k–156k`、`clear_pixels=230,400`（:18、:39、:63 等），说明每帧 `ClearBackground` 与矢量绘制是主要像素成本。

### 1.3 v2.6 Host 已有基线（`evidence/firmware/v2.6/build/`）

`host_boot/boot_pXX.log` 的 host sim 采样（`host_render_ms` 含 fade；raster 统计与本次基准的确定性像素计数一致）：

| 帧 | `host_render_ms` | `primitive_pixels` | `primitive_runs` | `clear_pixels` | `fb_pixels` | 备注 |
| --- | --- | --- | --- | --- | --- | --- |
| boot p0 | 0.0756 | 757 | 698 | 230,400 | 231,157 | 仅顶栏文字 |
| boot p4 | 0.2738 | 22,102 | 7,993 | 230,400 | 252,502 | track 200° + 文字 |
| boot p8 | 0.3677 | 32,727 | 13,641 | 230,400 | 263,127 | ticks 擦除中 |
| boot p12 | 0.3693 | 34,881 | 14,074 | 230,400 | 265,281 | 全 ticks + 铭牌 |
| boot p16/20/24 | 0.3769 / 0.3739 / 0.3609 | 34,867 / 34,877 / 34,874 | 14,078 / 14,105 / 14,078 | 230,400 | 265,267 / 265,277 / 265,274 | probe 扫针 |
| boot p26/p29 | 0.4112 / 0.4119 | 34,856 / 33,838 | 14,071 / 13,777 | 230,400 | 265,256 / 264,238 | 探针归零/淡出 |
| handoff p30 | 0.9533 | 297,119 | 26,859 | 230,400 | 527,519 | MAIN 68k px + 4 tick fade 全屏 230,400 alpha 矩形（primitive 297,119 ≈ 68,084+230,400） |

`host_standby/summary.md` 与 `verification.json` 覆盖 15 个待机/门控场景 PASS，但原 harness 不输出每帧 `render_us`/raster；本次基准已补齐。

---

## 2. Host 基准（`evidence/v27-agents/perf/`）

### 2.1 方法与文件

- 编译方式与 `tools/verify_standby_frames.py` 相同：`zig cc -std=c11 -O1 -DRAYLIB_LITE_HOST_SIMULATION=1`，链接**未修改**的 `game.sim.json` 全部 runtime 源 + 固定版本 Raylib Lite Host renderer（`040b84e…`）。
- 产物：
  - `perf_bench.c`：直接帧、原语微基准、真实模块运行态场景、帧类型/光栅统计采集；
  - `run_bench.py`：编译 + 运行全部 mode，写 `bench_*.tsv`、`compile.log`；
  - `bench_direct_best.tsv`（5 次 direct 取单指标最小，抵消本次并发主机负载；`bench_direct_run0..4.tsv` 原始）；
  - `bench_boot.tsv` / `bench_main_*.tsv` / `bench_detail_idle.tsv` / `bench_hub_idle.tsv` / `bench_agents_idle.tsv` / `bench_standby_runtime.tsv` / `bench_bug_anim_stuck.tsv`；
  - `summary.json`：按场景聚合的帧分类/计数（`render_us` 受宿主并发程序影响很大，**绝对值以真机 v2.5 日志为准；Host 只用于确定性像素/run/帧数对比与相对归因**）。
- 帧类型判定：每帧 render 前写 framebuffer 哨兵，render 后读取 raster 统计；`clear_pixels>0 || primitive_pixels>0` 为 `vector`，否则 framebuffer 被改写为 `cached`，否则 `skipped`。该判定对缓存 blit（直接 `memcpy` 到 fb，无 DrawPixel 统计）和节流跳过均可靠。

> 宿主机在测量期间存在并发高负载进程（`yysls` 等），同一帧的 wall time 多次运行可相差 2–4×；因此下表 `us` 仅列同一轮 best-of-5 的低负载下界作数量级参考，**primitive_pixels / runs / clear_pixels / vector-cached-skip 计数为确定性数据**。

### 2.2 直接屏幕帧（无 runtime 缓存，含 `ClearBackground`；`bench_direct_best.tsv`）

| 屏幕/状态 | primitive_pixels | primitive_runs | clear_pixels | Host µs/帧（best-of-5） | 备注 |
| --- | --- | --- | --- | --- | --- |
| 标尺：clear 全屏 | 0 | 0 | 230,400 | 26.8（原语微基准） | 每矢量帧固定成本 |
| boot p00 | 757 | 698 | 230,400 | 31 | 顶栏文字 |
| boot p04 | 22,102 | 7,993 | 230,400 | 473 | track 200° |
| boot p08 | 32,727 | 13,641 | 230,400 | 668 | ticks 擦除 |
| boot p12 | 34,881 | 14,074 | 230,400 | 682 | 全 ticks+铭牌 |
| boot p16 | 34,867 | 14,078 | 230,400 | 730 | 探针 |
| boot p20 | 34,877 | 14,105 | 230,400 | 855 | 探针 |
| boot p24 | 34,874 | 14,078 | 230,400 | 825 | 探针 |
| boot p26 | 34,856 | 14,071 | 230,400 | 613 | 探针淡出 |
| boot p29 | 33,838 | 13,777 | 230,400 | 555 | 淡出结束 |
| boot static plate (reduce_motion) | 30,285 | 11,769 | 230,400 | 451 | 静态铭牌 |
| MAIN DEMO 5H | 68,084 | 26,774 | 230,400 | 840 | 基准主屏 |
| MAIN LIVE 5H | 68,015 | 26,690 | 230,400 | 789 | 与 DEMO 同量级 |
| MAIN LIVE WK | 60,264 | 24,812 | 230,400 | 678 | lens=1 |
| MAIN LIVE 30D | 63,128 | 25,150 | 230,400 | 656 | lens=2 |
| MAIN LIVE ZH | 65,544 | 25,648 | 230,400 | 682 | CJK |
| MAIN LIVE large | 69,487 | 27,480 | 230,400 | 695 | 大字体 |
| MAIN PACE | 66,282 | 26,108 | 230,400 | 638 | 正常 |
| MAIN WARN80 | 61,670 | 28,497 | 230,400 | 666 | hatch，runs 增多 |
| MAIN CRIT95 | 53,912 | 25,816 | 230,400 | 506 | hatch+double ticks |
| MAIN OVER | 76,087 | 34,401 | 230,400 | 990 | **pixels/runs 最大，成本最高**（hatch+glow） |
| MAIN STALE | 50,734 | 22,619 | 230,400 | 679 | dashed ring（逐像素 atan2） |
| MAIN UNPAIRED | 42,440 | 18,706 | 230,400 | 560 | dashed ring |
| DETAIL PULSE LIVE | 181,790 | 30,292 | 230,400 | 396 | **像素量为 MAIN 2.67×** |
| DETAIL LEDGER LIVE | 157,471 | 25,795 | 230,400 | 343 | |
| DETAIL LOG LIVE | 84,601 | 24,776 | 230,400 | 325 | |
| DETAIL PULSE ZH | 182,350 | 30,643 | 230,400 | 412 | |
| DETAIL PULSE STALE | 182,116 | 30,210 | 230,400 | 445 | |
| HUB default | 150,875 | 29,874 | 230,400 | 400 | 不可缓存 |
| SUBPAGE DISPLAY | 155,995 | 30,356 | 230,400 | 414 | 不可缓存 |
| SUBPAGE SYSTEM | 148,488 | 30,660 | 230,400 | 406 | 不可缓存 |
| ABOUT | 162,662 | 21,054 | 230,400 | 316 | 不可缓存 |
| AGENTS 空态 | 75,669 | 8,440 | 230,400 | 118 | 不可缓存 |
| STANDBY FULL LIVE 日 | 12,025 | 5,604 | 230,400 | 121 | 带 clock/percent/WK/RESET |
| STANDBY FULL LIVE 夜 | 12,255 | 5,827 | 230,400 | 110 | DND |
| STANDBY LITE LIVE 日 | 9,978 | 4,453 | 230,400 | 90 | |
| STANDBY LITE LIVE 夜 | 10,208 | 4,676 | 230,400 | 93 | |
| STANDBY FULL STALE45 | 11,664 | 6,736 | 230,400 | 180 | dashed ring（逐像素 atan2） |
| STANDBY FULL STALE130 | 9,314 | 6,080 | 230,400 | 184 | 无时钟 |
| STANDBY FULL UNPAIRED | 7,706 | 4,961 | 230,400 | 164 | |
| STANDBY DEMO (FULL/LITE) | 7,453 / 6,933 | 3,475 / 3,443 | 230,400 | 72 / 70 | |
| STANDBY SLEEP | 0 | 0 | 230,400 | 9 | 纯黑一帧 |

> 直接帧的 boot/Main/DETAIL 像素计数与 v2.6 已入库 `host_boot/boot_pXX.log` 完全一致（如 p0 757/698、p8 32727/13641、p16 34867/14078、p29 33838/13777），证明基准未偏离真实渲染路径。

### 2.3 原语微基准（`bench_direct_best.tsv`，100 次/项）

| 原语 | Host µs/次 | primitive_pixels | runs | 结论 |
| --- | --- | --- | --- | --- |
| `ring_arc` 300° R150 W20（track） | 142.3 | 16,794 | 2,208 | 实心弧以 span run 为主，效率高 |
| `ring_arc` 288° LIVE | 304.8 | 16,137 | 2,123 | 含端帽/边界分支 |
| `ring_arc` 90° (30%) | 158.5 | 5,276 | 755 | |
| `ring_arc` standby FULL/LITE | 118.9 / 107.7 | 3,538 / 3,018 | 1,396 / 1,364 | |
| `ring_dashed` main STALE | **1,119.4** | 3,064 | **3,064** | 每个像素独立 `DrawPixel`+atan2/phase/sin，约 **19×/px** 于实心弧 |
| `ring_dashed` standby STALE | **465.9** | 1,938 | 1,938 | 同上 |
| `ring_hatch` main | **2,147.1** | 12,172 | 12,172 | atan2 + floor 逐像素，overdraw 最重 |
| `circle_glow` main halo34/22.5 | 129.8 / 45.9 | 3,228 / 1,476 | 2,916 / 1,164 | 主屏帽双 halo 约 176 µs host |
| `circle_glow` topbar dot / boot halo28 | 10.6 / 76.8 | 376 / 2,188 | 298 / 1,876 | |
| `av_draw_disc` cap 10.5 | — | 384 | 88 | |
| `line_aa` tick micro / major | 0.73 / 1.61 | 32 / 132 | 32 / 132 | 单根便宜 |
| ticks 整组 normal（61 根） | 75.6 | 1,170 | 1,170 | ~9.6% Host 主屏，但像素占比仅 ~1.7%；真机影响较小 |
| ticks CRIT double（82 根） | 103.9 | 1,816 | 1,816 | |
| `round_rect_gradient_v` chip 124×36 | 23.5 | 4,228 | 1,168 | span 填充为主 |
| `round_rect_stroke` chip 1.6px | 30.8 | 608 | 608 | 逐像素 SDF 两次求值 |
| `round_rect_gradient_v` week seg | 2.2 | 252 | 78 | |
| `av_text_draw` 112px "96"/"100" | 18.8 / 28.1 | 5,003 / 6,381 | 759 / 1,164 | glyph PackBits 逐行解码 |
| `av_text_draw` 64px "20:25" | 36.3 | 3,365 | 982 | 待机主时钟 |
| `av_text_draw` topbar mono16 | 20.5 | 757 | 698 | boot 每帧重画 |
| `av_text_draw` mono12 / CJK16 | 10.6 / 5.4 | 380 / 329 | 346 / 289 | |
| `av_text_measure` hero/topbar | 0.026 / 0.047 | 0 | 0 | 单次很低，但布局循环反复调用（每次布局十余次~上百次） |

### 2.4 运行时场景与门控（`bench_*.tsv` / `summary.json`）

| 场景（30 Hz tick） | tick 数 | vector 帧 | cached 帧 | skipped | 关键观察 |
| --- | --- | --- | --- | --- | --- |
| `boot`（p0..29） | 30 | 30 | 0 | 0 | 全部 30 Hz 矢量；primitive_pixels 757→34,881；每帧 clear 230,400；`p12–26` 稳定 34.8k px/14.1k runs |
| `handoff`（tick30..69） | 40 | 5 | 11 | 24 | 4 tick fade 每帧 +230,400 alpha 矩形；之后进入 10 Hz 缓存节奏 |
| `main_demo_idle` 10 s | 300 | **10** | **90** | 200 | 10 Hz 渲染：每秒恰好 1 次矢量 + 9 次 cached（同秒缓存内容相同）；vector `pp≈66,630` |
| `main_live_idle` 20 s | 600 | 40 | 166 | 394 | 含开场弧扫 10 帧全速 vector、每秒 1 次 vector、prewarm 邻页 vector 帧；稳态模式同 demo |
| `main_live_sweep`（hero 68→40） | 12 | **10** | 0 | 2 | 弧扫 8 tick 期间全部全屏 vector；前 2 skipped 是 10 Hz 节流/起播对齐延迟 |
| `main_stale_drift` 30 s | 300 采样 | 34 | 266 | — | 每秒 still vector；在 tick≈1089 STALE 切换出现额外 vector 刷新（如 tick 1089/1092/1095 连续） |
| `main_touch_hold`（按下未拖） | 4 | 1 | 3 | 0 | 命中缓存 touch blit |
| `main_drag`（7 次移动） | 7 | 1 | 6 | 0 | 首次换邻页会同步矢量 1 帧（`pp≈60,229`），其余 pair blit cached |
| `main_settle` + `post_swipe_idle` | 8+60 | 4+7 | 4+16 | 0+37 | settle 后切换 lens 触发 8 tick 弧扫 → 连续 vector（tick 57–61）直至动画结束 |
| `detail_idle_pulse` 10 s | 300 | 16 | 84 | 200 | 与 MAIN 同构：每秒 1 vector + cached + 偶尔 prewarm（16 次 vector） |
| `detail_idle_ledger` 5 s | 150 | 8 | 42 | 100 | 同上；每秒约 1–2 vector（含 prewarm） |
| `detail_drag` / settle | 3/8 | 1/2 | 2/4 | 0/2 | 缓存 pair 可用 |
| `hub_idle` 4 s | 120 | **40** | **0** | 80 | 无缓存：10 Hz 每次全屏 vector（`pp≈150,824`） |
| `hub_hold` 15 tick | 15 | **15** | 0 | 0 | 按住 30 Hz 全矢量 |
| `subpage_idle` 3 s | 90 | **30** | **0** | 60 | 10 Hz 全矢量（`pp≈127,085`） |
| `agents_idle` 3 s | 90 | **30** | **0** | 60 | 10 Hz 全矢量（`pp≈75,738`） |
| `standby_runtime` LITE | 1 entry +150 idle +60 tail | 1+1 | 0 | 150+60 | 进入 1 帧；分钟变化 1 帧；其余 0 提交 |
| `standby_runtime` FULL | 1 entry +150 idle | 1 | 0 | 150 | 进入 1 帧，之后 0 提交 |
| `standby_runtime` 值变化（60 s hold 内） | 1 tick | 0 | 0 | 1 | 正确延迟 |
| `standby_runtime` SLEEP | 1 entry +90 idle | 1（黑） | 0 | 90 | 1 黑帧后 0 提交 |
| `bug_anim_stuck` 切到 DETAIL | 40 | **40** | **0** | **0** | **复现卡死 bug**：每帧 `pp≈179,105`、`clear=230,400`；正常 idle 应 10 Hz 且大多 cached |
| 返回 MAIN 后 | 40 | 8 | 9 | 23 | 回到 MAIN 首次绘制后动画状态被清除，恢复 10 Hz 缓存节奏 |

---

## 3. 渲染/运行时热路径梳理（行号均指 `projects/token_dial/components/app_game_runtime/`）

### 3.1 `app_game_runtime.c`

- **Page cache 定义**：3 slots × 480×480 RGB565 = 1,382,400 B PSRAM（`enum` :58-61；`av_page_cache_key_t` :67-81；`page_cache_alloc` :1994-2005；`initialize` 分配 :2238-2244）。
- **Key 构建/比较**：`page_cache_build_key` :1470-1542；`page_cache_key_semantic_equal` :1546-1608（比较绝大多数语义字段，**忽略 `reset_seconds`/`age_seconds`/`observed_second_of_day`/`week_reset_seconds` 等秒级计数器**，刻意用于拖拽期间冻结快照）。
- **缓存命中路径**：`page_cache_try_blit_normal` :1676-1704（`av_main_screen_animating()` 提前返回 :1680-1681；`second != page_vector_second` 拒绝 :1698-1701）；`page_cache_blit_active_if_fresh` :1709-1728；`page_cache_blit` / 单遍 `page_cache_blit_pair` :1731-1804；`page_cache_render_page` :1809-1833（内部 `ClearBackground` + 仅 layer 绘制）；`page_cache_refresh_active` :1838-1864；`prewarm_dir` / `prewarm` :1871-1918（渲染邻页后整页 `page_cache_restore`）；`ensure_for_drag` :1924-1942；`draw_swipe_pair_cached` :1947-1992；pair fallback :2019-2045；拖动预览 :2050-2063；settle 整数三次缓动 :2067-2102。
- **输入/状态**：`input` :2279-2386（指针事件无条件 `render_dirty=true` :2286；IMU 仅 power/latch 变化才 dirty :2352-2362；CONTROL/ACTION 也 dirty :2364-2376）；`update` :2388-2580（`swipe_settling` dirty :2395-2402；boot 未完成时每 tick dirty :2441-2454；brightness flush+set :2549-2568；长按 :2570-2579）。
- **render 主流程** :2582-2856：
  - boot 分支 :2594-2625（`av_boot_draw` + `perf_note_frame`；**无逐帧 boot_us 日志**；boot 帧计入 normal 累积器 :2621）；
  - standby 分支 :2626-2687（SLEEP 一帧后直接 return :2632-2636；`av_power_frame_keys` 判定 :2641-2654；通过门控后 `av_power_draw` :2666；`perf_note_frame` 同样计入 normal :2675）；
  - ACTIVE `full_rate` :2700-2704（`render_dirty || pointer_down || swipe_settling || fade_ticks || boot_fade_left || voice recording/clip || av_main_screen_animating()`）；非 full_rate 每 3 tick（10 Hz）才渲染 :2705-2708；
  - `perf` 计时范围 :2716-2848（`BeginDrawing`→`EndDrawing` 含 present 入队/释放路径）；
  - 缓存路径 :2740-2802（`swipe_settling`→swipe pair；`pointer_down`→touch blit；非按下→normal blit+prewarm；否则 `DrawCurrentScreen`+刷新 active cache :2781-2800）；
  - overlay/fade :2803-2839。
- **性能埋点** :88-352：`perf_note_frame` 每 5 s（150 tick）打印 normal 摘要（:335-351）；gesture 每 120 帧/结束打印（:287-325）。注意 boot/standby 帧也调用 `perf_note_frame(..., false, ...)`，会混入 normal 窗口。
- **无重复 Clear**：每个屏幕入口只 clear 一次（`av_main_screen_draw_ui`、`av_detail_draw`、`av_hub_draw_ui`、`av_subpage_draw_ui`、`av_about_draw`、`av_agent_screen_draw_ui`、`av_power_draw`、`av_boot_draw`）；缓存 `render_page` 自己也 clear 一次后只画 layer；`draw_swipe_pair` fallback 只 clear 一次。未发现重复 `ClearBackground`。但每个矢量帧都 clear 230,400 px。

### 3.2 `av_main_screen.c`

- 样式/状态：`style_for` :467-547（WARN/CRIT/OVER `.hatch=true`；STALE/OFFLINE `.dashed=true`；CRIT `.double_ticks=true`）。
- 动画：`static ms_anim_t s_anim` :564（**全局可变状态**）；`anim_update_ex` :595-669；`av_main_screen_animating()` :671-674（仅返回 `s_anim.animating`，不检查当前 screen/tick）；`av_main_screen_reset()` :676-679（只在 `reset_session_state` 调用，切屏不调用）。
- 环/刻度/光晕：`draw_ticks` :1394-1442（每次全矢量重绘 47 微刻度+20 主刻度=61 根 `av_draw_line_aa`，CRIT 82 根）；`draw_dial_ring` :1489-1554（4 层 track arc + live/dashed/hatch arc + ticks + 双 halo+disc+core+spec）；`av_draw_circle_glow` 双 pass :1542-1544。
- 布局/文字：`compute_layout` :1058-1227（按 hero 字号 3 档、eta 字号 7 档循环 `av_text_measure`）；`draw_week_row` :2005-2204（10 个 track 渐变 + N 个 fill 渐变 + 文本）；`draw_ai_pill` :2289-2326（渐变+描边+glow）；入口 `av_main_screen_draw_ui_layer` :2331-2409 / `av_main_screen_draw_ui` :2411-2416。
- 主屏静态装饰（顶栏、ticks、track 3 层斜边、hairline、provider/left/lens 等）在每次全矢量重绘都重画，但只有 hero/percent/eta/reset countdown/week/live dot/arc/cap 会变化。

### 3.3 `av_detail_screen.c` / `av_hub_screen.c` / `av_agent_screen.c` / `av_secondary.c` / `av_about_view.c`

- `av_detail_draw_layer` :2273-2301（PULSE/LEDGER/LOG 三 tab；PULSE 占 181,790 primitive pixels，最大）；`av_detail_draw` :2303-2307 clear+layer；`dt_draw_pulse` :1807、`dt_draw_ledger` :1993、`dt_draw_log` :2168。DETAIL 支持 page cache，但 `page_cache_slot_for_ui` :1619-1624 与 MAIN 共用 slots 0..2，切屏会互相覆盖导致冷启动 miss。
- `av_hub_draw_ui` :743-864（2×3 磁贴 + 顶部 LIVE 呼吸点）；`av_subpage_draw_ui` :1355-1399（设置行卡片/控件）；`av_agent_screen_draw_ui` :444-555；`av_about_draw` :537+。以上均不在 `page_cache_screen_ok`（app_game_runtime.c:1629-1633），所以 idle 10 Hz/pointer 30 Hz 全矢量。
- `av_secondary.c` 为旧版入口（`av_pulse_draw`/`av_hub_draw`），主运行时已使用新 screen 模块，不作为热路径。

### 3.4 `av_draw.c`

- 公共覆盖/写像素：`av_plot_coverage` :44-65（coverage>=1 直接 `DrawPixel`；非满覆盖每像素混合）；`av_fill_span` :109-119（`DrawRectangle` 1px 高，利用引擎 span 快速路径）。
- 包围盒/环带裁剪：`av_pixel_bounds` :133-190；`av_annulus_spans` :325-373（逐行生成最多 2 段 span，跳过内孔）。
- `av_draw_ring_arc` :509-636：逐像素 `r2`/sqrt/角度/端帽距离计算，满覆盖像素合并为 run span；轨道 300° 需扫 ~16.8k px（其中大部分 run merge，但仍有端帽/边缘逐像素）。
- `av_draw_ring_dashed` :638-831：**每个环带像素都执行 `av_fast_atan2` (多项式 atan) + floor/phase + 若在 gap 里再 `sinf` 候选距离**；main 7 px 宽 300° 仅 3,064 px 却生成 3,064 runs（无 span 合并）。
- `av_draw_ring_hatch` :833-989：逐像素 `av_fast_atan2` + `floorf` + 两次 coverage，12,172 px 全单像素 run。
- `av_draw_disc` :991-1072（内部满覆盖用 span）；`av_draw_line_aa` :1074-1178（逐像素投影+sqrt）；`av_draw_rect_aa` :1198-1248；`round_rect_fill` :1250-1345（内部 span + 圆角逐像素）；`round_rect_stroke` :1347-1439（整圈 bbox 逐像素两次 round-box SDF）；`round_rect_gradient_v` :1441-1565（逐行计算渐变色 + 内部 span）；`circle_glow` :1567-1695（halo 区域逐像素 sqrt+quadratic coverage，仅实心核用 span；主屏两个 halo 3,228+1,476 px 全部逐像素）。

### 3.5 `av_font.c` / `av_boot.c` / `av_power_view.c`

- `av_font.c`：`find_size` :21-49 线性扫描 sizes；`draw_glyph_inside` :165-271 每 glyph 现场解码 PackBits，`ctrl<128` 字面量 run 逐像素 `DrawPixel`，`ctrl>=128` 常量 run 用 `DrawRectangle` span；`av_text_draw/_centered/_right` :435-471 每次重新 measure/decode glyph 索引；无 glyph bitmap 缓存。
- `av_boot.c`：`boot_draw_top_bar` :28-42 每帧画同为静态的顶栏；`boot_draw_track` :77-95 每帧重建 4 层 track arc；`boot_draw_ticks` :124-178 每帧最多 61 根 `line_aa`（p2 起逐步擦除，p12 后全亮但仍每帧重画）；`boot_draw_probe` :213-257 含 `circle_glow(10.5,28)` 2,188 px + 3 discs + trail arcs；`av_boot_draw` :259-330。每帧 clear 230,400。
- `av_power_view.c`：`pw_build_scene` :171-258；`av_power_draw` :626-643（FULL/LITE 无动画、纯矢量一次性绘制）；ring :436-479（LIVE 实心弧/端帽或 dashed bead）；文本 :544-609；`av_power_frame_keys` :673-709（immediate/value 两级 hash）；`av_power_brightness_target` :711-736。待机门控在 runtime :2629-2687。

---

## 4. 优化建议（P0/P1/P2，含收益、风险与回归）

> 收益中"真机基线"来自 v2.5 日志；Host 数字用于方向/计数对比。因本次宿主机并发负载，Host 绝对 µs 只作相对参考，最终验收必须用真机 `av_perf`。

### P0-1 修复 `av_main_screen_animating()` 卡死 bug（确定 bug，低风险高收益）

- **位置**：`av_main_screen.c:564`（`static ms_anim_t s_anim`）、:595-674；`app_game_runtime.c:1681`（缓存命中提前返回）、:2704（full_rate）。
- **根因**：`s_anim.animating` 只在 `anim_update_ex(..., commit=true)` 被推进/清除；只有 MAIN 绘制会调用它。切到 DETAIL/HUB 后若动画仍在 8 tick 窗口内，`animating` 永远保持 true；`full_rate` 与 page cache 拒绝条件都只看该全局值。
- **建议**：
  1. 把 `av_main_screen_animating()` 改成按当前 tick/屏幕判断（如 `av_main_screen_animating_at(tick)`，`tick - start_tick >= MS_ARC_STEPS` 返回 false；或维护 `s_anim` 时在 screen != MAIN 的 update/render 中强制清除/结束）；
  2. 运行时侧 `page_cache_try_blit_normal` 只在 `ui.screen == AV_UI_MAIN` 时受 MAIN 动画约束，DETAIL/其他屏幕不应被 MAIN 全局状态阻塞；
  3. `transition_sync`/切屏时 `av_main_screen_reset()` 或显式 cancel 动画（注意 reset 会跳变，如果切回 MAIN 预期展示当前值，可直接清 animating）。
- **预计收益**：彻底消除"离开 MAIN 后其他页 30 Hz 全屏矢量风暴"；Host 复现从 40/40 vector 降为正常 10 Hz + 缓存（约 1 次矢量/秒 + 9 次 cached blit）；真机避免每帧 ~40 ms 持续消耗与掉帧。
- **风险**：低；需保证回到 MAIN 后首次帧显示目标值且不重播动画。
- **回归**：保留/新增 Host `bug_anim_stuck`（修复后断言 `detail_stuck` 的 vector 帧 ≤ 4/40 且出现 cached/skipped）；`verify_standby_frames.py`、`verify_boot_standby.py`；真机手动 MAIN 数据刷新—立即切 DETAIL—观察 10 s log 无持续 vector；`av_perf` normal 窗口。

### P0/P1-2 空闲重复帧跳过 + 秒边界局部脏矩形更新（最大性能/电量收益）

- **位置**：`app_game_runtime.c:1698-1701`（`second != page_vector_second`）、:2705-2708（10 Hz 节流）、:2771-2780（cached normal + prewarm）、:2854（render_dirty 清除）；`av_main_screen.c` 的顶栏 LIVE dot（:1310-1374）与 RESET 行（:1845-1964）。
- **问题**：
  - 同秒内 9 次 cached blit 每次拷贝 460,800 B 并提交显示；内容与上一帧完全一致（LIVE dot 也在每秒快照才更新）。真机稳态 `avg_us≈11.9–12.9 ms`、每帧 `release≈25 ms`、display=10 Hz；每秒矢量 `max_us≈52 ms`。
  - MAIN lens 0 显示 `HH:MM:SS` 倒计时（`draw_reset_row`:1881-1886），因此不能简单去掉每秒刷新；但变化只在 RESET 文本区（约 x 150–330, y 365–400）和顶栏 LIVE 点（约 x 420–450, y 44–62，均在纯黑背景上）。
- **建议**：
  1. **帧相同跳过**：当命中 `cached_normal_frame` 且缓存 slot 的 `key + snapshot_generation` 未变、`fade_ticks/boot_fade_left/voice recording/clip` 均为 0、无 overlay/动画时，直接 return（不 BeginDrawing/不提交）；或维护 `last_presented_key` 比较。可把稳态提交从 10 Hz 降到内容真实变化频率（若保留 LIVE dot 平滑动画，则只覆盖小区域）。
  2. **秒边界局部更新**：语义 key 相等、仅 `reset_seconds`/`age_seconds` 或 tick 呼吸变化时，不用整帧矢量：在 framebuffer 上对 RESET 文本矩形清背景（AV_COL_VOID）+ 仅画 reset 文本；对 topbar dot 区域清背景 + 画 glow/disc（或对 RESET 区域用缓存的静态背景矩形恢复再画文字），并把这两个小矩形同步回 page cache slot（`memcpy` 每行小宽度），避免整页 460KB restore 和整屏矢量。
  3. **动态/静态分层（更彻底）**：把静态页面（track arcs、ticks、topbar 左文字、hero/percent/eta/chip/week 等）与动态元素分开缓存；常规帧恢复静态缓存 + 仅画动态小区域。对于 DETAIL 各 tab 同理仅重绘动态区域（时钟/秒数/点）。
- **预计收益**：稳态真机避免每秒 45–52 ms 矢量尖峰；避免 9/10 次无效 460KB 拷贝与 10 Hz QSPI 提交；主机上 cached blit 与 vector 差距 ~50–100×；设备 idle 目标 avg_us ≤ 8 ms（当前 11.9–12.9）、max_us ≤ 15–20 ms（当前 52–62）、present 次数按内容变化降至 ~1 Hz（若不做 dot 平滑）或仅小区域 10 Hz（若做）。
- **风险**：中；倒计时/秒数/STALE 秒数/LIVE 点必须仍准确；`reduce_motion`、英文/中文宽度变化、lens 0/1/2、large_type 下文本矩形需覆盖最宽溢出；overlay/fade/voice 期间必须禁用跳过。
- **回归**：Host 像素级帧哈希对拍（v2.6 关键帧 + 每 state 连续 tick 帧序列）；新增断言：稳态 10 s 内 vector 帧=1（或仅局部 patch 帧 pp<5k）、present 数符合预期；设备 `av_perf` + 截图对比（`qa_v20/v21`）。

### P0/P1-3 将 page cache 扩展到 HUB/SUBPAGE/ABOUT/AGENTS 或做内容变化门控

- **位置**：`app_game_runtime.c:1610-1633`（`page_cache_slot_for_ui`/`page_cache_screen_ok` 仅 MAIN/DETAIL）、:1904-1918（prewarm 约束）、:2748-2780；`av_hub_screen.c`、`av_agent_screen.c`、`av_about_view.c`。
- **问题**：这些屏幕 idle 10 Hz 全屏矢量（Host 40/120、30/90、30/90 全 vector）；真机 v2.5 非缓存页窗口 `avg_us 31–40 ms` 连续 5 s（每帧都是矢量），按住期间 30 Hz 全矢量超过预算。
- **建议**：
  1. 最直接：复用 page cache 机制，把 HUB/SUBPAGE/ABOUT/AGENTS 纳入（key 已有 `screen/hub_row/subpage/sub_row/lang/agent_*` 等字段，需补充 agent snapshot 字段/内容版本与 time/tick 呼吸规则）；可先复用 3 slots（当前 MAIN/DETAIL 已共用 3 slots；至少为当前屏幕缓存 1 页，sweep 邻页不需要预 warm）。内存每 slot 460,800 B PSRAM，当前 1.38 MB；PSRAM 可用约 11.1 MB（v2.5 log `psram=11379856` free? 实际 heap/psram 字段），可增加 1–2 slot，或按屏幕复用 slot 并在切屏时失效。
  2. 对这些屏幕取消 30 Hz 触摸 hold 全矢量（pointer_down 时若页面语义未变应 blit 缓存；只有真正交互控件状态改变才重画局部）。
  3. 若暂不扩缓存，至少把 idle 节流从 10 Hz 改成按内容变化（live dot 呼吸可独立小区域叠加），避免无意义 10 Hz 全屏矢量。
- **预计收益**：HUB/SUBPAGE/ABOUT/AGENTS 空闲从每帧 31–40 ms 全矢量降到 cached blit（~7 ms → 再叠加帧跳过/局部更新可更低）；消除 30 Hz hold 掉帧；显著降低非 MAIN 页面 CPU/电池与发热。
- **风险**：中；缓存失效（agent 列表/状态、设置值、语言、亮度、live/stale 呼吸、日期时间）必须完整；`av_agent_screen_draw_ui` 数据源是全局 `av_agent_snapshot()`，需要显式版本/哈希加入 key 或每次绘制前比较。
- **回归**：Host 新增 `hub_idle`/`hub_hold`/`subpage_idle`/`agents_idle` 断言 cached 比例；PNG 对拍；`verify_standby_frames.py`/`verify_boot_standby.py`；真机 `av_perf` 在 HUB/子页停留 15 s。

### P1-4 弧扫 30 Hz 改为"缓存底图 + 局部圆环重绘"（保留流畅动效且不进全屏矢量）

- **位置**：`app_game_runtime.c:1680-1681`、:2704；`av_main_screen.c:1489-1554`（arc + hatch + cap glow）。
- **问题**：8 tick 弧扫（以及换 lens/换数据的 swipe settle）期间 `av_main_screen_animating()` 导致 page cache 永不命中，连续 10 帧全屏矢量（Host `main_live_sweep` 10 vector/12 tick；`main_settle/post_swipe` 连续 8–9 帧）。真机单矢量帧 >33 ms，30 Hz 必掉帧；同时每次切页都触发一次。
- **建议**：
  1. 弧扫帧先 blit 已有 active page cache（或静态底图缓存），只对圆环 annulus 的脏角度区（旧/新弧扇形 + 端帽/glow bbox，用 scissor 裁剪）重绘背景轨道+新弧+cap；外圈 ticks/文字不动。
  2. 或先将静态底图（无 live arc/cap）缓存到 PSRAM，扫针帧只恢复底图局部并画弧；扫针结束再刷新整页快照。
  3. 若实现成本高，可把扫针动画降为 10 Hz（与空闲同节拍）或只在 `reduce_motion=false` 且设备实测有预算时启用 30 Hz；用户要求流畅，优先局部重绘。
- **预计收益**：弧扫每帧从 ~68k px 全屏矢量（真机 40–52 ms）降到圆环局部区域（约 5–8k px + 少量文字/端帽，预计数 ms 量级）；30 Hz 不再超预算；换页后动画保持。
- **风险**：中高；局部重绘的像素边界、端帽跨界、hatch 交互、抗锯齿与全帧 PNG 必须 bit-identical（或视觉允许）；scissor/camera 坐标需谨慎。
- **回归**：Host 采集扫针每帧与全矢量参考帧 diff=0；`main_live_sweep` 帧 pp 显著下降；真机 `av_perf` 在数据更新时 max_us < 33 ms 且无 dropped；拖拽 settle 视频/日志。

### P1-5 虚线/斜线与光晕原语优化

- **位置**：`av_draw.c:638-831`（dashed，每像素 atan2/gap sinf）、:833-989`（hatch，每像素 atan2/floor）、:1567-1695`（glow 逐像素 sqrt/quadratic）、:509-636`（arc 可进一步减少逐像素端帽/角度分支）。
- **数据**：Host best-of-5 `ring_dashed_main_stale` 3,064 px 1,119 µs（全部单像素 run），`ring_hatch_main` 12,172 px 2,147 µs；`circle_glow` 主屏双 pass 约 176 µs Host；主屏 OVER 76,087 px/34,401 runs 成本高于 LIVE 68k/26.7k。STALE 真机/子页都可能受益；待机 dashed 也 466 µs/1,938 px。
- **建议**：
  1. **dashed → 分段 arc**：当 `gap_width_px > width`（或 cap 不重叠；主屏 `gap_deg 6.2°` @R150 ≈ 16.2 px > width 7，待机 `4.8°` @R96 ≈ 8.0 px > width 4，满足），按 pitch 计算 N 段（主屏约 41 段、待机约 28 段），每段直接调用优化后的 `ring_arc`（圆角端帽天然一致，角度裁剪不再需要 atan2）；若 gap 小/覆盖重叠则回退现算法。
  2. **hatch**：可预生成固定参数（R/W/sweep/spacing/thickness）的遮罩缓存（PSRAM 或小位图），或按行将 stripe 边界转换为扫描区间后 span 填充；至少避免每个像素重复算 `delta/floor`；WARN/CRIT/OVER 极少同时出现可低优先级。
  3. **glow**：外层 halo 低 alpha 且大范围；可降采样预计算径向 alpha 查找表（按 `d2` 索引/256 级）避免逐像素 sqrt/除法；保持像素精度误差阈值内即可（PNG 对拍/视觉）。
  4. **arc**：实心弧把 `in_span` 判断与角度常量提到行外/按行裁剪角度范围；保持像素一致。
- **预计收益**：STALE/UNPAIRED/WARN/CRIT/OVER 状态矢量帧成本显著下降（dashed 相对同像素实心弧约 19× per-pixel；host 上 STALE 虚线本身比实心弧多 ~0.8 ms/帧）；待机 FULL STALE 也降。
- **风险**：中；圆角端帽在分段 arc 处必须与现 dashed 结果像素一致（尤其 cap 重叠边界）；hatch/glow 若改算法需视觉/PNG 容差回归。
- **回归**：`av_draw` 像素级局部/全帧对比（覆盖 sweep<360、gap<=width、radius<width/2、负/非有限输入）；Host `bench_direct` 对比；真机截图 + `av_perf` 在 STALE/WARN/OVER。

### P1-6 prewarm 策略与尖峰治理

- **位置**：`app_game_runtime.c:1871-1918`（`page_cache_prewarm_dir` 渲染邻页后整页 `page_cache_restore`）、:2773-2778。
- **问题**：v2.5 27/90 窗口有 prewarm（76 帧），窗口 max 61.5–68.0 ms，avg 14–28 ms；邻页渲染 + 460KB 恢复都在渲染回调里，造成明显卡顿尖峰，且空闲页为可能永不滑动的邻页消耗 CPU。
- **建议**：
  1. 数据变化后先延迟 1–2 s 再 prewarm（等渲染/UI 安静），或限制每 N 秒最多一次，避免连续多帧 prewarm（v2.5 见 `prewarm=6/7/8`）；
  2. 只在 `!pointer_down && !voice && 屏幕与交互冷却` 且前台空闲超过阈值时执行；指针靠近屏幕/第一次移动前无法预测，但可保留"首次拖动 fallback ~33 ms"与"prewarm 尖峰 68 ms"的权衡，或把邻页渲染放到主帧之后的下一 tick 拆分（先加载/缓存，后恢复），避免单帧同时做两件事；
  3. 若实现 P0/P1-2 静态/动态分层，可去掉邻页整页渲染的 prewarm，改为按需渲染/局部合成。
- **预计收益**：消除 27/90 空闲窗口的 63–68 ms 尖峰；稳态 avg 从 12 ms 进一步受控；减少无意义 CPU。
- **风险**：低-中；首次滑动可能 1 帧 fallback（真机 ~33 ms，现有已接受过一次 fallback 33.4 ms），可通过"按下瞬间同步邻页（touch hold 期间预渲染，有一拍缓冲）"规避：`pointer_down` 且未达 10 px 拖动前，在 touch blit 后空闲预算里同步邻页（缓存已 warm 则 0）。
- **回归**：Host `main_drag` 首次 fallback 帧计数；真机拖拽 `av_perf gesture=drag cached=4 fallback=0` 与 normal 窗口 max_us。

### P1-7 补齐 boot/standby 真机逐帧计时，再决定 boot 进一步优化

- **位置**：`app_game_runtime.c:2603-2623`（boot render 只有 5 秒汇总，无逐帧日志；boot 帧计入 normal :2621）、`av_boot.c:259-330`。
- **事实**：v2.6 设备 boot 30 tick 用时 1003 ms（33.43 ms/tick vs 33.33 budget），reduce 422 ms；Host boot p12–p29 34.8k px/14.1k runs（约为 MAIN 68k px 的一半，但全屏 61 根 tick line_aa + 文字 + glow）；且 boot 每帧固定重画顶栏 / 完整 track 4 层 / 全部 ticks（p2 后部分，p12 后全量），`clear 230,400`；真机 QSPI 全屏提交约 19–24 ms（`docs/research-boot-animation.md`），叠加矢量渲染有接近/超过 33 ms 风险，当前证据不足。
- **建议**：
  1. 在 `ESP_PLATFORM` 下增加低频/可开关日志（或 `av_perf` 汇总）：`av_boot frame p=.. us=..` 记录每帧 `boot_us`、以及 boot 结束汇总 max/avg/dropped；避免刷屏可仅在调试开关或每帧 `ESP_LOGD`/汇总一次。
  2. boot 静态元素缓存：顶栏文字（每帧 757 px/698 runs）只画一次/缓存位图；track 4 层 arc 只在 sweep 变化时画；ticks 可按 wipe front 增量画（p2..12）而不是每帧重画已亮 ticks；铭牌在 p5..10 进入后静态；probe 仍逐帧。
  3. boot 帧不要计入 normal `av_perf` 窗口（`perf_note_frame` 增加 scene 类型或独立 boot 累加器），避免污染 idle 数据；standby 同理单独统计。
- **预计收益**：获得可验证的 boot 帧预算证据；如真机超预算，静态缓存可显著降低 p12–p29 渲染时间，确保 30 Hz 满帧启动动画。
- **风险**：低（日志/缓存需保持像素一致；boot 静默窗口约束不变：不得产生亮度/音频/触觉）。
- **回归**：`verify_boot_standby.py` 20/20、PNG 帧差异；真机 boot log 新增 `frame=.. us=..` + handoff 时间；`av_perf` idle 不受 boot 污染。

### P2-8 亮度 0x51 写入改为非阻塞/帧后安全点

- **位置**：`app_game_runtime.c:2549-2568`（`raylib_lite_raylib_port_flush(250u)` 在 `update()` 内同步调用，失败后 30 tick 重试）、`av_power_brightness_target`/`av_standby_brightness_pct`。
- **问题**：每次目标变化（SLEEP 进/出、自动 DIM、手动模式切换、唤醒）在 update 路径同步 flush 250 ms；若 presenter 正在传输上一帧，update 可能阻塞到该帧完成，推迟输入/渲染下一帧（面板 0x51 又必须避开 SPI 传输以防死锁，因此不能简单去掉保护）。
- **建议**：保留"presenter drain 后再写 0x51"的安全约束，但改为非阻塞状态机：update 只记录 pending target；在 `EndDrawing()`/present 之后或下一 tick 用非阻塞检查（`port_flush(0)` 或 presenter idle 标志）成功即写，否则继续重试（不阻塞主循环）；或者放到专门低优先级任务/事件队列（需保持与 display worker 的同步语义）。失败/忙碌期间 UI 继续渲染，亮度在上一次帧提交完成后立即生效（毫秒级）。
- **预计收益**：消除极端并发下最长 250 ms 的 update 阻塞/唤醒延迟；亮度响应更平滑。
- **风险**：中；0x51 与 SPI 并发竞态死锁是历史严重问题，需重新验证 `stress_brightness.py` 120 次快速切换 + sleep/wake 压测 + 长稳日志，必要时保留 fallback 同步路径。
- **回归**：Host 无法验证硬件 flush，需真机 `stress_brightness.py`、`verify_boot_standby_device.py`（enter→applied→frame 时间）、`av_hw` 日志与 0x51 值；记录 wake 延迟 p95。

### P2-9 字体/布局/栈与缓存细则

- **位置**：`av_font.c:21-49`（`find_size` 线性扫描）、:165-271（glyph PackBits 现场解码、`ctrl<128` 逐像素 DrawPixel）、:408-470；`av_main_screen.c` `compute_layout` :1058-1227、`draw_provider` :1559-1599、`draw_reset_row` :1893-1928、`draw_week_row` :1974-2129 等每帧多次 `av_text_measure`；`app_game_runtime.c` 每帧多个 `av_page_cache_key_t` 栈变量（~230 B × 多层）。
- **建议**：
  1. `find_size` 结果按 (face,px) 小查找表/缓存；或按 face 静态表 switch px；`av_text_measure` 对同帧重复字符串（topbar "TOKEN DIAL // 01"、chip、reset label）缓存 width；布局可按 `(screen,state,lens,lang,large,textKey)` 缓存 `ms_layout_t`，仅在语义变化时重算；
  2. glyph 解码：对 `ctrl<128` 中连续的 `coverage==255`/同 alpha 像素合并为 span（`DrawRectangle`），或预解码 glyph 到小透明位图缓存（内存代价）；收益在设备无 SIMD 上更明显；
  3. page cache key 可改为 64-bit hash（或缓存 UI 子键）避免每帧 memset(~230B)+逐字段比较多次；同时把 `av_page_cache_key_t` 大结构从多层嵌套栈移到状态/单层临时（减少任务栈压力，符合项目 <128B 栈对象建议）。
- **预计收益**：中等偏小（Host 文本测量单次 0.03–0.05 µs 很低，但布局循环次数多；glyph 绘制占主屏一定比例）；主要降低 CPU 与栈余量风险。
- **风险**：低-中；PNG/状态 hash 对拍必须一致。
- **回归**：Host 全部 replay state hash 与帧 PNG 对拍；`verify_firmware.py`、`verify_standby_frames.py`；真机截图。

### P2-10 Page cache slot 共享 MAIN/DETAIL 的缓存抖动

- **位置**：`app_game_runtime.c:1610-1627`（slot 0..2 映射 MAIN lens 或 DETAIL tab 共用同一组槽位，`entry->key.screen` 不匹配即失效）。
- **现象**：MAIN↔DETAIL 切换会覆盖槽位，返回时冷启动（每次全矢量 + 邻页预热）；Host `main_drag` 后 settle/返回出现连续 vector 混有 prewarm。不是正确性问题，但影响切屏响应与功耗。
- **建议**：若 PSMEM 允许，增加 1–2 个槽位或按屏幕分区（例如 MAIN 3 槽 + DETAIL 3 槽 = +1.38 MB，当前 PSRAM 约 11.4 MB 可用，需核对实际余量）；或退出屏幕时保留当前槽位的 key 并只覆盖最少使用的槽；更简单：在 DETAIL 绘制前不覆盖 MAIN 当前槽（当前页 slot 映射按 screen 分区，slot 数量从 3 提到 4 或 6，按 PSRAM 预算选择）。
- **预计收益**：切屏返回 MAIN/DETAIL 首次帧命中缓存（避免 45–52 ms 矢量 + prewarm 63 ms 尖峰）；减少缓存抖动。
- **风险**：低（需 PSRAM 预算/分配失败 fallback 仍有效）；key 已含 screen 字段。
- **回归**：Host 切换 MAIN↔DETAIL↔MAIN 连续帧统计 cached/vector；真机切屏 `av_perf` 最大帧耗时。

### P2-11 测量/代码一致性小问题

- `perf_note_frame`（:307-352）把 boot/standby 帧当 normal 统计，建议增加 `perf_note_boot`/`perf_note_standby` 或 scene 标签，否则 v2.7 `av_perf normal` 在启动/待机后失真（验收需剔除或单列）。
- `av_perf` normal 窗口只在 `ESP_PLATFORM` 编译，Host 基准与真机指标口径不同（Host 无计时日志；真机 av_perf 含 BeginDrawing/EndDrawing 时间）；建议保留同一埋点口径并让 v2.7 真机验收脚本截取包含 `av_perf` 的快照。
- `full_rate` 含 `pointer_down`（:2700-2701）：在不可缓存页即使手指静止不动也会 30 Hz 全矢量；P1-3 扩展缓存后可自然修复（cacheable 页走 touch blit），否则建议 `pointer_down` 仍保持 30 Hz 但页面内容不变时只 blit/跳过。
- `av_live_service`/新数据到达不直接置 `render_dirty`，依赖下一次 10 Hz tick 的语义 key 失配 → 数据到达最多延迟 2 tick + 首帧渲染才启动弧扫（Host `main_live_sweep` 前 2 tick skipped）；若希望即时响应可在 `av_live` 有变化时置 dirty（成本很低）。

---

## 5. 建议实施顺序与验证方案

### 5.1 实施顺序（建议 v2.7 分 3 个提交/阶段）

1. **阶段 0（先止血 + 补测量）**：
   - 修 P0-1 `s_anim` 卡死（小改动）。
   - 给 boot/standby 增加逐帧/汇总计时日志，独立 perf 累加器；补 v2.7 真机 `av_perf` 采集脚本（验证脚本保存 `mosaico.py iris logs --snapshot --grep av_perf` 原始行，覆盖 boot 后、idle MAIN、HUB/子页、STALE、QA 后）。
   - 先取一份 v2.7 真机基线（当前 v2.6 无 `av_perf` 数据）。
2. **阶段 1（大收益）**：
   - P0/P1-2 空闲帧跳过 + 秒边界局部更新（先 MAIN，再 DETAIL）。
   - P0/P1-3 扩展缓存到 HUB/SUBPAGE/ABOUT/AGENTS（先缓存当前页，避免 30 Hz hold）。
   - P1-4 弧扫局部重绘（如实现风险高，先降扫针 10 Hz 或保留缓存底图局部）。
3. **阶段 2（原语与细节）**：
   - P1-5 dashed→分段 arc（最确定收益）、glow/hatch 优化。
   - P1-6 prewarm 延迟/节流 + touch-down 预渲染策略。
   - P2-8 亮度异步、P2-9 字体/布局、P2-10 slot 拆分、P2-11 清理。

### 5.2 Host 验证矩阵

| 验证 | 命令/文件 | 通过标准 |
| --- | --- | --- |
| 编译/微基准 | `python run_bench.py direct`（本目录） | 编译 exit 0；关键原语像素计数与 `bench_direct_*.tsv` 对比；优化后 dashed/hatch µs 下降、像素/PNG 不变 |
| 运行时帧分类 | `python run_bench.py` 全 mode | `main_demo_idle` 稳态 10 s vector ≤ 1/s（或局部 patch ≤5k px）、cached/skip 符合设计；`hub_idle` 等 cached/变化驱动；`bug_anim_stuck` `detail_stuck` vector ≤4/40 且有 cached；`standby_runtime` 仍 1 帧/进入 + 0 空闲 + SLEEP 1 黑帧后 0 |
| 状态/像素回归 | `tools/verify_boot_standby.py`、`tools/verify_standby_frames.py`、`tools/verify_firmware.py` | 全部 PASS（20/20、15/15、9/9，model 460 checks）；关键帧 PNG/hash 与 v2.6 一致或经确认 |
| 静态契约 | `tools/verify_v06_contracts.py --strict --skip-ui-assets` | 22/22 PASS；不新增 hex/字体/堆分配/大栈 |
| 现有基准对比 | `bench_direct_best.tsv` / `bench_*.tsv` 重新生成 | 记录改动前后同环境（尽量空闲）对比；以 raster counters 为主 |

### 5.3 真机验证（只能用官方 `mosaico.py`，不碰偏好/Desk）

| 场景 | 采集/命令 | 目标 |
| --- | --- | --- |
| v2.7 基线 | 官方 `mosaico.py iris logs --snapshot --grep av_perf --project projects/token_dial --device-id ...`，分别在 boot 后 30 s、MAIN idle 60 s、HUB/子页停留 15 s、STALE 状态 | 必须包含 `av_perf: render_perf normal ...` 与 `gesture=drag` 行（补齐 v2.6 缺口） |
| MAIN idle | 同上 5 s 窗口 | `avg_us` 从 v2.5 约 11.9–12.9 ms 降到目标 ≤8 ms；`max_us` 从 52–62 ms 降到 ≤20 ms；无持续 52 ms/秒尖峰 |
| HUB/SUBPAGE/ABOUT/AGENTS | 停留 15 s + 按住 2 s | normal 窗口不再出现 31–40 ms 连续 avg；pointer 30 Hz 无 dropped；cached 比例上升 |
| 拖拽/切页 | QA/`gesture=drag` | 保持 `frames=4 avg_us≈8 ms max_us≈9 ms cached=4 fallback=0`；不因缓存扩展回归 |
| 待机/唤醒 | `verify_boot_standby_device.py` + 日志时间戳 | 保持 24/24 PASS；SLEEP 1 黑帧后 0 帧；亮度 enter→applied→frame 不退化（当前 8–31 ms） |
| boot | 逐帧新日志 + `verify_boot_standby_device.py` | 30 tick 总时长 ≤ 1,000 ms 附近且每帧 `us < 33,300`；无掉帧；reduce_motion 12 tick 稳定 |
| 亮度压力 | `stress_brightness.py` | 120/120 ok、无死锁、恢复 prefs；若改异步，记录 wake/apply 延迟分布 |
| 既有门禁 | `verify_hw_feedback.py`、`test_dnd_sound.py`、`qa_v20.py`、`qa_v21.py` | 全部 PASS，恢复原偏好/不触碰 Desk |

---

## 6. 证据文件索引与复现

- 本报告：`D:\Mosaico\agent_vane_ws\evidence\v27-agents\performance-audit.md`
- Host 基准目录：`D:\Mosaico\agent_vane_ws\evidence\v27-agents\perf\`
  - `perf_bench.c`、`run_bench.py`、`compile.log`
  - `bench_direct_best.tsv`、`bench_direct_run0..4.tsv`、`bench_direct.tsv`
  - `bench_boot.tsv`、`bench_main_demo_idle.tsv`、`bench_main_live_idle.tsv`、`bench_main_drag.tsv`、`bench_detail_idle.tsv`、`bench_hub_idle.tsv`、`bench_agents_idle.tsv`、`bench_standby_runtime.tsv`、`bench_bug_anim_stuck.tsv`
  - `summary.json`
- 复现：
  ```powershell
  python -X utf8 D:\Mosaico\agent_vane_ws\evidence\v27-agents\perf\run_bench.py
  # 或单独：run_bench.py --no-build direct
  ```
- 真机 v2.6 证据引用：`token_dial/evidence/firmware/v2.6/device/boot_standby_device.log`、`brightness_stress_logs.txt`、`brightness_stress_console.log`、`final/summary.md`；v2.6 build host：`build/host_boot/boot_pXX.log`、`build/host_standby/summary.md`。
- 真机 v2.5 性能基线：`token_dial/evidence/firmware/v2.5/device/perf_idle_logs.txt`；v2.5 README 的 idle 范围结论与本次解析一致（90 windows，稳态闲置 `avg_us 11,886–12,930`，含 prewarm/其它页面到 39,876）。
