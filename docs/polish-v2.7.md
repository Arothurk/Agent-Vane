# Token Dial v2.7 · 交互/性能/设计打磨

基线：v2.6（`09a1dc8`，ZERO SWEEP 启动动画 + NIGHT DIAL 软件待机；设备 app `2.6.0`；v2.7 开发前 HEAD 为 `75ed2dd` bridge 修复）。
目标：在不改 NVS 布局/协议、不新增外部依赖/素材/字体、不改真实数据诚实规则与硬件边界的前提下，
修复 v2.6 审计发现的高影响交互与性能缺陷，并完成一轮高性价比视觉打磨与发布前准备。

## 1. 交互与动画（来自 interaction-animation-audit）

### 1.1 P0 弧扫状态泄漏修复（S1）
- 根因：`av_main_screen.c` 的静态 `s_anim.animating` 只在 MAIN 绘制时推进；MAIN 弧扫 8 tick 内切到 DETAIL/HUB/SUBPAGE 后永远保持 true，导致其他页面持续 30 Hz 全矢量重绘并禁用页缓存。
- 修复：
  - 新增 `av_main_screen_animating_at(tick)`（`elapsed < MS_ARC_STEPS` 有界）与 `av_main_screen_anim_finish_if_due(tick)`；8 tick 结束在 `update()` 标记 `render_dirty`，下一帧以精确目标值绘制并刷新缓存。
  - runtime `full_rate` 与 `page_cache_try_blit_normal()` 仅在 `screen == AV_UI_MAIN` 时考虑 MAIN 动画。
  - 弧扫期间不把中间帧写入静态页缓存；结束后最终帧刷新缓存。
- Host 验证：`stuck_anim` 场景 60 tick 内提交帧从 60 降到 **20**（正常 idle 10 Hz）；`stuck_control` 20；DETAIL/HUB 空闲恢复缓存节奏。

### 1.2 页缓存静态/动态分层（S2）
- 根因：缓存快照冻结 topbar LIVE 点和主弧端帽呼吸，MAIN/DETAIL 的 2 s smoothstep 呼吸退化为约 1 Hz 方波与旧快照回闪。
- 修复：
  - `av_main_screen_draw_ui_layer_base()` 移除动态 LIVE 点（仅 live 且非 stale）与整组主环 cap/glow；`av_main_screen_draw_live_overlay()` 每帧只重绘 LIVE 点与端帽（含呼吸/扫针 flare）。
  - `av_detail_draw_layer_base()` / `av_detail_draw_live_overlay()` 对 DETAIL topbar LIVE 点做同样拆分。
  - 缓存底图只保存静态目标帧；缓存命中、双页拖拽合成（含横向偏移裁切）、矢量底图后分别叠加动态层；所有矢量回退路径仍绘制完整页面。
  - 扫针期间缓存拒绝命中且禁止刷新中间帧；完成后刷新最终静态底图。
- Host 验证：MAIN/DETAIL 150 tick 采样各有 **12 个不同亮度值、50/51 次可见变化**（v2.6 为 4 值/7 次）；`verify_v27` 17/17 PASS。

### 1.3 手势状态机重写（S3）
- 常量：`TAP_SLOP_PX 24→16`，`DRAG_PREVIEW_MIN_PX=10` 保留，移除 `TAP_MAX_TICKS=15` 时间上限，对角判定改为主轴主导（`adx>=ady` / `ady>adx`），消除约 10° 无操作带。
- 规则：
  - 新增 `preview_started`：一旦进入 MAIN/DETAIL 水平拖动预览，松手永不回退为 tap；拖动中长按被抑制。
  - tap 命中使用 **按下坐标**（press_x/press_y），不再使用松手坐标；子页 +/- 调整区在 x=297..302 增加 6 px 中性带。
  - 0.5–0.6 s 静止长按不再丢点击（N=1..17 均为 tap，N>=18 触发长按）；长按/预览/返回不再互相打架。
- Host 验证：N=16/17 松手进入子页（旧为无响应死区）；dx=10/18/24 预览不触发 tap/长按；从 `-` 滑到 `+` 与直接按 `-` 结果一致；x=298/302 中性带不改变亮度。

