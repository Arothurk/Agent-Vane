# Token Dial · v0.9「Refined Display + Control Settings + Local Web Console」契约

> 2026-12-22 · 主代理制定 · 5 路并行
> 基线：v0.8.0 已安装（Direct Touch + 5H/WK/30D lens + 2×3 HUB + 3 窗口 PULSE；真实 OpenCode LIVE；`qa_v08` 37/37）。
> 目标：进一步打磨显示内容、重构设置界面（可见控件、直接 ± 操作）、并交付一个**本机 Web 控制台**（连接设备后可远程改偏好/主题/默认窗口/30D 开关、切换设备窗口与页面、看实时快照/服务/截图）。
> 已预置：`av_ui_cjk_strings.txt` 新增 `主题/配色/默认窗口`（题/色/默/认），CJK 字库已重烘（0 missing）。不要删改字表已有内容；若确需新字先告知主代理。

## 核心数据/协议契约（CORE 落盘；所有代理遵守）

### 1) av_ui_state_t 新增字段（av_ui_state.h）
```c
int accent_theme;   /* 0=SIGNAL(199,255,58),1=CYAN(77,232,255),2=AMBER(255,196,0),
                       3=VIOLET(176,140,255),4=CORAL(255,110,100); default 0 */
bool show_30d;      /* default true; false hides/disables 30D lens & PULSE 30D card */
int default_lens;   /* 0=5H,1=WK,2=30D; default 0; applied at boot / reset */
```
- `av_ui_state_init()` 设默认值；reset_session_state 复位（CORE）。
- `av_theme.h` 增加 `static inline Color av_accent_color(int theme)`（0..4 上表；非法回 0）；**仅 UI 选中/强调元素使用 accent**；顶栏 LIVE/DEMO 语义色（signal 绿/sync 青）保持固定，不随主题变。
- `av_game_view_t` 增加 `int age_seconds;`（LIVE 由 `av_live_get_view` 填 `age_ticks/30`；DEMO=0）；av_live.h 结构体/64B 包不变。
- `av_ui_state.c` 设置模型：
  * `av_ui_setting_count`: DISPLAY **6**, SOUND 4, HAPTICS 2, FOCUS 3, SYSTEM **5**, PAIR 2。
  * DISPLAY rows: 0 Brightness(20..100 step10), 1 Large type, 2 Reduce motion, 3 AOD, **4 Accent**(cycles 0..4), **5 30D window**(ON/OFF)。
    - 标签 EN: `Accent` / `30D window`；ZH: `强调色` / `30D 窗口`；值：`SIGNAL/CYAN/AMBER/VIOLET/CORAL`（双语同值）；30D ON/OFF 本地化 开/关。
  * SYSTEM rows: 0 Language, 1 Battery demo, 2 Power mode, **3 Default window**(cycles 0..2: `5H/WK/30D`；ZH label `默认窗口` / EN `Default window`), **4 About**（原 row3 About 移到 row4；值 `TOKEN DIAL v0.9`）。
  * Hub summary：DISPLAY 仍 `BRIGHT xx%`（可加 accent 不必须）；SYSTEM 仍 `EN/中文`。
  * `av_prefs` NVS v2：blob 32B，version=2，fields 16B（原 13 + accent_theme + show_30d + default_lens），reserved 4B zero，CRC 32-bit 覆盖 0..27；`av_prefs_load` 兼容旧 28B/version1（新字段保持默认），save 写 v2。不要擦除 NVS。
  * `av_subpage_hit_row` / `av_subpage_hit_adjust`（SETTINGS 实现）：
    ```c
    int av_subpage_hit_row(int x, int y, av_ui_subpage_t page);    /* row or -1 */
    int av_subpage_hit_adjust(int x, int y, av_ui_subpage_t page); /* -2 none, 0 select-only, +1/-1 adjust */
    ```
    固定布局（与 QA 坐标一致）：行卡 x=28..452（hit x 26..454），按 count：
    - 6 行：y0=112,h=48,gap=6 → rect 112/166/220/274/328/382，中心 136/190/244/298/352/406；
    - 5 行：y0=120,h=54,gap=8 → 120/182/244/306/368，中心 147/209/271/333/395；
    - 4 行：y0=121,h=70,gap=10（保持 v0.8）；3 行：136/h84/g18；2 行：169/h98/g18。
    `hit_adjust` 规则：无行 -2；About/只读（FOCUS row2、PAIR 0/1）0；toggle 行（Large type, Reduce motion, AOD, 30D window, Sound, Adaptive chime, Haptics, DND, Face-down DND）任意 x 命中 → +1；数值/枚举行（Brightness, Volume, Tone, Strength, Language, Battery demo, Power mode, Accent, Default lens）：x>=300 → +1，250<=x<300 → -1，x<250 → 0（仅选中）。控件绘制需与此一致（开关/滑块/步进/值）。

