# v0.9 真机 QA（Refined Display + Control Settings + Remote RPC + LIVE）

> 状态：**真机已完成 `qa_v09.py --device --tag final`（2026-12-22，61/61 checks, ok=True）**；结果见 `final/` 与 §7。
> 脚本由 V9-QA 子代理编写并完成离线自检/模拟（未运行真机）；主代理整合、构建、安装 0.9.0 后运行真机并回填。

## 1. 脚本与用法（`tools/qa_v09.py`）

离线自检（无设备/网络/build；Python 3.10+）：

```powershell
cd D:\Mosaico\token_dial
python -X pycache_prefix=C:\Windows\Temp\opencode\qa_v09_pycache -m py_compile tools\qa_v09.py
python tools\qa_v09.py --self-test
python tools\qa_v09.py --help
```

真机 QA（默认即 device 模式；`--device` 可省略/保留）：

```powershell
# 先停常驻 push_service / 确认项目 Gateway 空闲（占用时脚本只 skipped-busy，不会抢占）
cd D:\Mosaico\token_dial
python tools\qa_v09.py --device --tag final
# 默认输出：evidence/firmware/v0.9/final/
```

常用参数：

- `--self-test`：离线逻辑自检后退出。
- `--device --tag final`：真机模式；默认输出 `evidence/firmware/v0.9/<tag>/`。
- `--out DIR`：显式输出目录（覆盖 `--tag` 默认路径）。
- `--device-id`（默认 `q3.DEFAULT_DEVICE_ID`）、`--workspace`（默认 `D:\Mosaico\agent_vane_ws`）、
  `--project`（默认 `projects/token_dial`）、`--iris-python`、`--iris-script`。
- `--interval`（默认 4s，要求 `0<interval<15`）、`--max-ticks`（默认 14）、
  `--live-gap-min`（默认 16.2s）、`--expiry-wait`（默认 16.5s）、`--service-timeout`（默认 30s）。
- 运行细节：`--gateway-timeout 45`、`--device-timeout 30`、`--cleanup-wait 42`、
  `--rpc-timeout 15`、`--action-wait 0.6`。
- `--force`：版本门 `<0.9` 时仍继续（仅调试用，`version_gate_0_9` 记为 pass 但 detail 标 `forced=true`）。

脚本不 restart、不刷机、不串口、不操作 Desk；只停自己启动的 `push_service` PID 树与自己的
`GatewaySession`（复用 `qa_v08`/`qa_v03` 的清理逻辑）。

## 2. 覆盖流程（版本门 `app_version >= 0.9`）

1. **初始 MAIN DEMO CLAUDE NORMAL lens0**
   - 复用 `qa_v08` 探针：环 65.7（=left 64 + cap 偏移 1.7 ±2.6）、无 chevron、topbar demo、
     provider CLAUDE 宽 `>=115`、周条 5±1、安全区；新增 v0.9 检查：SIGNAL 帽色主导、
     lens 指示器 3 点且 active index=0 / class=signal。
2. **设置界面新布局/直接控件（截图 + pixel probes）**
   - swipe down → HUB（chevron/无 tab/安全区/非黑比例）。
   - tap DISPLAY tile `(128,159)` → `settings_display_6rows.png`：chevron/safety；逐行 rect
     ink + y=112..430 行带扫描（6 行全有 ink，band 数 `>=5`，即 `>4` 行）。
   - tap DISPLAY row1 中心 `(240,190)` 切换 Large type → `RPC GET 0x2001/3`（含重试）确认
     `large_type: 0→1` 且其余字段不变；再 tap 回 0，GET 确认恢复。
   - tap DISPLAY row4 Accent 控件右侧 `(400,352)`（`hit_adjust` x>=300 → +1）→ GET 确认
     `accent_theme: 0→1 (CYAN)`；`settings_display_accent_cyan.png`（内容区 cyan 像素
     `>=40` 且不少于 signal）；返回 HUB（截图）→ 返回 MAIN `main_accent_cyan.png`
     （cyan 环帽主导、3 点 active0 class=cyan、环 65.7、demo、安全区）。
   - RPC SET（保留当前其余字段，仅 `accent_theme=0`）恢复 SIGNAL → GET 确认。
   - MAIN swipe down → HUB（截图）→ tap SYSTEM tile（tile 05，`(128,371)`）→
     `settings_system_5rows.png`：5 行 rect ink 全有 + 行带 `>=4`；chevron/safety。
   - tap SYSTEM row4 About `(240,395)` → `about_v09.png`（chevron/safety/topbar demo；
     记录 `about_geometry` 指标，版本字样只存图不断言 OCR）。
   - back `(40,53)` 三次：`settings_system_back.png`（SYSTEM 5 行仍在）→
     `hub_v09_after_system_back.png`（HUB）→ `main_v09_after_settings.png`
     （MAIN 环 65.7、SIGNAL、3 点 active0）。
