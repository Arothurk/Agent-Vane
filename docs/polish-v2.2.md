# Token Dial v2.2 · 滑动页缓存（PSRAM / 帧缓冲直拼，2026-12-25）

设备 `4553502d49524953010030eda0f4609e` · app `2.2.0` · boot `9657428496868599492` · `crash_count=0`
WebUI `http://127.0.0.1:8791/` · version `2.2`

## 1. 为什么 v2.1 仍卡

v2.1 已做 5-tick 缓动、可见区 scissor 与重复清屏移除，但**每一帧拖动/过渡仍然重新执行两层完整矢量页面绘制**（主屏 480×480 环/刻度/字体逐像素 AA）。在设备 RISC-V 320 MHz 上这是主要耗时，scissor 只在写像素时裁剪，无法省掉矢量扫描和字形循环；因此手感仍明显掉帧。

## 2. v2.2 方案：整页 RGB565 快照缓存 + 直接帧缓冲拼合

- **PSRAM 页缓存**：启动时用 `heap_caps_malloc(MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT)` 分配 3 个 480×480 RGB565 页面缓存（`3 × 460,800 = 1,382,400 B ≈ 1.32 MiB`，设备内 16 MB PSRAM）；两个方向的对页（MAIN 5H/WK/30D 或 DETAIL PULSE/LEDGER/LOG）都可立即命中。分配失败自动回退 v2.1 矢量路径，不崩溃。
- **只渲染一次**：正常静止帧绘制当前页后把帧缓冲内容快照到当前 slot；空闲帧（10 Hz）每次预热一个邻页（绘制→快照→恢复当前页帧缓冲，最终呈现仍是当前页）；`pointer_down` 后 10 px 拖动阈值之前的按住帧直接贴当前页缓存，避免触摸起始的矢量重绘卡顿。
- **拖动/缓动只做内存拷贝**：`draw_swipe_pair_cached()` 通过 `raylib_lite_raylib_get_framebuffer()` 取得帧缓冲指针/stride，按当前 `offset_x` 把两页缓存逐行 `memcpy` 到可见区域（整屏恰好被两页覆盖），不再执行任何矢量绘制/清屏；`av_voice_draw_ui` 叠加层和转场 fade 仍按原顺序覆盖在上层。
- **缓存一致性**：每页保存确定性渲染 key（UI + 可见 view 数据）。空闲时完整 key（含倒计时秒）变化即刷新；拖动时用语义 key（忽略逐秒倒计时/age 字段）避免每秒重建，数据/状态（LIVE/STALE/provider/百分比等）变化时立即重建。切屏/切页由 `screen + slot` 校验，旧缓存不会跨页误用。
- **零行为变化**：手势阈值（48 px）、左滑=下一档/右滑=上一档、缓动 5 tick、热区、voice 叠层、转场淡入、STALE/LIVE 语义保持。

### 关键实现位置

- `app_game_runtime.c`：`av_page_cache_key_t` / `page_cache_build_key()` / `page_cache_key_semantic_equal()`；`page_cache_snapshot/restore/blit`；`page_cache_render_page()`；`page_cache_refresh_active()`；`page_cache_prewarm()`；`page_cache_ensure_for_drag()`；`draw_swipe_pair_cached()`；`initialize/shutdown` 分配/释放。
- 设备日志确认（官方 `mosaico.py iris logs --snapshot --grep av_perf`，已保存在 `evidence/firmware/v2.2/device/cache_logs.txt`）：
  - `I (1157) av_perf: swipe_cache=ready bytes=1382400`
  - `I (64153) av_perf: swipe_cache=blit stride=480`

## 3. 性能证据

### Host（同渲染器，仅用于相对测量，不等同设备 FPS）

`evidence/firmware/v2.2/build/swipe_cache_host_measure.log`（`raylib_lite_host_game_render_rgb565_v1` 单帧计时，连续 10 个拖动帧 + 7 个松手帧）：