### 2) 新固件远程配置/控制 RPC（`av_remote.c/h` 新建；service 0x2001）
- 复用 app 自有 service `0x2001`，新增 methods：**2=SET_PREFS**, **3=GET_PREFS**, **4=ACTION**（与 live method 1 并存；共 7/8 handlers）。
- **AVC1 配置块 24B**（小端；method 2 请求/响应，method 3 响应）：
```
0..3  "AVC1" (magic)
4     version = 1
5     reserved = 0
6     lang (0/1)
7     large_type (0/1)
8     reduce_motion (0/1)
9     aod_enabled (0/1)
10    brightness (20..100)
11    sound_on (0/1)
12    sound_volume (20..100)
13    sound_tone (0/1)
14    adaptive_chime (0/1)
15    haptics_on (0/1)
16    haptics_strength (0/1)
17    dnd (0/1)
18    face_dnd (0/1)
19    accent_theme (0..4)
20    show_30d (0/1)
21    default_lens (0..2)
22..23 reserved = 0
```
  * 校验：长度精确 24、magic/version/reserved 正确、布尔<=1、范围正确；非法 → method 2 返回 1 字节 `0x01` 拒绝且不修改状态；合法 → 暂存 pending，1 字节 `0x00` 接受；主循环 `av_remote_tick(&ui)` 原子应用、必要时回写 `av_prefs_save`（由 runtime 处理保存/调用）并发布最新配置快照。
  * method 2 响应：1 字节状态（0x00/0x01）。method 3 请求可空，响应：24 字节 AVC1 当前配置（任何时刻读到最近一次发布值；初始由 initialize 发布）。method 3 不受 RPC 任务直接读写 ui；使用临界区/双缓冲。
  * method 4 ACTION 请求 4B：`[0]=action, [1]=arg, [2..3]=0`：
    - action 1 = set lens, arg 0/1/2（若 30D 不可用/show_30d=false 则 clamp/拒绝）
    - action 2 = go MAIN
    - action 3 = go DETAIL, arg 0/1/2 = PULSE/LEDGER/LOG
    - action 4 = go HUB
    - action 5 = go ABOUT
    - 校验 action 1..5、arg 范围；非法返回 `0x01`；合法暂存并由 tick 应用，返回 `0x00` 接受（1B 响应）。
  * `av_remote_tick(av_ui_state_t *ui)` 返回位掩码：bit0 配置变化（runtime 调用 av_prefs_save）、bit1 action 已应用（runtime 导航/lens；内部处理或返回动作码由 CORE 定）、每帧调用成本低；发布 GET 快照。runtime 需要：`av_remote_init/shutdown`、tick；若配置把 show_30d 设 false 且当前 ui.lens==2 → lens=0（若 extra<0 同理）；default_lens 在 initialize（prefs load 后）/reset_session_state/ACTION_RESET 后 apply（clamp 0..2，若 show_30d false 或 extra 不可用则 lens 0/fallback 由主屏防御）；SYSTEM About row 改为 4（handle_tap、about_handle_back、tick 等全部同步），`SYSTEM` 行点击 row4 → ABOUT；`row3` 为 Default window 调整。
  * HOST 编译无 ESP-Iris：av_remote_init/shutdown/tick 安全 no-op/可用 host 测试入口；设备分支注册 3 个 handler（0x2001/2,3,4）；`esp_iris_rpc_register/unregister`（shutdown busy 保留重试语义参考 av_live.c）；`CMakeLists.txt` 增加 av_remote.c；`game.sim.json` 增加 source。`verify_v06_contracts --strict` 不应因新增 RPC/文件失败（如检查 av_live 注册常量别改 av_live.h 现有 service/method 常量）。

