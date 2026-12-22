# Token Dial v0.8 · Direct Touch & Full-Screen Lens

2026-12-22 · 基线 v0.7.0（真实 OpenCode LIVE + 样图对齐主屏）· 真机已安装 0.8.0

## 1. 背景与批判（对 v0.7 实机体验）

用户反馈：交互糟糕；屏幕没有充分利用；实际功能不足。逐项核对 v0.7 真机与代码后确认：

1. **LIVE 下 MAIN 点击/横滑完全无效**：v0.7 MAIN 点按仍是切 DEMO phase、横滑切 DEMO provider；LIVE 时 `resolve_view()` 用 host view 无条件覆盖，手势只触发触觉，画面不变。
2. **不能直接点**：HUB 必须先横滑选中再点开；SUBPAGE 点任意位置只调整“当前选中行”，点想改的行无效；DETAIL 点任意位置循环 tab。所有导航依赖隐藏手势，且各屏返回语义不一致（HUB 上滑/下滑返回、SUBPAGE 只能长按返回、DETAIL 下滑返回）。
3. **屏幕利用率低 / 信息少**：真实 OpenCode 官方返回 5H / WK / 30D 三个窗口，但设备只显示了 5H 主环 + WK 色条，30D 完全未上屏；PULSE 只有 2 张窗口卡，下半屏留白多；HUB 是 6 条同样式细列表，缺少图标/层级/触控面积；DETAIL/LEDGER/LOG 在 `● LIVE` 状态下仍展示 demo 账本/日志而没有 `NOT LIVE` 标识。
4. **返回不可见**：非 MAIN 屏没有返回键提示，只能猜手势。

## 2. v0.8 设计与实现

### 2.1 直接触控（所有屏幕）
- **统一返回箭头**：DETAIL/HUB/SUBPAGE/ABOUT 顶栏最左新增 2px 矢量 chevron（`(42,45)→(34,53)→(42,61)`，BONE），品牌 `TOKEN DIAL // 01` 移至 x=56；返回热区 `[24,84]×[26,68]`。MAIN 保留原版式（x=40 无箭头）。
- **MAIN**：点表盘/任意非顶栏区域 → DETAIL PULSE；横滑左依次 `5H→WK→30D→5H`（左滑为下一页；`extra_left_pct<0` 时只在 5H/WK 间循环）；点 provider 行仅 DEMO 切 provider；点顶栏左区仅 DEMO 切 phase（隐藏 QA/调试手势）；下滑 → HUB；上滑/长按 → DETAIL。
- **DETAIL**：点 tab 栏任一段直接切 PULSE/LEDGER/LOG（hit-test `av_detail_hit_tab`）；点三张窗口卡片任一张（hit-test `av_detail_hit_window`）→ 回 MAIN 并把 `ui.lens` 设为对应 5H/WK/30D（30D 不可用时忽略；LOG 页不触发卡片点击）；下滑/返回箭头 → MAIN。
- **HUB**：6 个 2×3 磁贴直接点击进入对应子页（`av_hub_hit_row`）；横滑移动选中，纵滑/长按/返回箭头 → MAIN。
- **SUBPAGE**：直接点任意设置行即选中并调整（`av_subpage_hit_row`；SYSTEM row3 → ABOUT）；横滑调整、纵滑选行、长按/返回箭头 → HUB。
- **ABOUT**：点击/返回箭头/纵滑/长按 → SYSTEM row3。

### 2.2 真实 5H / WK / 30D 三窗口上屏
- 不改 AVL1 包长/版本/偏移（仍 64B version 1）；复用末尾 `reserved[6]`：
  - `[0]` extra_left_pct（0..100，`0xFF`=无）
  - `[1]` `0x80` 扩展标记（旧 v0.6 零保留字节包按“无 extra/week 0”兼容）
  - `[2..3]` extra_reset_hours（u16 LE）
  - `[4..5]` week_reset_hours（u16 LE）
- Host `push_device.pack_snapshot` 从 snapshot 的 weekly / extra 窗口计算并写入；`unpack_packet` 新增字段；固件 `av_live.c` 解析并拒绝非法 extra>100 的包；`av_game_view_t` 新增 `week_reset_seconds / extra_left_pct / extra_reset_seconds`；DEMO 样例表填 `week_reset_seconds=270000`（3d03h）、`extra_left_pct` 71/82/76、`extra_reset_seconds=2332800`（27d）。
- `av_ui_state_t.lens`（0=5H/1=WK/2=30D，瞬态不持久化；reset 回 0）。
- MAIN：按 lens 切换 provider 后缀（`· 5H` / `· WK` / `· 30D`）、hero 剩余%、弧长动画、RESET 行（5H 仍 `HH:MM:SS → HH:MM`；WK/30D 用紧凑 `XdYYh / XhYYm / Xm`，如 `3d03h` / `26d03h`）与 `OUT —`；环内 provider 下方 3 个 2px 指示点（active BONE / inactive TICK_MINOR；large 模式省略）。
- DETAIL PULSE：三张横排窗口卡（5H/WK/30D）填满下半屏，每卡显示标签、剩余大号%、`USED xx%`、进度条、RESET（5H 倒计时/clock；WK/30D 紧凑/回退字符串/`—`）；选中 lens 卡片 SIGNAL 2px 描边 + 左侧竖条；30D 缺失为 disabled。
- 真实 OpenCode 数据：`qa_v08 final` 快照 `hero_left=72 / week_left=35 / extra_left=57`（3 窗口均来自官方 `opencode_go.usage`），设备实拍分别显示 `73/74%`（5H 弧扫 73.7）、`WK 35%`（36.7）、`30D 57%`（58.3）。