3. **RPC 远程配置/控制（官方 `mosaico.py iris rpc 0x2001 <m> --payload-hex ... --json`）**
   - GET prefs(`m=3`)：24B AVC1 严格校验（magic/version/reserved/布尔<=1/范围）且与默认
     prefs 完全一致（`accent=0, show_30d=1, default_lens=0, lang=0, large_type=0...`）。
   - SET(`m=2`) `accent=2 AMBER, show_30d=0, default_lens=1` 其余默认 → 响应 `0x00`；
     GET 确认；`main_rpc_amber_no30d.png`：amber 帽色主导、仅 2 个 lens 点（active 颜色/
     class 与 ring 对应）、demo/安全区。
   - MAIN 横滑 3 次：记录 ring 序列（首 3 次只允许 5H/WK，不出现 30D/72.7；5H 与 WK 均须
     出现），随后最多再滑 3 次回到 5H；逐步检查 2 点 + amber 帽色；记录首个/全部 ring 序列。
   - 非法 SET：`brightness=5`、`accent_theme=9`（unchecked 24B 请求）→ 均响应 `0x01`；
     每次 GET 确认 prefs 未被修改。
   - SET(`m=2`) `show_30d=1` 保持 `accent=2, default_lens=1` 其余默认 → `0x00` + GET 确认。
   - ACTION(`m=4`)：
     - set lens 1（`01 01 00 00`）→ `0x00` → `main_remote_wk.png`：环 ≈42.7±2.6
       （left 41 + 1.7）、3 点 active1 amber、amber 帽色；
     - set lens 2（`01 02 00 00`）→ `0x00` → `main_remote_30d.png`：环 ≈72.7±2.6
       （left 71 + 1.7）、3 点 active2 amber；
     - detail tab=1（`03 01 00 00`）→ `0x00` → `remote_detail_ledger.png`：chevron、安全区、
       **accent-aware** `selected_tab_accent == 1`（amber 选中 tab；legacy green `selected_tab`
       仅记录，不用于 accent!=0 的判定）；
     - hub（`04 00 00 00`）→ `remote_hub.png`：chevron、HUB 非黑比例、amber 内容像素 `>=20`；
     - main（`02 00 00 00`）→ `main_remote_after_hub.png`：返回 MAIN 保持 lens2/30D 环 72.7
       + 3 点 active2 amber；
     - 非法 ACTION 9（`09 00 00 00`）→ `0x01`。
   - SET 恢复默认（accent=0, show_30d=1, default_lens=0, 其余默认）→ `0x00` + GET 确认等于
     默认；ACTION main + set lens 0 → `main_restored_default.png`（环 65.7、SIGNAL、
     3 点 active0、demo/安全区）。