### 3) Runtime 交互更新（CORE）
- MAIN 横滑/可用 lens：仅当 `ui.show_30d && view.extra_left_pct>=0` 时包含 30D；否则 5H↔WK。lens 初始 = ui.default_lens（clamp；若 2 不可用回 0）；reset 后 apply default_lens。
- DETAIL 窗口点击：window 2 还需 `ui.show_30d`；DETAIL LOG tab 仍不能触发窗口点击。
- SUBPAGE 点击改用 `av_subpage_hit_adjust`：-2 忽略；0 仅设 sub_row 并返回通用 tap haptic；+1/-1 设 sub_row 后 `adjust_setting(dir)`；SYSTEM row4 → ABOUT；SUBPAGE 任意行仍保留横滑调整（direction 传 dir）与纵滑选行；长按/返回箭头 → HUB。
- ABOUT 返回仍到 SYSTEM sub_row=4。
- 不变：返回热区、MAIN 点表盘→DETAIL、DEMO 顶栏左区 phase 调试、provider 行 provider 调试、haptic、fade。

## 分工与所有权（禁止 git commit/push；禁止刷机/restart/真实设备 RPC/共享 build；临时测试放 C:\Windows\Temp\opencode；不要改 homing/desk_clock/esp-mosaico-claw）

### V9-CORE（数据/协议/runtime）——子代理 1
- 改：`components/app_game/include/app_game.h`、`app_game/app_game.c`、`components/app_game_runtime/av_ui_state.h/.c`、`av_prefs.c/.h`、`av_live.c`、`av_live.h`（仅注释/常量如需）、**新建 `av_remote.c/.h`**、`app_game_runtime.c`、`components/app_game_runtime/CMakeLists.txt`、`game.sim.json`、`components/app_game/tests/test_app_game.c`（如 age_seconds 需断言）、`components/app_game/README.md`（字段）。
- 不碰：`av_theme.h`（SETTINGS 加 accent helper）、`av_main_screen.c`、`av_detail_screen.c`、`av_hub_screen.c`、`av_about_view.c`、bridge/、tools/。
- 自检：host cc 编译 + 临时 stub harness（RPC AVC1 编解码/范围拒绝/GET 快照/ACTION/tick/prefs NVS v2 encode/decode/旧 v1 兼容测试；可把 prefs encode/decode 逻辑在 host 暴露/静态测试或复制到 temp 测试——不要为测试改公共 API 太多）；`verify_v06_contracts --strict --skip-ui-assets` 通过；`RISC-V -fsyntax-only` 尽量；更新 `av_ui_state.c` 版本显示 `TOKEN DIAL v0.9`、About row 4（CORE 改状态文本；版本字符串在 av_ui_state.c 里改 v0.9，ABOUT 视图版本由 SETTINGS 改 v0.9.0）。
- Host 可测 RPC 设计：参考 av_live.c 的 `#if ESP_PLATFORM`/host mirror 结构（`av_remote_rpc_handler(const av_remote_request_t*, uint8_t*, size_t, size_t*)` 或类似），方便主代理/QA 测试。