### 1.4 滑动 settle 速度感知曲线（S4）
- 固定 5 tick 三次 ease-out 改为：
  - 回弹（未过 48 px 阈值）：固定 **4 tick smoothstep**。
  - 提交（过阈值）：距离自适应 **4–7 tick**（`3 + ceil(dist/80)` 钳制 4..7）三次 Hermite；以最后移动的 px/tick 速度（静止 >3 tick 则丢弃）归一化初始斜率 m0≤1.5；首帧位移从旧 210 px（-48→-480）降到约 24–53 px。
- 保留 release+7 帧内稳定的既有手势回放契约；所有曲线为整数 Q16 定点，Host/设备一致。
- 纯模型测试：`verify_firmware.py` 新增 motion contract（`av_motion_swipe_progress_q16` / `av_motion_veil_alpha`）。
- Host 验证：dx=-47 回弹 4 tick 后回到基准；dx=-48 提交 6 tick 稳定且非基准；`swipe_settle` 场景通过。

### 1.5 转场 / 启动淡出统一（S5）
- 转场淡出从 6 tick / alpha150 改为 **4 tick / alpha100**，与 boot handoff（4 tick/alpha100）和 boot skip（2 tick/alpha72）共用 `av_motion_veil_alpha()`；alpha<12 直接不绘制，消除 RGB565 末尾 1–2 LSB 亮度回跳。
- Host 验证：MAIN→DETAIL 首帧亮度占比由 0.332 提升到 **0.537**；淡出序列 `100 → 42 → 13 → (cutoff)`，无尾帧回跳；`translate fade` 与 boot 既有帧序列保持 PASS。

### 1.6 待机唤醒一致性（S6）
- 任意 SLEEP（自动 / 面朝下 / 手动预览）在**触摸按下**当 tick 唤醒并吞掉本次输入；AOD/DIM 手动预览保留 SYSTEM 电源行语义。
- 唤醒 ACTIVE 加 2 tick/alpha72 微淡入（`reduce_motion` 硬切，无声音/触觉/NVS 写）；待机内仍零常驻动画、SLEEP 后 0 帧。
- Host 验证：手动 SLEEP 触摸 press 当帧 `drew=1 power=0 screen=3 pointer_down=0`（旧为按下无画面、松手才醒）；AI 键仍 3 tick 唤醒且不录音。

### 1.7 长按触觉区分（S7 子集）
- 长按触发由 60%/40 ms 改为 **72%/70 ms**（`HAPTIC_LONG_PCT/MS`），与短 tap 区分；其余触觉/声音/DND 门控不变。

## 2. 性能（来自 performance-audit）

- **P0-1**：弧扫状态泄漏修复（见 §1.1）；同时将 boot/standby 帧从 5 s ACTIVE normal 性能窗口剥离。
- **P0-2 主屏呼吸质量**：见 §1.2，缓存帧叠加动态层，恢复 MAIN/DETAIL 统一 10 Hz smoothstep 呼吸且不增加全屏矢量开销。
- **真机计时补齐**：
  - boot 每帧计时累计并在 handoff 输出 `av_boot: perf frames=.. avg_us=.. max_us=..`；
  - standby 每次提交输出 `av_standby: frame mode=.. tick=.. us=..`；
  - 两者使用独立累加器，不再污染 `av_perf normal` 统计。
- 未在 v2.7 完成（记录为后续 v2.8 候选，见各审计报告）：重置倒计时秒边界局部脏矩形更新、HUB/SUBPAGE/ABOUT/AGENTS 页面缓存扩展、弧扫局部圆环重绘、dashed/hatch 原语优化、prewarm 降峰、亮度 0x51 异步化。v2.7 目标是先修复确定 bug 与主视觉/交互手感，再以真机 `av_perf` 数据驱动下一轮。

## 3. 设计打磨（来自 design-audit）

