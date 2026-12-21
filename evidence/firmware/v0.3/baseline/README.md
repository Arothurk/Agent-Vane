# Token Dial v0.3 QA 基线（2026-12-21/22）

- 工具：`token_dial/tools/qa_v03.py`（v1.0，Python 3.12 标准库）
- 运行命令：`python -X utf8 D:\Mosaico\token_dial\tools\qa_v03.py --device --host --tag baseline --features v03 --replay all`
- 时间：`2026-12-22T00:02:35+08:00` → `2026-12-22T00:04:42+08:00`（总耗时 `126.67s`）
- 总判定：`ok=true`（设备矩阵完成、host PASS、图像分析完成；v0.3 设备场景按预期 `expected-unsupported` 跳过）
- 输出目录：`D:\Mosaico\token_dial\evidence\firmware\v0.3\baseline`

> 说明：本基线运行时设备仍运行 **Token Dial 0.1.0**（`firmware_sha256=f6f57996…f6e3`，`boot_id=12210142247374010710`）；同时 `agent_vane_ws/projects/token_dial` 源码正处于 v0.3 并行合并过程中（`av_draw.c` / `av_font*.c` / `av_main_screen.c` / `av_secondary.c` 已出现）。因此 **设备截图是 0.1.0 旧观感基线**，而 **host 仿真反映的是当前 v0.3 源码**（渲染帧约 301–395 色、带抗锯齿）。

## 1. 设备矩阵（`--device`）

- device_id：`4553502d49524953010030eda0f4609e`
- boot_id：`12210142247374010710`（运行前后一致）
- firmware_mode：`normal`；app_version：`0.1.0`；project：`token_dial`
- 矩阵：3 provider × 7 phase = **21 张 480×480 PNG**（`device_<provider>_<phase>.png`）
  - provider：`claude` / `codex` / `opencode`
  - phase：`normal` / `pace` / `warn80` / `crit95` / `over` / `stale` / `offline`
- 手势：共 **30** 次，全部 `status=succeeded` 且 `accepted=true`（`device_matrix.json` 的 `gesture_log`）
  - 6 次 phase 归一化 tap（运行开始时设备停在 PACE，由信号绿探针自动循环回 NORMAL）
  - 24 次矩阵手势：21 次 `tap`（每个 provider 7 次循环）+ 3 次 `swipe_right`（切 provider 并最终恢复 `CLAUDE / NORMAL`）
- 每张 PNG 在 `device_matrix.json` 的 `matrix[]` 中包含：`device_id`、`boot_id`、`firmware_mode`、`app_version`、`firmware_sha256`、`project_name`、`operation_id`（截图操作 ID）、`size`、`sha256`、`width`、`height`、`gesture_log`（到达该画面的手势）、`screenshot_attempts`。
- 截图方式：同一 Gateway 的 `esp_iris.py ctl --url URL --json screenshot`（每张约 1.4s；`--screenshot-method mosaico` 可切换回 `mosaico.py iris screenshot`）。首张 `device_claude_normal.png` SHA-256 `19f5d17ed40d…4689` 与旧基线 `evidence/firmware/device/device-current-review.png` 完全一致（`old diff=0.00%`），确认初始/最终状态正确。
- 结束状态：`final_normalization.ok=true`（0 次额外 tap，信号绿探针确认 NORMAL），provider 已右滑恢复为 `CLAUDE`。

### Gateway 清理

- 启动方式：官方 `python -X utf8 mosaico.py iris run --project projects/token_dial`（未执行任何 restart / flash / recover / 串口写）。
- 清理步骤（`logs/cleanup.json`）：
  1. `mosaico.py iris release --device-id 4553…609e --project projects/token_dial --json` → `{"released":"device:4553502d49524953010030eda0f4609e"}`；
  2. `taskkill /PID <our-run-pid> /T /F` 结束本次脚本启动的 `iris run` 客户端进程树；
  3. `mosaico.py iris status --project projects/token_dial --json` → `{"running": false, "session": null}`（无 orphan）。
- 最终 `iris status` 复核：项目无存活 Gateway、无 orphan ownership；未触碰其他项目 Gateway。
- 备注：调试期间一次脚本清理属性名缺陷导致 1 次 orphan claim，已用官方 `mosaico.py iris reconcile --device-id 4553…609e --project projects/token_dial --json` 清理（`{"reconciled":"device:…"}`），最终基线运行本身清理为 clean。

### v0.3 功能场景（`--features v03`）