4. **真实 OpenCode LIVE 冒烟（复用 `qa_v08.PushRunner`，独立 `service_out/` 与 `service_state.json`）**
   - 启动 `--source opencode --interval 4 --max-ticks 14`；**首 tick 成功**后读取
     `snapshot_opencode.json`，校验 provenance（`provider=opencode`、`source=official`、
     `raw_source=opencode_go.usage`、非 sample/demo），复制到 `snapshots/snapshot_opencode_t0.json`。
   - `live_main_v09.png`：topbar live、无 chevron、OPENCODE provider 宽 130..150、ring 匹配
     snapshot 5H `hero_left`（`left+1.5 ±3.2`，候选 t0/当前快照）、lens 点数（有 extra=3/
     无 extra=2）与 active0 signal、安全区。
   - 横滑 WK → `live_main_wk_v09.png` 匹配 `week_left`，active1；若 snapshot 有
     `extra_left`，再横滑 30D → `live_main_30d_v09.png` 匹配 `extra_left`，active2；再横滑
     回 5H → `live_main_lens0_back.png`（无 extra 时 2 档循环）。
   - 从 t0 计时等待 `>live_gap_min+0.8s`（默认 >17s）：检查仍 live、`service.poll() is None`、
     成功心跳 `>=2`、snapshot `observed_at/sequence` 刷新；`live_main_t1.png` 匹配 hero +
     OPENCODE 宽 + active0。复制 `snapshots/snapshot_opencode_t1.json`。
   - 只停自己的 `push_service`；等待 `expiry_wait`（默认 16.5s，另最多 6s peek 轮询）→
     `after_stop_demo.png`（demo、环 65.7、SIGNAL 帽色、3 点 active0、安全区）；
     `final_main_demo.png`（DEMO/CLAUDE/64/周条/安全区）；`device_info_final` 检查
     `boot_id` 不变且 `crash_count==0`。
5. **清理**：`perform_cleanup` 先停自己的 runner，再 `GatewaySession.cleanup`（只停自己的
   client/gateway，必要时 release/reconcile 自己设备）；`cleanup_clean_gateway_and_service`
   作为正式 check 写入结果。

## 3. 输出证据（真机运行后应出现于 `evidence/firmware/v0.9/final/`）

- `device_matrix.json`：顶层含 `tool/version/status/started_at/out/screenshots/gestures/checks/
  rpc_calls/rpc/live/failures/warnings/preflight/gateway_url/device_id/device_info/
  device_info_final/cleanup/finished_at/failed_checks/ok`；每张截图条目含基础 qa_v08 指标
  + `cap_accent/cap_accent_dominant/content_accent/lens_dots/tab_accent_totals/
  selected_tab_accent(_class)`；设置截图另含 `row_probe`。
- `summary.md`：checks 表、RPC 摘要 + 调用表、Live 摘要、截图表、failures。
- `run.log`、`environment.json`；`logs/cleanup.json`、`logs/push_service.log`。
- `snapshots/snapshot_opencode_t0.json`、`snapshots/snapshot_opencode_t1.json`。
- 截图（真机 480×480，均检查安全区）：
  - 主屏：`main_demo_v09_initial.png`、`main_accent_cyan.png`、`main_v09_after_settings.png`、
    `main_rpc_amber_no30d.png`、`main_no30d_swipe1..N.png`、`main_remote_wk.png`、
    `main_remote_30d.png`、`main_remote_after_hub.png`、`main_restored_default.png`、
    `live_main_v09.png`、`live_main_wk_v09.png`、`live_main_30d_v09.png`（若有 extra）、
    `live_main_lens0_back.png`、`live_main_t1.png`、`after_stop_demo.png`、`final_main_demo.png`。
  - 设置/子页/详情：`hub_v09_demo.png`、`settings_display_6rows.png`、
    `settings_display_accent_cyan.png`、`hub_v09_from_display.png`、`hub_v09_before_system.png`、
    `settings_system_5rows.png`、`about_v09.png`、`settings_system_back.png`、
    `hub_v09_after_system_back.png`、`remote_detail_ledger.png`、`remote_hub.png`。
- 预期 checks 约 61 条（真机 LIVE 若无 extra 窗口则少 1 条 `live_lens_30d_v09_matches_extra`，
  为 60 条；不含隐藏额外项）。设备流程离线 mock 验证 61/61（见 §6）。

## 4. Failure / blocked 语义

| 状态 | 触发 | 输出/退出 |
| --- | --- | --- |
| `completed` | 所有 checks 通过、无 failures、cleanup clean；`ok=true` | 退出码 0 |
| `failed` | 任一 check FAIL、设备流程异常、或 cleanup check 失败 | `ok=false`，退出码 1；详见 `failed_checks`/`failures`/`summary.md` |
| `blocked` | LIVE 自己的 `push_service` 启动失败、`--service-timeout` 内无成功 tick（真实凭证/采集失败）、或成功 tick 后 snapshot 文件不可读 | `live.blocked=true`、`live.errors` 记录原因；`ok=false`，退出码 1；**绝不伪造 PASS** |
| `skipped-busy` | 项目 Gateway 已运行，或设备未被本项目取得 | `reason` 记录；不抢占/不停别人的 Gateway；`ok=false`，退出码 1 |
| `expected-unsupported` | `app_version < 0.9` 且未加 `--force` | `ok=false`，退出码 1 |

