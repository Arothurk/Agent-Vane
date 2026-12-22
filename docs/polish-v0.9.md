# Token Dial v0.9 · Refined Display + Control Settings + Local Web Console

2026-12-22 · 基线 v0.8.0（Direct Touch + 5H/WK/30D lens + 2×3 HUB + 3 卡 PULSE）· 真机已安装 **0.9.0**

## 1. 背景与批判（对 v0.8 实机体验）

v0.8 解决了“能直接点、三窗口上屏、全屏利用”，用户继续提出三点：

1. **设置页只是可读文本**：SUBPAGE 显示 `ON/OFF`、`60%`、`EN` 等文字，缺少可见的开关/滑条/±/步进控件；用户需要“看到能调什么、点哪里会变”。DISPLAY/SYSTEM 行数固定 4 行，没有主题色、30D 开关、默认窗口。
2. **显示还能更细**：全局只有一种 signal 绿；PULSE 未标注数据新鲜度（LIVE 多久前采集 / DEMO 样例）；无法按偏好隐藏 30D（只用 5H/WK 的用户仍被第三档/第三张卡干扰）；开机/重置不能停在自己常用的窗口。
3. **缺少本机自定义入口**：设备屏幕只有 480×480，改偏好要逐行点；希望有一个**连接后访问的本地页面**，集中查看实时配额、设备画面、远程切窗口/页面、编辑全部偏好，并控制主机常驻推送服务。

## 2. v0.9 设计与实现

### 2.1 设置界面：可见控件 + 主题强调色

- **布局动态化**（与 hit-test 共用同一布局函数 `hs_subpage_layout`）：6 行 `y0=112,h=48,gap=6`（DISPLAY）、5 行 `y0=120,h=54,gap=8`（SYSTEM）、4 行 `y0=121,h=70,gap=10`、3 行 `y0=136,h=84,gap=14`、2 行 `y0=169,h=98,gap=18`；行卡 `x=28..452`。
- **控件**（全部用真实字体/矢量绘制，不用未烘焙字符）：
  - toggle 行：右侧 ON/OFF（开/关）文字 + `44×24` 开关胶囊（ON=accent 填充+右侧圆钮；OFF=暗轨+左侧骨白圆钮）；
  - 数值行（Brightness / Volume）：值 + 刻度进度条 + 左侧 `−` / 右侧 `+` 按钮；
  - 枚举行（Language / Battery demo / Power mode / Accent / Default window / Tone / Haptics strength）：值胶囊 + 左右 chevron 按钮；
  - 只读行（Quiet hours / Pair / System About）：弱化文本。
- **可见控件与 hit-test 对齐**：`av_subpage_hit_adjust(x,y,page)` 返回 `-2` 无行 / `0` 仅选中 / `+1`、`-1` 调整。无行返回 -2；About/只读行返回 0；toggle 行任意 x 命中即 `+1`；数值/枚举行 `x>=300:+1`、`250<=x<300:-1`、`x<250:0`。设置页点击行即选中并调整，保留横滑调整/纵滑选行/返回箭头回 HUB。
- **新设置行**：
  - DISPLAY 6 行：0 Brightness、1 Large type、2 Reduce motion、3 AOD、4 **Accent**（`SIGNAL/CYAN/AMBER/VIOLET/CORAL`，中文“强调色”）、5 **30D window**（`ON/OFF`，中文“30D 窗口”）；
  - SYSTEM 5 行：0 Language、1 Battery demo、2 Power mode、3 **Default window**（`5H/WK/30D`，中文“默认窗口”）、4 **About**（原 row3 移至 row4，显示 `TOKEN DIAL v0.9`，中文可选）。
- **主题映射**（`av_theme.h: av_accent_color(theme)`）：0 SIGNAL `(199,255,58)`、1 CYAN `(77,232,255)`、2 AMBER `(255,196,0)`、3 VIOLET `(176,140,255)`、4 CORAL `(255,110,100)`；非法值回退 0。HUB 选中描边/竖条/序号/图标、SUBPAGE 选中态、ABOUT 隐私卡竖条等 UI 强调使用 accent；**顶栏 LIVE/DEMO 语义点保持固定**（signal/sync），WARN/CRIT/OVER 状态色仍优先。
- **HUB**：保持 v0.8 2×3 磁贴布局/content，仅 UI 强调接 accent；hint 更新为 `TAP: OPEN · SWIPE: SELECT · ←: BACK`（中文 `点击: 打开 · 横滑: 选择 · ←: 返回`）。