### 2.3 美学与屏幕利用
- **HUB 2×3 磁贴**：6 卡 `(28/236, 110/216/322)` 各 200×98、gap 8、圆角 12；序号 `01..06`（Display Bold 32）、6 个 24–28px 矢量图标（显示器/喇叭/振动/月牙/滑块/链环）、标题（24）/CJK 22、摘要（14）；选中卡 lifted 渐变 + signal 2px 描边 + 4×48 呼吸竖条 + 柔光；未选 1px TRACK 描边；底部 hint `TAP: OPEN · SWIPE: SELECT · HOLD: BACK`。
- **SUBPAGE**：4 行页 `y=121..431` 行高 70、gap 10（3 行 84、2 行 98），标题 28/CJK 24、值 Mono 20，选中 2px signal + 4×40 竖条 + 柔光呼吸；hit-test 与绘制共用同一布局函数。
- **DETAIL**：tab 栏 28..452 y72..106；PULSE 三窗口卡 `x=28/172/316 w=136 gap=8 y=250..430`；标题/数值层次保留 Rajdhani/JetBrains Mono/CJK；LEDGER 三窗口+账本卡（live 时 `DEMO LEDGER · NOT LIVE` / SOURCE `SAMPLE · NOT LIVE`）；LOG 图表扩展至 `base_y=336`、隐私条 y396..432（live 时 `LOCAL SAMPLE · NOT LIVE`）。
- **ABOUT**：更新手势指南与版本 `TOKEN DIAL v0.8.0`，中文仅用既有字表（`←` 替换不在字表的 `‹`），安全区/对比度通过。
- 保留 v0.7 样图对齐：白字+彩点顶栏、环 (240,230) R150 W20、`%` bone、`LEFT · 剩余`、`OUT ≈/—` 混排、`CRUISE · 巡航` 白胶囊、AI 胶囊、无底部 hint。

## 3. 验证（真机 0.8.0）

- 构建：`game build --target iris` PASS（2.36 MiB，warnings 0? 日志见 `evidence/firmware/v0.8/build/iris-build-v0.8.log`）；`.irisfw` 1,451,953 B，SHA-256 `faf10c3751443c2c94dd042aced8c47cd665dc84b01ef4e0b48f151943713917`；`system-update` op `234599b0-7e95-45b1-912d-771dc989e142`；app 2,480,272 B SHA-256 `976fdc6067ba239d4d172eeb7c1800f818c121a979703dc47f21febf1b8bfd5d`；安装后 `0.8.0`。
- `qa_v08.py --device --tag final`：**status=completed / ok=True / checks 37/37**，30 张截图、31 手势；真实 `real=True / sample=False / blocked=False`；t0→t1 间隔 **17.55s** 均 `● LIVE`（3 轮心跳、snapshot observed/sequence 刷新）；LIVE 5H/WK/30D 环长匹配官方窗口；点表盘进 PULSE、点 LOG tab、点 WK 卡片回 MAIN、HUB 点 SYSTEM 磁贴、SYSTEM 点 About、返回箭头三次回 MAIN、DEMO 隐藏 phase/provider 手势全部通过；停服 16.5s 后回 DEMO 64%；安全区全部 ok。
- 自检：`qa_v08.py --self-test` 15/15；bridge **148 tests OK**；`verify_firmware.py` 9/9；`verify_ui_assets.py` 0 ERROR（5 条既有 warning）；`verify_v06_contracts.py --strict` exit 0；Host 仿真 120 帧 PASS（`host_render_ms≈0.60`，`state_hash=069b0478`）。
- 实拍：`design/polish-v0.8/v08_screens_sheet.png`、`compare_v07_vs_v08.png` 与 14 张 480 原图；QA 证据 `evidence/firmware/v0.8/final/`。

## 4. 剩余边界

- 30D 重置仅小时精度（`extra_reset_hours` u16）；倒计时展示到天/小时/分，不含周/月本地 clock。
- `OUT —` 仍是真实官方接口无可靠 ETA 时的诚实显示；切换 WK/30D 时始终 `OUT —`（不伪造 ETA）。
- WARN/CRIT/OVER 等 DEMO phase 在 WK/30D lens 下仍沿用 phase 状态色/胶囊（语义为当前 phase 状态；只覆盖 hero/eta/reset 数值）。
- AI 胶囊仍为视觉元素（GPIO7 未接）；BQ27220/CO5300 亮度/ES8311 音频仍属 Wave 0；触觉/IMU 未物理验收。
- `bridge/out` 常驻服务与 run 文件不入库；停止服务 15s 回 DEMO 属正常。