### V9-SETTINGS（设置界面/控件 + ABOUT）——子代理 2
- 改：`components/app_game_runtime/av_hub_screen.c/.h`、`av_about_view.c`、`av_theme.h`（仅加 `av_accent_color` helper + 注释；不改现有 token 值）。
- SUBPAGE 设置界面重构（按核心契约 fixed layout + hit_adjust）：
  * 支持 2/3/4/5/6 行（新 DISPLAY 6/SYSTEM 5）；现有行标题/值来自 `av_ui_setting_text`；
  * 行卡视觉：渐变卡 + 选中 accent 2px 描边 + 左侧 accent 竖条/柔光/呼吸（reduce_motion 静止）；值区域绘制可见控件：
    - toggle 行：右侧开关胶囊（track 44×24, ON=accent 填充+圆钮右/OFF=track+圆钮左），可保留 ON/OFF 小字；
    - 数值行（亮度/音量）：右侧值 + 细滑条/刻度（20..100）与 `−` / `+` 符号（vector/已烘焙 ASCII `-`/`+` 均可）；tap 控件区调整，绘制与 hit_adjust 契约一致；
    - 枚举行：右侧值胶囊 + 左右 chevron（用矢量或 `<`/`>`/`←`/`→` 已烘焙符号，不用 `‹`）；
    - 只读行（Quiet hours/Pair/System About）：弱化或值样式；
    - 48px 6 行页要保证字号/间距不溢出（label 可用 EN 20-22/CJK 18-20，值 14-16；安全区、对比度 ≥4.5；selected 清晰）；4 行保持 v0.8 的 70px 风格但换成新控件；行卡 x=28..452；hit_adjust 完全按契约（x>=300 +1，250..299 -1，<250 select-only；toggle 任意 x +1）。
  * HUB 磁贴保持 v0.8 2×3 布局；把选中/图标/序号 accent 从 `AV_COL_SIGNAL` 改为 `av_accent_color(ui->accent_theme)`；未选/标题等保持。HUB/SUB 顶栏 LIVE/DEMO 语义色**不改**（仍 signal/sync 固定）；返回箭头/品牌 x=56 保持。
  * hint 更新：HUB/SUB 提示体现直接操作/返回箭头（可用 `TAP: OPEN · SWIPE: SELECT · ←: BACK` / 中文用已有字，注意安全区）；若与 v0.8 微调需保持宽≤安全区。
- ABOUT：版本 `TOKEN DIAL v0.9.0`；手势指南同步新交互（SYSTEM About row4 不写数字；MAIN `TAP: DETAIL · SWIPE: WINDOW · DOWN: HUB` 等保持；可加一行说明设置直接点控件）；主题 accent 用于隐私条/竖条；顶栏 LIVE/DEMO 语义色保持；中文字符仅用字表已有（已含 题/色/默/认）。
- 自检：host cc + stub 渲染 hub/subpage(DISPLAY 6 行/SYSTEM 5 行/其他)/about；用不同 accent(0..4) 渲染确认默认 theme0 与 v0.8 像素一致/其余变化；断言 hit_row/hit_adjust 全行/边界/6 行中心；`verify_ui_assets.py --out temp` 0 ERROR；不共享 build/设备/commit。

### V9-DISPLAY（MAIN + DETAIL 显示内容/主题）——子代理 3
- 改：`components/app_game_runtime/av_main_screen.c`、`av_detail_screen.c`（+ 头文件注释如需）。依赖 CORE 新字段 & SETTINGS 的 `av_accent_color` helper（`av_theme.h` 静态内联；若并行未落盘按契约签名用临时 stub 验证）。
- MAIN：
  * `ui->show_30d==false` 时：有效 lens 回退（lens2→0）；lens 指示器只画 2 点；`provider_text` 后缀随 lens（5H/WK/30D）。
  * accent 应用：环帽点/glow（`style->cap` NORMAL/PACE 等）、lens 指示器 active 点、可能 `%`/胶囊? **默认 NORMAL 主屏 `%`/白胶囊保持 v0.8 样图对齐（bone）**；仅帽点（glow）/active lens dot 使用 `av_accent_color(ui->accent_theme)`；PACE/WARN/CRIT/OVER 原语义色保留（cap 可继续原逻辑还是 accent？主题仅替换原 AV_COL_SIGNAL 位置，不覆盖 caution/critical/over）。顶栏 LIVE/DEMO 语义色不变。
  * 其余 v0.8 布局/RESET 紧凑/OUT —/安全区保持不变。
- DETAIL：
  * PULSE 30D 卡片在 `!ui->show_30d` 时同 extra 缺失一样 disabled（`—`/暗样式/不选中）；5H/WK 正常；hero 仍用 `view->hero_left_pct` 与 `view->eta_minutes`；如果 `ui->lens==2 && !show_30d` 不选中任何/选中5H（按回退 0）；卡片点击仍由 hit-test 返回 index，runtime 已按 show_30d 门控。
  * accent 应用于：tab 选中渐变/文字、窗口卡选中描边+竖条+进度条 accent、LEDGER 进度条/强调、LOG 高亮柱/最差值 accent；原本 AV_COL_SIGNAL 的 UI 强调位置替换为 `av_accent_color(ui->accent_theme)`；LIVE/DEMO 顶栏点保持固定语义色；WARN/CRIT/OVER 状态色仍优先。
  * 内容增强：PULSE 在 provider 行/标题区显示数据新鲜度：`ui->live` 时显示 `LIVE · {view->age_seconds}s`（或 `LIVE · {s}s AGO`；中英共用 `LIVE · {s}s` 即可，避免新中文字符），DEMO 时显示 `DEMO SAMPLE` 或现有 provider/状态信息（不破坏布局）；确保 `view->age_seconds`>=0 clamp。可在 provider 行左侧/右侧显示，但不得与 chip、hero、tab 重叠；安全区；`av_detail_hit_window/tab` rect 保持 v0.8（x=28/172/316 w136 y250..430；tab 28..452 y72..106）。
  * LEDGER/LOG 的 `NOT LIVE` 标识保持；表格/柱图内容可小幅增强（例如每窗口卡 RESET/clock 更清晰）但不破坏已验收安全区/对比度。