### 2.2 偏好模型与 NVS v2

- `av_ui_state_t` 新增 `accent_theme`（0..4，默认 0）、`show_30d`（默认 true）、`default_lens`（0..2，默认 0）。
- `av_prefs.c` 升级为 **NVS v2（32 B）**：`magic "TDL1"(0..3) + version=2(4..7) + 16 B fields(8..23) + reserved 4 B zero(24..27) + CRC32(28..31)`；新字段在 fields 的偏移 21/22/23。`av_prefs_load` 同时识别旧 28 B/v1（13 个旧字段照旧恢复，新字段取默认）；保存一律写 v2；不擦除 NVS。设备从 v0.8 v1 blob 升级首启即验证了兼容路径。

### 2.3 远程配置与控制 RPC（service `0x2001`）

与既有 live 心跳 method 1 并存，新增 3 个 handler（`av_remote.c/h`，设备侧 ESP-Iris 注册/注销，busy 重试；host 侧同逻辑可测）：

- **`0x2001/2 SET_PREFS`**：请求 24 B AVC1，返回 1 B `0x00` 接受 / `0x01` 拒绝（不修改状态）。
- **`0x2001/3 GET_PREFS`**：请求可空，返回 24 B AVC1 当前已发布配置快照。
- **`0x2001/4 ACTION`**：请求 4 B `[action,arg,0,0]`，返回 1 B `0x00/0x01`。action：1=set lens(arg 0/1/2)、2=go MAIN、3=go DETAIL(arg 0/1/2=PULSE/LEDGER/LOG)、4=go HUB、5=go ABOUT。

AVC1 24 B 布局（小端标量）：

```text
0..3  "AVC1"
4     version=1          5 reserved=0
6     lang(0/1)          7 large_type(0/1)       8 reduce_motion(0/1)    9 aod_enabled(0/1)
10    brightness(20..100) 11 sound_on(0/1)       12 sound_volume(20..100) 13 sound_tone(0/1)
14    adaptive_chime(0/1) 15 haptics_on(0/1)     16 haptics_strength(0/1) 17 dnd(0/1)
18    face_dnd(0/1)       19 accent_theme(0..4)  20 show_30d(0/1)         21 default_lens(0..2)
22..23 reserved=0
```

默认配置 AVC1 示例：`415643310100000000003c00230000010101010001000000`。严格校验长度/魔数/版本/保留字节/布尔/范围，非法请求返回 `0x01` 且不改状态；主循环 `av_remote_tick` 原子应用并发布快照，配置变化触发 `av_prefs_save`。默认窗口在 `initialize`（prefs load 后）、`reset_session_state`/RESET 后应用；`show_30d=false` 时 lens 2 回退，MAIN 横滑/卡片只在 5H/WK 之间循环。

### 2.4 显示打磨

- **MAIN**：环帽/柔光（NORMAL、PACE）和 lens 指示器 active 点使用 accent；WARN/CRIT/OVER 原语义色不变；`view->age_seconds` 不用于主屏。
- **DETAIL**：tab 选中渐变/文字、窗口卡选中描边/竖条、进度条、LEDGER 强调等 UI 位置使用 accent；LIVE/DEMO 顶栏点固定语义色；PULSE 在 provider 行右侧新增新鲜度：LIVE 时 `LIVE · Ns`（`view->age_seconds`，clamp 0..9999），DEMO 时 `DEMO SAMPLE`，与 provider/chip 保持间距不重叠；LEDGER/LOG 的 `NOT LIVE` 标识保留；`show_30d=false` 时 PULSE/LEDGER 30D 卡按 disabled（`—`）处理且不可选中。
- **ABOUT**：版本升为 `TOKEN DIAL v0.9.0`，手势指南同步设置页直接调控件；中文只使用 `av_ui_cjk_strings.txt` 既有字（新增 `主题/配色/默认窗口` 所需字并重烘 CJK，0 缺字）。

### 2.5 本机 Web 控制台（`bridge/av_bridge/webui.py` + `bridge/webui/`）