已实施（高影响、低风险、保持现有 token/几何契约）：
1. **MAIN lens 指示器**：pitch 8→10，激活段放大为 **9×5 px** 圆角胶囊，未激活点改为 4 px ASH（alpha 200）；仍落入 `qa_v09.lens_dots_probe` 3 点扫描与 active 分类。
2. **MAIN 状态 chip 去按钮化**：NORMAL/PACE/STALE/UNPAIRED 改为填充式 surface/carbon chip（不再用亮描边，保留 WARN/CRIT/OVER 的语义填充）。
3. **MAIN AI 胶囊**：视觉尺寸 36×22 → **48×24 @ (34,432)**，文字 12→13 px；仍在 `[26,92)×[430,468)` 热区内，保留 running accent 点。
4. **DETAIL 页脚松绑**：返回胶囊下移到 y=432..460（命中区仍 430..460，中心 446），与上方 source/OBS 行（底部 429）留出清晰间距。
5. **AGENTS 危险动作语义**：STOP 描边/方块/glow 从选中绿改为 `AV_COL_OVER`；中文界面底部提示本地化为 `点击: 选择 · 长按 AI: S1`（全部使用既有字形）。
6. **版本诚实性**：SYSTEM 关于行 `TOKEN DIAL v1.0` → `TOKEN DIAL v2.7.0`，与 ABOUT 版本标签一致；ABOUT 版本标签同步 v2.7.0。
7. **NIGHT DIAL DND 图标**：14×12 → **16×16**，颜色 ASH→BONE，仍位于 `dnd_ink` 探针 (300..336,80..108) 内。
8. **PAIR 提示准确化**：`COMMAND DECK → 配对设备` 底部提示改为 `配对: mosaico.ai · ←: 返回` / `PAIR AT MOSAICO.AI · ←: BACK`，不再是误导性的“点击调整”。
9. **CJK 字符串**：新增配对提示、AGENTS 提示写入 `av_ui_cjk_strings.txt` 并重建 CJK 子集/报告；随后按文案审查结果把设备端生硬措辞改为
   `本周剩余`、`消耗速度`、`预计耗尽`、`留点余量，等重置。`，移除不再使用的 LOG 演示/隐私文案并重建 CJK 子集
   （310 glyphs，0 missing glyphs）。

未实施（记录为后续设计迭代）：MAIN ETA 占位文案统一、ABOUT 增加 AGENTS 手势行、HAPTICS/PAIR 卡片内补上下文、12px 小字整体上移、电源模式预览提示、全站更多英文眉题中文化。

## 4. WebUI v2.7

- `CONSOLE_VERSION` 2.6 → **2.7**；health 测试同步；
- 清理可见旧版本文案：`index.html` 初始 `v0.9` / 页脚 `TOKEN DIAL v0.9`、`app.js` 头注释与默认 fallback `0.9` → `v2.7` / `2.7`；
- `/design` 页版本标签 `FW v2.7 IMPLEMENTED` 并引用 `docs/polish-v2.7.md`；
- Bridge 单元测试 **322 tests OK**（含既有安全/静态/CSP 测试）。

## 5. Host / 静态验证

- `tools/verify_v27.py`（新增 `tools/v27_harness.c`）：**17/17 PASS**（呼吸、动画泄漏、手势矩阵、预览、按钮锚点/中性带、settle、fade、MAIN lens probe、待机唤醒）。
- `tools/verify_firmware.py`：**9/9 PASS**，模型契约 **495 checks**（新增 motion contract），gesture replay 3 场景通过（boot 后 frame 34 起）。
- `tools/verify_boot_standby.py`：**20/20 PASS**（23 次官方 headless sim）。
- `tools/verify_standby_frames.py`：**15/15 PASS**。
- `tools/verify_v06_contracts.py --strict --skip-ui-assets`：**22/22 PASS**；self-test 40/40。
- `tools/verify_ui_assets.py`：**PASS_WITH_WARNINGS**（0 errors；5 既有告警类别；CJK whitelist 0 violations、0 missing glyphs）。
- Bridge：**322 tests OK**；`qa_v20 --self-test` 24/24、`qa_v21 --self-test` 10/10。
- 日志：`evidence/firmware/v2.7/host/final/`。

## 6. 真机验证

设备 `4553502d49524953010030eda0f4609e`，官方 `.irisfw` 安装（`system-update: succeeded`），app **2.7.0**，
`crash_count=0`，WebUI **2.7**。下列完整真机 QA、性能数据和重启验证在初始 v2.7.0 构建（boot `17909987019975627274`，qa_v21 重启后）采集；
最终 WEEK 构建已重新安装（boot `6968928796630610888`）并复验 app/WebUI 版本、`crash_count=0`、偏好与 DETAIL（PULSE/WEEK）界面截图。