- 自检：host cc + stub 渲染 MAIN（lens0/1/2、show30d off、accent 0..4 默认像素与 v0.8 对比）和 DETAIL PULSE（show30d off、live age、accent）、LEDGER/LOG；`verify_ui_assets --out temp` 0 ERROR；不共享 build/设备/commit。

### V9-WEBUI（本机 Web 控制台）——子代理 4
- 新建：`bridge/av_bridge/webui.py`、`bridge/webui/`（建议 `index.html` + 离线 `style.css`/`app.js`，或单文件；无 CDN/外链/外部字体/网络请求）、`bridge/tests/test_webui.py`、`docs/local-console.md`；更新 `bridge/README.md`（新增 §3.8 使用说明/文件树/测试）；不要改其它 bridge 核心（可复用 push_device.pack_snapshot / opencode_live / push_service 常量；新增通用 RPC 辅助在本模块内）。
- CLI：`python -m av_bridge.webui [--port 8765] [--host 127.0.0.1] [--workspace D:\Mosaico\agent_vane_ws] [--project projects/token_dial] [--device-id ID] [--out bridge/out] [--allow-remote] [--no-open]`；默认仅绑定 127.0.0.1（非 loopback 必须 `--allow-remote`，并打印警告）；启动打印 `http://127.0.0.1:PORT`；Ctrl-C 干净退出并停止自己启动的子进程。
- 后端 Python 3.12 标准库（http.server ThreadingHTTPServer 等），官方 CLI 调用一律参数列表、无 shell；路径白名单防遍历；JSON body 上限 16KB；不返回凭据/原始 header/响应体中的敏感内容（open-code snapshots 无凭证）；Cache-Control no-store；默认仅本机。
- API（前端与测试共用；清晰 JSON 错误 `{ok:false,error:code,message}`）：
  * `GET /api/health` → `{ok, version:"0.9", device_id, workspace, project, now}`；
  * `GET /api/snapshot` → 读取 `<out>/snapshot_opencode.json`（或 collect 输出路径；优先 out，其次 `bridge/out`），返回 `{ok, snapshot:{provider,agent_label,state,source,raw_source,master_window_id,observed_at,sequence,windows:[{id,role,label,used_pct,left_pct,resets_at}],pace,ledger?}, age_seconds}`；不返回原始凭证；缺失/损坏返回 `{ok:false,error:"snapshot_missing"}`；
  * `GET /api/device` → 调用官方 `python mosaico.py iris device-status --project ... [--device-id] --json`（超时 15s；不可用返回 `{ok:false,error:"device_unavailable",detail}`）；返回裁剪字段 app_version/boot_id/crash_count/firmware_mode/device_id/online；
  * `GET /api/prefs` → RPC 0x2001 method 3（空 payload）→ 期望 24B AVC1 → 解出全部字段 + accent_theme/show_30d/default_lens（含 `accent_name`）；错误 `{ok:false,error:"rpc_...",detail}`；
  * `POST /api/prefs` body：允许全量或部分字段（lang,large_type,reduce_motion,aod_enabled,brightness,sound_on,sound_volume,sound_tone,adaptive_chime,haptics_on,haptics_strength,dnd,face_dnd,accent_theme,show_30d,default_lens）；先用当前/默认合并、严格校验范围（非法 400），pack AVC1 24B → RPC 0x2001 method 2；响应首字节 0=accepted 1=rejected → `{ok:true,prefs:{...}}` 或 `{ok:false,error:"rpc_rejected"}`；成功后可再 GET 校验或直接返回发送值；
  * `POST /api/remote` body `{action:"lens",lens:0|1|2}` 或 `{action:"screen",screen:"main"|"detail"|"hub"|"about",tab?:0|1|2}` → RPC 0x2001 method 4，payload `[actionCode,arg,0,0]`（1 set lens/lens，2 main，3 detail/tab，4 hub，5 about）→ `{ok:true,accepted:true}` / 错误；
  * `GET /api/service` → `{ok, running, pid, interval, source, managed_by_webui, log_tail:[last ≤40 lines sanitized]}`；外部已有 `bridge/out/push_service.pid` 且进程活着时标 `managed_by_webui:false`；
  * `POST /api/service` body `{action:"start"|"stop", interval?:2..12, source?:"opencode"}`：只管理 WebUI 自己启动的子进程（pid 写 `<out>/webui_push_service.pid`、log `<out>/webui_push_service.log`、state `<out>/.push_sequence.json`、out `<out>`）；若检测到外部常驻服务存活 → 409 `{ok:false,error:"external_service_running"}` 不重复启动；stop 仅停止自己管理的进程（terminate tree）；返回状态；
  * `GET /api/screenshot` → 调用官方 `python mosaico.py iris screenshot <out>/webui_device_screenshot.png --project ... [--device-id] --json`（超时 30s），成功返回 `image/png` 二进制（Content-Type image/png），失败 JSON 503；同时可 `GET /api/screenshot/meta`? 不需要；前端用时间戳刷新；
  * `GET /` 及静态资源：`/`、`/style.css`、`/app.js`（如拆分）仅白名单文件；`/favicon.ico` 204。