- **定位**：仅本机运行（默认 `127.0.0.1:8765`，非回环必须显式 `--allow-remote` 并打印警告）；Python 3.12 标准库；离线页面，无 CDN/外链/外部字体/`innerHTML`；不读取/返回凭证（日志与错误脱敏），响应 `Cache-Control: no-store`；JSON body ≤16 KiB。
- **页面**：顶部状态 pills（Device online / Data LIVE·age·STALE / Service running/external/stopped）；实时 480 比例 SVG 令牌盘预览（5H/WK/30D 预览切换、accent 主题随 prefs 变化）；`Capture screenshot` 显示真实 480 设备画面；三窗口数据卡（LEFT/USED/RESET/百分比/元数据）；远程控制（lens 5H/WK/30D、Main/Hub/About、Detail PULSE/LEDGER/LOG）；推送服务面板（状态/pid/interval 2–12/Start/Stop/日志尾）；自定义设置表单（全部 16 项 + Focus/Showcase/Night 预设 + Apply/Reload/Reset defaults）；活动日志。
- **API**：`GET /api/health|snapshot|device|prefs|service|screenshot`、`POST /api/prefs`、`POST /api/remote`、`POST /api/service`。官方 `mosaico.py` 调用全部参数列表、无 shell；`/api/service` 只管理 WebUI 自己启动的子进程，检测到外部 `<out>/push_service.pid` 存活时返回 409 不重复启动/不误杀。详细协议与排查见 `docs/local-console.md`、`bridge/README.md` §3.8。

## 3. 验证（真机 0.9.0）

- **构建**：`game build --project projects/token_dial --target iris` PASS，2.40 MiB；`evidence/firmware/v0.9/build/token_dial-system-update.irisfw` **1,470,533 B**，SHA-256 `fd9d8da82899211e70c825146b8ebdeaf80a97b0f24fda234feb3b83c88ff121`；`iris system-update` op `9d5ee8ac-ed1f-4428-8d2b-21d067c7175d`（app `ota_0.bin` 2,506,560 B，SHA-256 `c5676ebc6c2ac77abc12df1218c30ea7de5180a16227fa04451e3d783e2e03f6`）。
- **`qa_v09.py --device --tag final`**：**status=completed / ok=True / 61 checks passed / 0 failed**，30 张 480×480 真机截图、20 个手势、26 次真实 RPC；`evidence/firmware/v0.9/final/`（`device_matrix.json`、`summary.md`、`run.log`、`environment.json`、`snapshots/`）。
  - 设置界面：DISPLAY 6 行/SYSTEM 5 行逐行 ink + 行带探针通过；点 Large type 行 `(240,190)` → GET prefs `large_type 0→1` 再回 0；点 Accent 右侧 `(400,352)` → `accent_theme 0→1(CYAN)`，子页与 MAIN 实拍 cyan 帽/点；SYSTEM About row4 `(240,395)` → ABOUT v0.9；返回箭头逐级回到 MAIN。
  - RPC：GET 默认 24 B AVC1；SET AMBER + `show_30d=0` + `default_lens=1` 接受并 GET 复核；MAIN 实拍琥珀帽+2 个 lens 点；横滑 4 次 ring 序列只在 65.3/65.7↔42.7 之间（不出现 30D）；非法 SET（brightness=5、accent=9）与非法 ACTION 均 `0x01` 且 GET 状态未变；ACTION lens1/lens2 环 `42.7` / `72.7`（±2.6）；ACTION detail tab=1 实拍 LEDGER 选中 tab1 accent-aware；ACTION hub/main 实拍；GET 恢复默认等于默认集，设备最终 DEMO/CLAUDE/NORMAL/5H/SIGNAL。
  - 真实 OpenCode LIVE：自有 `push_service --source opencode --interval 4` 首 tick 4.02s 成功；快照 provenance `provider=opencode / source=official / raw_source=opencode_go.usage / sample=False`，三窗口 `hero_left=65 / week_left=33 / extra_left=55`；`live_main_v09.png`、`live_main_wk_v09.png`、`live_main_30d_v09.png` 分别匹配 5H/WK/30D，顶栏 `● LIVE`、OPENCODE 宽度/环长/安全区通过；t0→t1 间隔 **17.03s**，3 轮心跳，observed `13:08:30Z→13:08:45Z`，sequence `1→3`；停自有服务并超过 `expiry_wait` 后 `after_stop_demo.png` 回 DEMO 64%、`final_main_demo.png` 通过；cleanup `clean=True` 无残留 Gateway/服务。