| 场景 | v2.1 Host | v2.2 Host |
| --- | --- | --- |
| 拖动预览帧 | 1.27–1.82 ms / 63,531 primitive writes | **0.016–0.021 ms / 0 primitive writes / 0 clear pixels** |
| 松手缓动帧 | 2 层矢量重绘 | **0.015–0.018 ms**（缓存段） |
| 正常静止帧 | ~0.48–0.71 ms | 0.44–0.48 ms（偶发一次邻页预热） |
| 触摸按下（阈值前） | 全矢量重绘 | **0.015 ms**（贴当前页缓存） |
| 松手落位后的下一静止帧 | — | 0.44–0.48 ms（恢复实时矢量动画） |

> 设备侧已用日志确认缓存成功分配（1,382,400 B）且拖动实际走 `blit` 路径；真机绝对帧率未用仪表直接测量，以用户手势体感为准。

## 4. 真机验证

- **构建**：`mosaico.py game build --project projects/token_dial --target iris` exit 0，warnings 1，firmware 2.51 MiB；bundle `1,553,231 B` SHA-256 `CC8FFBD168FB99ECDFC1EF0C4BD292343166E06422EBC52BA1E7EC627FB9941A`。
- **安装**：官方 `iris system-update --bundle ... --device-id 4553502d49524953010030eda0f4609e --json` 成功；op `4e334c1d-0c6b-4b05-a9ba-df3aefb5b6fe`；`ota_0.bin` `2,634,224 B` SHA-256 `d93525a256f86e5164e54e93aff49c6f8527bde9a5214f7b9a865bc4d44c3246`；ELF SHA-256 `5D3499CE54BDBEDFE33F1FC77DB7969D7F56426458F85F3CD3587AE7303AC6F5`；boot `4866340030771286367`（前 `17919118348133130696`），app **2.2.0**，healthy。
- **`qa_v20.py`**：**20/20 PASS**（`evidence/firmware/v2.2/final/`，23:58:15→00:01:01 +08）：MAIN LIVE 99% / ring 100.7；左滑 WK 22.0 → 30D 51.0；右滑 WK 21.7 → 5H 101.0；PULSE/AGENTS/STALE 保留/恢复/voice 采集/叠加层自动隐藏全部通过。语音采集 `bytes=35072, chunks=18, nonzero=0.8426, peak=6386 (-14.2 dBFS), rms=514.2, clipped=0, gain_db=24`。
- **`qa_v21.py`**：**8/8 PASS**（00:01:09→00:02:03 +08）：官方重启 boot `4866340030771286367 → 9657428496868599492`；主机离线时 NVS 恢复 STALE；恢复 LIVE 101.0。
- **回归**：Bridge **311 tests OK**；`verify_firmware.py` **9/9 PASS**（host_sim 120 帧 exit 0；tap/swipe_right/swipe_left 帧哈希 `8ac157a36ae1 / 2ac0ea9be3ac / e9e29665ec0e`）；`verify_ui_assets.py` exit 0 errors=0 warnings=6；`verify_v06_contracts.py --strict --skip-ui-assets` PASS 22/22；`qa_v20 --self-test` 24/24、`qa_v21 --self-test` 10/10。
- **WebUI**：版本升至 `2.2`；`/api/health`=2.2、`/api/device`=2.2.0 boot 9657428496868599492 crash 0、`/api/service` running；`/api/voice` 可读（显示已有真实语音目标 `S1 · Mosaico ASCII小游戏创意方案 · SENT`，源自 18:16 的实际语音记录，非本轮 QA 发送）。

## 5. 边界

- 缓存内存位于 PSRAM，拖动时每帧约 460 KB 行拷贝；如后续仍需更低延迟，可进一步用双缓冲/局部行差分或引擎纹理层，但当前矢量重绘已完全移出拖动热路径。
- 设备日志仅证明缓存 ready + blit 路径使用；精确设备 FPS 需后续硬件计时仪表（host ms 不可当作板端帧率）。
- 其他未验证项同 v2.1：物理 AI 键按压、真实声学→ASR 人工环境、Windows 注销/登录自启、BURN/ETA 仍为推导估算。