- 前端（离线、美观、可直接使用；深色仪器风与设备一致，响应式，桌面优先）：
  * 顶栏：TOKEN DIAL // LOCAL CONSOLE，连接/数据/服务状态 pills（Device online、LIVE snapshot fresh/stale、Service running/external/stopped），accent 主题 CSS 变量随设备当前 prefs accent 或本地选择。
  * 左/中主区：
    1. **实时设备预览**：SVG/CSS 480 比例令牌盘（圆环弧长按当前窗口/剩余%、provider 后缀、剩余%、WK/30D 卡片、OUT/ETA、RESET、主题 accent），可切换预览 5H/WK/30D；显示当前 snapshot 数据随轮询刷新；旁边/下方「设备截图」按钮调用 `/api/screenshot` 显示真实 480 截图（340px 显示亦可），加载中/错误态。
    2. **窗口数据**：5H/WK/30D 三卡（left/used/重置/时钟/进度）；provider/state/source/observed/sequence/age；刷新按钮。
    3. **远程控制**：窗口镜头 5H/WK/30D；页面 Main / Detail (PULSE/LEDGER/LOG) / Hub / About；返回结果显示 accepted/error。
    4. **推送服务**：运行状态/pid；interval 2–12；Start/Stop；最近日志行；说明停止 15s 后设备回 DEMO。
  * 右侧（或下方）**自定义面板**：读取 `/api/prefs` 并填充：开关（Language EN/中文、Large type、Reduce motion、AOD、Sound、Adaptive chime、Haptics、DND、Face-down DND、30D window）、滑块/步进（Brightness 20–100 step10、Volume 20–100 step5）、分段选择（Tone RELAY/SOFT、Haptics strength LIGHT/STANDARD、Accent SIGNAL/CYAN/AMBER/VIOLET/CORAL、Default window 5H/WK/30D）；「Apply」调用 POST /api/prefs（全量或改动字段），「Reload」GET，预设 Focus/Showcase/Night，Reset defaults；显示应用成功/失败/错误码与当前设备值。
  * 底部/侧边活动日志（最近操作与错误，不含敏感信息）。
  * JS 使用原生 fetch，每 4s 轮询 snapshot/service（页面隐藏时可暂停或降频），设置表单不因轮询被覆盖（仅 Apply/Reload 时更新）；无外部依赖、无 eval/innerHTML 注入不可信数据（用 textContent）。
  * 页面无需依赖设备在线即可打开（显示错误状态）；当 RPC/device 失败时优雅提示，不崩溃。