- **本机 WebUI 真实链路**（端口 8791，因本机 8765 已被其它本地页面占用；默认仍 8765）：
  - `GET /api/health|device|prefs|snapshot|service` 正常（device `0.9.0`、`boot_id=498187941501973576`、`crash_count=0`、online true；GET prefs 24 B 解码与默认一致）；
  - `POST /api/prefs` 非法 accent=9 → 400 `invalid_prefs`；合法 CYAN + `show_30d=false` + `default_lens=1` → 接受、GET 复核；`/api/remote` lens1 + `/api/screenshot` 返回真实 PNG（`device/webui_cyan_no30d.png` 确认 cyan 帽、2 个 lens 点、lens1 WK 41%）；`/api/remote` detail tab2 LOG + 截图 `device/webui_detail_log.png` 确认 cyan 选中 LOG；恢复默认通过；
  - `/api/service` 启动自己的 `push_service`（pid 47892，interval 4，opencode），`/api/snapshot` age≤9s、三窗口实时；真实 Chrome 浏览器（1440 宽）打开页面、点击 `Capture screenshot` 显示真实 480 截图、在表单选择 AMBER 并 Apply（状态显示 “Applied — device accepted accent AMBER.” / “Preferences applied (device status 0x00).”），实拍整页 `design/polish-v0.9/webui_local_console.png`（LIVE/ONLINE/RUNNING、amber 主题、实时快照与真实设备截图）；
  - 页面点击 Reset Defaults + Apply 后 GET prefs 回到默认 SIGNAL/30D ON/default 5H；`/api/service stop` 停止自有服务。
- **重启后 NVS v2 持久化**：`iris restart --device-id ...` 成功，`boot_id 498187941501973576 → 724652995907585398`，`app_version=0.9.0`、`crash_count=0`；重启后 GET prefs 返回 `415643310100000000003c00230000010101010001000000`（默认 16 字段），见 `evidence/firmware/v0.9/device/prefs_after_restart.json`。
- **静态/主机回归**：Host 仿真 120 帧 PASS（`host_render_ms=0.5798`、`state_hash=069b0478`，`evidence/firmware/v0.9/build/host-sim-*`）；`verify_firmware.py` 9/9 PASS；`verify_ui_assets.py` 0 ERROR（5 条既有 WARN，settings_ok=True）；`verify_v06_contracts.py --strict` exit 0；`qa_v09.py --self-test` 64/64；bridge **220 tests OK**（含 WebUI 72 项）；CORE/SETTINGS/DISPLAY 子代理 host 自检与 RISC-V 语法检查全通过。
- **真机常驻**：已重新用 `bridge/out/start_push_service.ps1` 启动常驻服务（pid 36444）；`push_service.log` 持续 `sent=ok`；`evidence/firmware/v0.9/device/live_now.png` 为重启后真实 `● LIVE` 主屏（boot `724652995907585398`，OPENCODE 5H 65% / WK 32% / LIVE）。

## 4. 剩余边界

- 真实联网只到 OpenCode 官方 usage；`OUT —` 在无可信 ETA/非 5H 窗口保持；`age_seconds` 来自设备收到 LIVE 包后的本地秒数，不是云端采集延迟。
- accent 只改 UI 强调（环帽/指示点/选中态/进度条等）；LIVE/DEMO 顶栏语义色、WARN/CRIT/OVER 状态色、AI 胶囊、隐私条等保持设计语义；AI 胶囊仍为视觉元素（GPIO7 未接）。
- `default_lens` 仅在 boot/reset 应用；RPC 远程动作用 ACTION（不会替用户改偏好）。
- 本机 WebUI 无认证，默认只绑定回环；`--allow-remote` 需用户明确承担风险；服务管理只对自己启动的子进程负责，不接管/不杀外部常驻服务。
- NVS v2 不擦除 NVS；旧 v1 blob 能读，首次保存后升为 v2；不兼容更旧损坏 blob（安全忽略保持默认）。
- BQ27220/CO5300 亮度/ES8311 音频/触觉/IMU 物理验收、30D 小时精度等 Wave 0 边界同 v0.8；未改 `homing/`、`desk_clock/`、`esp-mosaico-claw/`。