- 无论哪种状态，`finally` 都会执行清理并写入 `device_matrix.json`/`cleanup.json`/
  `cleanup_clean_gateway_and_service` check；cleanup 只针对本次启动的对象。
- `--force` 只绕过版本门继续跑；不会把后续真实失败变成 PASS。
- README 中的真机结果尚待主代理运行后回填；在此之前没有任何真机 PASS 声明。

## 5. 依赖与契约假设（需与 CORE/SETTINGS/DISPLAY 落盘一致）

- **RPC 协议（CORE `av_remote.c/h`）**：service `0x2001`，method 2=SET_PREFS、
  3=GET_PREFS、4=ACTION（与 live method1 并存）；CLI 调用
  `python mosaico.py iris rpc 0x2001 <method> --payload-hex <hex> --project projects/token_dial --device-id <id> --json`，
  cwd=workspace，解析 `response.payload_base64`（兼容 `response.bytes` 列表/字符串与
  `response.payload_hex`），错误写入 `rpc_calls[].error`。
- **AVC1 24B**：`0..3 "AVC1"`, `4 version=1`, `5 reserved=0`, `6 lang(0/1)`, `7 large_type`,
  `8 reduce_motion`, `9 aod_enabled`, `10 brightness(20..100)`, `11 sound_on`,
  `12 sound_volume(20..100)`, `13 sound_tone`, `14 adaptive_chime`, `15 haptics_on`,
  `16 haptics_strength`, `17 dnd`, `18 face_dnd`, `19 accent_theme(0..4)`,
  `20 show_30d`, `21 default_lens(0..2)`, `22..23 reserved=0`。
- **ACTION 4B**：`[action, arg, 0, 0]`；1=set lens(0/1/2)，2=main(0)，3=detail tab(0/1/2)，
  4=hub(0)，5=about(0)；method 2/4 响应 1B `0x00` 接受 / `0x01` 拒绝；非法（含 brightness=5、
  accent=9、action=9）不得改状态。
- **默认 prefs**：`lang=0, large_type=0, reduce_motion=0, aod_enabled=0, brightness=60,
  sound_on=0, sound_volume=35, sound_tone=0, adaptive_chime=0, haptics_on=1,
  haptics_strength=1, dnd=1, face_dnd=1, accent_theme=0, show_30d=1, default_lens=0`。
  脚本在 RPC 段硬断言初始 GET 等于该默认集，结尾 SET 恢复该默认集；若 NVS 中遗留非默认
  偏好，需先恢复或在主代理运行前确认（v0.8 QA 结束为默认）。`default_lens` 仅在
  boot/reset 应用，SET 不会立刻切 lens（脚本 swipe 段已兼容“SET 后仍在 5H”或“切到 WK”
  两种起始）。
- **固定布局坐标**：
  - DISPLAY 6 行：y0=112,h=48,gap=6，rect y=112/166/220/274/328/382，中心 y=136/190/244/
    298/352/406；row1 toggle tap `(240,190)`；row4 Accent 右侧 `(400,352)`。
  - SYSTEM 5 行：y0=120,h=54,gap=8，rect y=120/182/244/306/368，中心 y=147/209/271/333/395；
    About row4 tap `(240,395)`。
  - HUB：2×3 行优先 `(28/236, 110/216/322)`、200×98 gap 8；DISPLAY tile `(128,159)`；
    **SYSTEM tile 05**：按 `hs_hub_tile_rect`（col=row%2, grid_row=row/2，`AV_SUB_SYSTEM=4`）
    与 POLISH_V0.9 “SYSTEM tile(4)” 为 `(128,371)`；`(336,371)` 是 tile 06 PAIR。
    **注意：任务文字中的 “SYSTEM tile (336,371)” 与契约/固件布局不一致，脚本取 `(128,371)`；
    若 SETTINGS 实际改了磁贴顺序需同步改 `HUB_TILE_SYSTEM`。**