- 测试 `test_webui.py`（stdlib unittest）：
  * AVC1 pack/unpack 与固件布局字段偏移/范围一致；partial defaults；非法值拒绝；
  * 用 fake rpc / fake snapshot / fake device / fake service runner 注入（无需真设备/网络/Gateway）启动 WebUI server（临时/随机端口或直接 handler 调用）：
    - GET / 返回 HTML 含核心标题/控件（不含外链 http(s) CDN）；GET /api/health/snapshot/device/prefs 正常；POST /api/prefs 成功/拒绝/非法 400；POST /api/remote lens/screen 映射 payload hex 正确；GET /api/service、POST start/stop（mock subprocess/runner）与 external_service_running 409；GET /api/screenshot 成功返回 PNG 内容/mock、失败 503；路径遍历/未知路径 404；body 过大 413；错误不泄露 secret 字符串（放一个假 token 在环境中确保未出现在任何响应/日志）。
  * CLI 参数解析/非 loopback 需 --allow-remote（不真正绑定外部）；`--no-open` 不调用浏览器；import 不启动 server。
  * 运行 `cd bridge; python -m unittest discover -s tests` 全部通过（148+新增；不得破坏既有测试；若改 __init__ 保持惰性）。
  * 生成界面截图？如无法真实浏览器截图，至少提供静态 HTML 结构检查；主代理会用浏览器实拍。
- docs/local-console.md：定位（本机控制台，非云端/无需外网资源）、启动命令、先决条件（ESP-Iris Gateway/设备/USB、OpenCode 凭证只留 host）、页面功能说明、API 表、安全边界（仅 127.0.0.1；--allow-remote 警告；不暴露凭证；服务单实例）、故障排查（device_unavailable/rpc_rejected/sequence 0x01/external_service_running/port 占用）、与设备 RPC 0x2001/2/3/4 协议表（AVC1 字段）。
- bridge/README.md §3.8 摘要 + 链接 docs/local-console.md。