- `device_matrix.json` → `v03.status = "expected-unsupported"`（非 fatal）。
- 原因：运行时源码已出现 PULSE/HUB 标记（`av_pulse_draw`、`av_hub_draw`、`av_secondary.h` 等），但设备 `app_version=0.1.0` 属于 pre-v0.3，因此跳过长按（PULSE）、下滑（HUB）和倒计时截图；未产生 `device_pulse.png` / `device_hub.png`。
- 设备升级到 v0.3 后重跑：`--device --features v03`；若版本号未提升可加 `--force-v03`（仍需源码标记）。

## 2. Host 仿真（`--host`）

- 命令：`python mosaico.py game sim --project projects/token_dial --headless --frames 120 --state-output host/host_sim_state.json`（`CC=D:\Mosaico\agent_vane_ws\.tools\host-cc\bin\cc.cmd`，`IDF_PATH`/`IDF_TOOLS_PATH` 已设置）。
- 结果：**PASS**（`host/host_results.json`）
  - 画面：`480×480`，`frames=120`，`tick_hz=30`
  - `host_render_ms = 0.5689`（`host_render_mean_ms = 0.5689`，约旧 0.6ms 的 `0.948×`，低于 3ms 预算）
  - `host_encode_ms = 42.0482`
  - `state_hash = 069b0478`
  - 帧文件：`host/host_sim_frame.png`（35,571 B，SHA-256 `03a9f100b9de…`）
- 回放（`--replay all`，6/6 PASS，帧均为 480×480）：
  - 旧语义：`tap` → `state_hash=00e1ce67`；`swipe_right` → `0117ea51`；`swipe_left` → `00aa5ce2`
  - v0.3（host 源码已支持）：`long_press` → `024fbd22`；`swipe_down` → `00e36794`；`swipe_up` → `00df4c7c`
- 备注：并行合并期间曾出现 `game.sim.json` 已列新源文件但文件尚未写完的临时失败（`simulator source is missing`），脚本按“非 fatal”记录并继续；最终基线运行在源码文件齐备后通过，本目录保存的是最终通过结果。

## 3. 图像分析（`analysis.json` / `summary.md`）

- 共分析 28 张 PNG：21 张设备截图 + 7 张 host 帧（主帧 + 6 回放帧）；全部为 480×480，无警告。
- 设备（0.1.0 旧位图渲染）：
  - 非黑像素：`8.89%–12.30%`；唯一颜色：`9–10` 色（硬边位图调色板）
  - 相邻像素亮度差：非零边平均 `112.0–187.0`；`smooth≤7% = 0.00%`，`strong≥32% = 99.80%–100.00%`（典型硬锯齿/块状边缘）
  - 与旧基线 `device-current-review.png` 差异：`0.00%`（`claude_normal` 完全一致）至 `10.73%`（不同 provider/phase 画面）
- Host（当前 v0.3 源码）：
  - 唯一颜色：`301–395`；`smooth≤7% = 4.75%–8.41%`，`strong≥32% = 64.12%–69.69%`
  - PULSE 回放帧（long_press / swipe_up）非黑占比约 `35.7%`；HUB 回放帧（swipe_down）约 `54.6%`，与主屏显著不同。
- 指标定义见 `analysis.json.metric_notes` 与 `summary.md`。

## 4. 失败 / 跳过项

- 设备 v0.3 场景：`expected-unsupported`（设备仍为 0.1.0；按设计非 fatal 跳过）。
- 其余：无失败、无截图重试失败、无 gateway 残留。

## 5. 证据文件

```
baseline/
  README.md
  run.json / run.log / environment.json / summary.md / analysis.json
  device_claude_{normal,pace,warn80,crit95,over,stale,offline}.png
  device_codex_{normal,pace,warn80,crit95,over,stale,offline}.png
  device_opencode_{normal,pace,warn80,crit95,over,stale,offline}.png   (共 21 张)
  device_matrix.json
  logs/{gateway.log,preflight_status.json,cleanup.json}
  host/{host_results.json,host_sim.log,host_sim_state.json,host_sim_frame.png}
  host/replays/replay_{tap,swipe_right,swipe_left,long_press,swipe_down,swipe_up}{,_state.json,.log,_frame.png}
```

## 6. 后续重跑

```powershell
# v0.3 安装后完整 QA（设备 + host + 分析）
python -X utf8 D:\Mosaico\token_dial\tools\qa_v03.py --device --host --features v03 --tag v03

# 只跑 host（不触碰设备）
python -X utf8 D:\Mosaico\token_dial\tools\qa_v03.py --host --replay all --tag v03-host

# 只分析指定目录的 PNG
python -X utf8 D:\Mosaico\token_dial\tools\qa_v03.py --analyze --out D:\Mosaico\token_dial\evidence\firmware\v0.3\baseline

# 设备网关被其他项目占用时跳过设备（记录原因）
python -X utf8 D:\Mosaico\token_dial\tools\qa_v03.py --device --skip-device --host --tag baseline-skip
```