- **boot/standby 专项：24/24 PASS**（`verify_boot_standby_device.py`，v2.7 证据目录）：
  - 普通 boot 30 tick（1003 ms），boot 窗口无音频/触觉/亮度；reduce_motion 12 tick（静态铭牌硬切）；
  - NIGHT DIAL FULL/LITE 日间/夜间真实 `0x51` 亮度（30/20/15）与 DND glyph；SLEEP 黑帧 1 帧后 0 帧，数据到达不增加；
  - AI 键唤醒消耗、自动 60 s → FULL（data stale）→ 触摸唤醒恢复 100%；偏好恢复。
- **`qa_v20` 20/20 PASS**：MAIN LIVE 5H/WK/30D（新 lens 指示器 probe 宽度 9/4/4 通过）、DETAIL PULSE、AGENTS（STOP 危险色仍通过 probe）、STALE→LIVE 恢复、语音叠层自动隐藏。
- **`qa_v21` 8/8 PASS**：NVS 保留最后真实快照；重启后 hold push 显示 STALE 而非 DEMO，释放后恢复 LIVE。
- **硬件反馈 21/21 PASS**（触觉 LIGHT/STANDARD 缩放、HAPTICS/SOUND 子页、亮度 80/70 面板命令）。
- **DND/声音 10/10 PASS**（夜间抑制/白天触发、触觉/提示音、序列状态恢复）。
- **亮度压力 120/120 OK**（6.39 s，无死锁，恢复 brightness 100 与原偏好）。
- **真机计时**（`install_boot_logs.txt` / `final_boot_logs.txt` / `final_boot_perf_lines.txt`）：
  - boot：`av_boot: perf frames=30 avg_us=25687 max_us=29149`（平均 25.7 ms < 33.3 ms 预算）；
  - standby：`av_standby: frame ... us=4059`（SLEEP）、`10147`（LITE）、`11628`（FULL）等，每次状态切换独立可查；
  - ACTIVE 正常窗口：1 次/秒整页矢量仍存在（avg 12–23 ms，prewarm=0 窗口 avg 12.05 ms / max 53 ms），prewarm 仍带来 ~69–84 ms 峰值，列为 v2.8 性能候选。
- 真机截图与 UI 校验：`evidence/firmware/v2.7/final/`、`device/`、`release-shots/`；
  SYSTEM 关于行显示 `TOKEN DIAL v2.7.0`，ABOUT 版本 `v2.7.0`，PAIR 提示更新，NIGHT DIAL DND glyph ink 122（位于 probe 框内）；
  最终构建的 DETAIL 页签为 PULSE / LEDGER / WEEK；WEEK 页用当前快照实时显示本周剩余 92%、10 格分段条、重置 2d11h / MON 00:00，以及 5H 78% 和 30D 39% 实时小卡与来源/OBS；PULSE 显示 `消耗速度` / `预计耗尽`。
- 最终状态：设备 ACTIVE MAIN 5H LIVE，push_service 运行中，WebUI 2.7；偏好已恢复
  `brightness=100 / lang=1(中文) / accent_theme=0(SIGNAL) / aod_enabled=false / default_lens=0 /
  reduce_motion=false / sound_on=false / haptics_on=true(strength=1) / dnd=true / face_dnd=true / show_30d=true`。
- 构建产物（最终 WEEK 构建，2027-01-01 重新安装并复验，`evidence/firmware/v2.7/build/`）：
  - `.irisfw` 1,548,356 B，SHA-256 `26E24B67E6EE2A2370B9B027293F0F58A24E1CA5AE50FF5C4D54FD2A3AC2E419`；
  - `token_dial.bin` 2,631,776 B，SHA-256 `F71791869DA755528F62C4FCE2552CFB17CE3FE22982A371029D3C8B841A782A`；
  - `token_dial.elf` 17,018,696 B，SHA-256 `055356C65D20CD2B79C9812BEC15759A4554D7B73019EC661A5BB5C26C29601C`；
  - 安装 boot `6968928796630610888`，真机截图 `device/v27_detail_week.png`（WEEK 实时本周视图）、`device/final_detail_pulse_copy.png` 与 `release-shots/v27_detail_pulse.png`（WEEK 页签）确认显示正常；WebUI 2.7 / app 2.7.0 / crash 0。