- **颜色/像素探针**：SIGNAL `(199,255,58)`、CYAN `(77,232,255)`、AMBER `(255,196,0)`、
  VIOLET `(176,140,255)`、CORAL `(255,110,100)`。环帽 zone：以 `(239.5,230)` 为心、
  `r=130..176` 且 `y=72..412`（排除 topbar DEMO/SYNC cyan、内圈文字/点），要求目标 accent
  像素 `>=60` 且为最大类。lens 点：`y=128..138, x=215..265`，3 点时中心 x≈232/240/248，
  2 点时 x≈236/244（pitch 8，r=2）；inactive=tick-minor，active=accent（要求 active 类
  accent 像素 `>=4`），更大范围阈值只判点数。DETAIL tab strip `y=72..106, x=28..452`
  （3 段 28..169/169..311/311..452），按 5 种 accent 类计数，选中 tab 需某 tab 总 accent
  像素 `>=500` 且分类峰值；`selected_tab_accent` 用于 accent!=0（amber）场景。
- **子页行探针**：`row_ink_probe` 在每个合同行 rect 内 `x=32..448` 统计 `max(r,g,b)>44`
  的 ink 像素（`>=80` 视为有内容），并扫描 `y=112..430, x=24..456` 行带（行 ink>=8
  px，间隙合并<=2），要求 DISPLAY 6 行全 inked 且 `band_count>=5`、SYSTEM 5 行全 inked
  且 `band_count>=4`。若 SETTINGS 卡片视觉极大改变（整卡高亮导致行带合并）可能需调阈值；
  逐行 rect ink 仍是主判定。
- **ring 判定**：DEMO 用 `ring_sweep_pct ≈ left + 1.7 ±2.6`（5H 65.7/64、WK 42.7/41、
  30D 72.7/71）；LIVE 用 `left + 1.5 ±3.2`，候选 left 来自 t0 快照与当前快照（避免
  tick 刷新瞬间动画差异）。`show_30d=0` 时无 30D 点且横滑只 5H↔WK。
- **LIVE 外部依赖**：主机有真实 OpenCode 凭证（`bridge/av_bridge/push_service.py`
  原有凭证来源），项目 Gateway 空闲，设备 USB 在线；无需修改 bridge。LIVE 需要
  `interval=4` 且 `max_ticks` 足够覆盖 t0→t1 及多张截图（默认 14）。
- **复用 `qa_v08` helpers**：`qa_v03.GatewaySession/DeviceDriver/Logger/mosaico_json/
  decode_png_rgb`、`qa_v08.PushRunner/decode_frame/ring_matches/lens_ring_matches/
  snapshot_windows/snapshot_provenance/selected_tab/check/DeviceProbe` 等；`import qa_v08`
  会连带 `qa_v07` 的 q5/q6 monkeypatch（与 qa_v08 自身运行一致，可接受）。未修改 qa_v08。

## 6. 本子代理离线验证记录（非真机证据）

- `python -m py_compile tools/qa_v09.py`：通过（pycache 重定向到
  `C:\Windows\Temp\opencode`，不污染仓库）。
- `python tools/qa_v09.py --self-test`：**64/64 通过**（AVC1 pack/parse/validate 全字段与
  边界/非法拒绝、状态字节、ACTION 4B/校验、RPC payload_base64 的 `AA==`/`AQ==`/24B、
  `response.bytes` 兼容、fake CLI 参数/失败/异常/重试、坐标与 hit adj 区、
  accent 调色板/合成帧环帽/点/tab/行带探测、v0.8 fixture 解码、blocked/cleanup/状态/
  CLI 参数与输出目录）。
- `python tools/qa_v09.py --help`：可运行。
- 额外在 `C:\Windows\Temp\opencode` 用临时 fake 设备/RPC/LIVE harness 跑通完整
  `run_device` 流程（非真机、未入库）：61/61 checks PASS；模拟 `push_service` 启动失败时
  状态为 `blocked`、`ok=False`、cleanup 仍执行且不伪造 PASS。真机结果仍以主代理实测为准。

## 7. 真机实测结果（2026-12-22 已回填）