### V9-QA（v0.9 真机 QA 脚本）——子代理 5
- 新建 ``tools/qa_v09.py``（可复用 qa_v08.py 的 GatewaySession/DeviceDriver/探针/坐标/服务管理/解析；不改 qa_v08）与 `evidence/firmware/v0.9/README.md`（说明用法/覆盖/证据）。不要运行真机/共享 build/真实 RPC；临时测试放 C:\Windows\Temp\opencode；不要 git commit。
- CLI：`--self-test`；`--device --tag final`（默认输出 `evidence/firmware/v0.9/<tag>/`）；`--device-id/--workspace/--project/--iris-python/--iris-script/--interval/--max-ticks/--live-gap-min/--expiry-wait/--force` 等。
- 设备流程（版本门 >=0.9；全部用官方 mosaico.py/custom 坐标手势；启动前停/检测外部 gateway busy 跳过；清理自己进程/gateway）：
  1. 初始 MAIN DEMO CLAUDE NORMAL lens0 检查（复用 qa_v08 探针/环 65.7/无 chevron/顶栏 demo/安全区）。
  2. 设置界面新布局/控件：
     - swipe down → HUB；tap DISPLAY tile(0) → DISPLAY subpage（6 行）：截图 `settings_display_6rows.png`，校验 chevron/safety，并用像素确认 6 行区域有 ink/行中心（可选简单 probe）；
     - 直接 tap DISPLAY row1 (center y=190, x=240) toggle Large type → 通过 RPC GET prefs 确认 large_type 从 0→1（如果 RPC 可用；否则像素后方主屏字号/布局变化）→ 再 tap 回 0；
     - 直接 tap DISPLAY row4 Accent 控件右侧（x=400,y=352）→ RPC GET 确认 accent_theme 0→1；截图 subpage accent 变化；返回 MAIN 截图 `main_accent_cyan.png`（环帽/指示点颜色变 cyan；确认默认与变化像素差异）；再循环 4 次回到 SIGNAL(0) 或通过 RPC SET 恢复 0；
     - 返回 HUB → SYSTEM tile(4) → SYSTEM subpage（5 行）截图 `settings_system_5rows.png`；tap About row4（x=240,y=395）→ ABOUT 截图 `about_v09.png`（版本 v0.9.0）；back 3 次回 MAIN。
  3. RPC 远程配置/控制（通过官方 `python mosaico.py iris rpc 0x2001 <method> --payload-hex ... --project ... --device-id ... --json`，解析 `response.payload_base64`；自实现 generic rpc helper）：
     - GET 0x2001/3 → 24B AVC1 解析校验 magic/version/字段（与当前 prefs 一致，accent=0/show_30d=1/default_lens=0）；
     - SET 0x2001/2：accent=2(AMBER), show_30d=0, default_lens=1, lang=0, large_type=0, reduce_motion=0, brightness=60, etc；响应首字节 0x00；截 MAIN 图 `main_rpc_amber_no30d.png`：环帽 AMBER 色像素（r>180,g>120,b<80 等）且 lens 指示点只 2 个（通过像素/或 RPC GET 验证 show_30d=0）；横滑 MAIN 循环验证不出现 30D（ring 只 64.7→42.7→65.7 等；确保从 lens1? set lens? Use remote action lens 0 first or swipe）; GET 0x2001/3 反映 accent=2/show_30d=0/default_lens=1；
     - 非法 SET（brightness=5 或 accent=9）→ 首字节 0x01 且 GET 未变；
     - ACTION 0x2001/4：set lens 1 → MAIN 截图 `main_remote_wk.png` 环≈42.7；set lens 2（show_30d=0 时应拒绝/或 clamp 0；记录实际契约行为；为避免歧义：先 SET show_30d=1 accent=2 再 action lens2 → 环≈72.7 截图 `main_remote_30d.png`；action detail tab 1 → DETAIL LEDGER 截图（selected tab1 green/accent）；action hub → HUB 截图；action main → MAIN）；
     - 恢复 SET 默认（SIGNAL=0, show_30d=1, default_lens=0, 其余默认）并 GET 确认；恢复 MAIN。
  4. 真实 OpenCode LIVE 冒烟回归（复用 qa_v08 流程）：启动自己 push_service 真实凭证 `--source opencode --interval 4`（独立 out/state）→ 首 tick 成功 → 截 `live_main_v09.png`（topbar live、OPENCODE 宽 130..150、环匹配 5H snapshot hero）；横滑到 WK/30D 环匹配 snapshot（可选做 30D 一张）；>16s 后截 `live_main_t1.png` 仍 live 且心跳刷新；停服 >15s 截 `after_stop_demo.png` 回 DEMO；恢复 MAIN DEMO。若真实凭证失败 → 明确 blocked/FAIL，不伪造 PASS。
  5. 输出 `device_matrix.json`（checks/screenshots/gestures/rpc 记录/live/gap/cleanup）、`summary.md`、`run.log`、`environment.json`；截图均 480、安全区检查；严格清理自己的 push_service/Gateway（reach 0 failures -> ok）。
- `--self-test`（不碰设备/网络/build）：AVC1 pack/parse/range、RPC response base64 status parsing、QA 坐标与契约表（DISPLAY/SYSTEM centers）、`qa_v08` helper import、mock 流程/失败阻断/清理逻辑（可用 temp fake driver 参考 qa_v08 self-test）；至少 20+ checks；`python -m py_compile` 通过。若 firmware/DISPLAY 尚未落盘导致 imports 缺失，仅用本地逻辑 self-test，真实函数名按契约。
- `evidence/firmware/v0.9/README.md`：用法/覆盖/证据/失败语义；主代理整合后运行 `--device --tag final` 并填真实结果。

## 主代理整合后
- 版本 0.9.0（CMakeLists/sdkconfig；CORE 改 av_ui_state ABOUT 显示 v0.9；SETTINGS 改 ABOUT 视图 v0.9.0）。
- Host sim、Iris 构建、安装到真机；停常驻服务；运行 qa_v09 --device --tag final；验证失败则修复重试。
- 启动 webui 本机服务并用真实浏览器截图（本地页面）保存 `design/polish-v0.9/webui_local_console.png`；验证 /api/snapshot /api/prefs (real device) /api/remote lens / screenshot 等真实链路。
- 更新 docs/polish-v0.9.md、design/polish-v0.9/、evidence/firmware/v0.9/、evidence/release/v0.9-*.json、README/firmware README、复制 firmware snapshot、commit/push GitHub（仅主代理）；重启常驻 push_service 让设备保持 LIVE。