## 6.1 文案与发布素材修订（2027-01-01）

- 公开文案改为面向普通用户：`README.md`、`release/website-body-zh.md` 与网站草稿简介均去掉堆砌的协议参数、内部实现术语和口号式表述，先说明“它是什么、怎么看、数据从哪来、怎么装、哪些还没验证”，技术细节留在开发与验证章节或链接文档。
- 用户反馈 LOG 演示数据没有实际用途后，移除 DETAIL 的 LOG 演示柱状图、演示标注和底部隐私条；第三页签改为 `WEEK`（英文页签，中文标题 `本周剩余`），完全基于当前快照绘制：本周剩余百分比、10 格分段条、重置倒计时与重置时间，下方两张小卡显示实时 5H 与 30D 剩余和重置时间，底部保留来源/OBS 行；不新增协议、NVS 或存储字段。
- 保留 PULSE `消耗速度` / `预计耗尽` 与严重提醒 `留点余量，等重置。`；重新生成 CJK 字体子集（310 glyphs，0 missing）并重建固件；`verify_ui_assets.py` 仍为 0 errors / 5 既有 warnings，`verify_v06_contracts.py --strict --skip-ui-assets` 22/22，`verify_v27.py` 17/17，`verify_firmware.py` 9/9（495 checks）。
- 重新安装到真机（boot `6968928796630610888`），app 2.7.0 / WebUI 2.7 / `crash_count=0`；捕获 `device/v27_detail_week.png`、`release-shots/v27_week.png` 与更新后的 `v27_detail_pulse.png` 确认新页面完整显示。
- 发布素材更新：`release/media/02_detail_pulse.png` 更新为带 WEEK 页签的真机截图，新增 `release/media/09_week.png`；16:9 封面为主屏 + 指令舱 + 夜间待机，1:1 封面使用新 PULSE 截图重生成并把说明文字移到图下方；covers 清单从 `08_system.png` 换为 `09_week.png`（9 张），`08_system.png` 保留为仓库素材。
- 官网草稿：简介 108 字、正文 6,939 字符、9 张图片（含 `09_week.png`，不含 `08_system.png`）与最终 `.irisfw`（1,548,356 B）同步更新并保存（`PATCH` 200，更新时间 2027-01-01T12:25:41）。

## 6.2 发布准备（离线部分）

- 已生成并校验官方 Agent release ZIP：`release/token-dial-v2.7.0-release.zip`（见 `release/validation.json`）。
- 网站软件发布页前期草稿已填写（登录用户 Arno）：
  - 标题 `Token Dial · 配额罗盘`；简介改为面向普通用户的说明；分类 `效率工具`；GitHub 链接；
  - 正文更新为通俗说明（`release/website-body-zh.md`，6,939 字符）；上传 9 张 v2.7 真机/封面素材（首张 `00_cover_16x9.png` 为封面，含更新后的 `02_detail_pulse.png` 与新增 `09_week.png`）；
  - 上传 `token_dial-system-update.irisfw` 软件附件（1,548,356 B，最终 WEEK 构建）；
  - `POST /api/v1/projects` 201，草稿 `id=1072`，`public_id=VxC8ELVvND57`，`status=draft`；最终保存 `PATCH` 200（9 图 + 1 软件附件，简介 108 字、正文 6,939 字，两项同意仍为未勾选）。
- 未由系统代填/勾选：两项授权/审核规则确认框、最终提交审核由用户在页面人工确认。

## 7. 边界（未变）

- 不伪造数据：LIVE/STALE/DEMO 状态机、STALE 保留最后真实读数、DEMO 仅从未 LIVE 时显示；
- 待机仍是纯软件 NIGHT DIAL，面板级 CO5300 AOD (`0x39`)/局部刷新/`0x28+0x10` 熄屏/MCU 睡眠仍未接入；
- 真 CO5300 亮度仍走已验证 `0x51` 路径（先 flush 250 ms）且不写 NVS；
- 物理 AI 键未人工按压、真实电池/配对/ASR 端到端未验收；
- 未改 `homing/`、`desk_clock/`、`esp-mosaico-claw/`、`submodule/esp-mosaico-utils/`、NVS 布局/协议或主用户 OpenCode 会话。