运行：`python tools/qa_v09.py --device --tag final`（在停掉常驻 `push_service`、Gateway idle 后），输出 `evidence/firmware/v0.9/final/`。

- [x] 固件/构建/安装：`app_version=0.9.0`；`build/token_dial-system-update.irisfw` **1,470,533 B** SHA-256 `fd9d8da82899211e70c825146b8ebdeaf80a97b0f24fda234feb3b83c88ff121`；`iris system-update` op `9d5ee8ac-ed1f-4428-8d2b-21d067c7175d`（accepted=true，succeeded）；`ota_0.bin` 2,506,560 B SHA-256 `c5676ebc6c2ac77abc12df1218c30ea7de5180a16227fa04451e3d783e2e03f6`；构建日志 `build/iris-build-v0.9.log`；Host sim 120 帧 PASS `host_render_ms=0.5798 state_hash=069b0478`（`build/host-sim-*`）。
- [x] 设备：`4553502d49524953010030eda0f4609e`；QA 期间 `boot_id=498187941501973576`，QA 前后 `crash_count=0`，`firmware_mode=normal`。随后 WebUI 真实链路验证完再 `iris restart` 新 boot `724652995907585398`、crash 0，NVS v2 GET 默认偏好持久化（`device/prefs_after_restart.json`）。
- [x] 结果：`status=completed`、`ok=True`、**61/61 checks passed**、0 failed；30 张 480×480 截图、20 个 gestures、26 次真实 RPC 调用；cleanup `clean=True`（自有服务与 Gateway 清理完毕）。
- [x] RPC：
  - GET 初始/默认 24B AVC1 = `415643310100000000003c00230000010101010001000000`，与默认 prefs 集一致；
  - SET `accent=2 AMBER, show_30d=0, default_lens=1` → `0x00`，GET 复核；MAIN 实拍 `main_rpc_amber_no30d.png` 琥珀帽/2 个 lens 点；横滑 ring 仅在 65.3/65.7↔42.7（5H/WK）循环，无 30D；
  - 非法 SET `brightness=5`/`accent=9` 与非法 ACTION 9 均返回 `0x01`，随后 GET 状态未变；
  - SET `show_30d=1` 保持 AMBER；ACTION lens1 → `main_remote_wk.png` 环 42.7；ACTION lens2 → `main_remote_30d.png` 环 72.7；ACTION detail tab=1 → `remote_detail_ledger.png`（`selected_tab_accent=1`，accent-aware 通过）；ACTION hub → `remote_hub.png`；ACTION main 保持 lens2；恢复默认 SET + ACTION main/lens0 → `main_restored_default.png`（SIGNAL、65.7、3 点 active0）。
- [x] 设置界面：HUB/DISPLAY 6 行/SYSTEM 5 行/ABOUT 实拍与探针通过；DISPLAY 逐行 rect ink 全有、行带≥5；SYSTEM 逐行 ink 全有、行带≥4；点 Large type row1 → GET `large_type 0→1→0`；点 Accent row4 右侧 → GET `accent_theme 0→1(CYAN)`，子页 `settings_display_accent_cyan.png` 与主屏 `main_accent_cyan.png` cyan 像素达标；SYSTEM About row4 → `about_v09.png`；返回箭头逐级回 MAIN。
- [x] LIVE：自有 `push_service --source opencode --interval 4` 首 tick 4.02s 成功；快照 provenance `provider=opencode/source=official/raw_source=opencode_go.usage/sample=False`，三窗口 `hero_left=65, week_left=33, extra_left=55`；`live_main_v09.png`/`live_main_wk_v09.png`/`live_main_30d_v09.png` 环/帽色/点数/OPENCODE 宽度全部匹配；t0→t1 gap **17.03s**、3 轮心跳、observed `13:08:30Z→13:08:45Z`、sequence `1→3`；停自有服务后 `after_stop_demo.png` 回 DEMO 64%，`final_main_demo.png` 通过。
- [x] 与契约差异/备注：实机 SYSTEM tile 坐标取 `(128,371)`（HUB 行优先，`AV_SUB_SYSTEM=4`），与 `av_hub_screen.c` 一致；无其他契约偏差。`qa_v09.py --self-test` 64/64；输出/日志见 `final/summary.md`、`final/device_matrix.json`、`final/run.log`。
