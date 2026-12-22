# Token Dial 固件 v0.5「打磨 + 真实功能」（Agent Vane）

> 本目录是 `D:\Mosaico\agent_vane_ws\projects\token_dial` 的源码快照（独立官方 Vibe 工作区）。
> 设备已安装 **Token Dial `0.5.0`**（Vibe Mode `0.5.1`）。当前仍为演示固件（`demo=true`），非量产。

## v0.5 更新（在 v0.4 基础上）

- **ABOUT / 手势指南**：SYSTEM 关于行进入 ABOUT 屏（版本 `TOKEN DIAL v0.5.0`、隐私句、MAIN/DETAIL/HUB/SUBPAGE 手势速查卡、EN/ZH）；tap/长按/上下滑返回 SYSTEM row3，横滑忽略。
- **转场淡出**：屏幕/tab/subpage/power 变化时 6 tick（约 200ms）黑色淡出（alpha 150→0）；`reduce_motion` 跳过；不改静态最终帧。
- **NVS 偏好持久化**：`av_prefs.c` 使用 IDF NVS 命名空间 `token_dial`（key `prefs`，28B blob：magic "TDL1" + version + 13 字节偏好 + reserved + CRC32）；load 启动时合并偏好、不覆盖瞬态状态；调整设置时按字段比较变化才保存；坏 blob/缺命名空间/init 失败安全拒绝；绝不擦除 NVS。Host 模拟无 no-op。已实测语言跨重启保留。
- **视觉精修**：DETAIL 胶囊 tab（signal 渐变+黑字）/大标题/卡片边距与 LOG 隐私锁面板；HUB 6 行 h=50 + 2px signal 选中描边+呼吸（reduce_motion 静止）；SUBPAGE 标签/值提升；MAIN 目标对齐（ETA `预计 ≈ 23分` 混排、矢量箭头、`周一 00:00`、低电 pill、信号帽柔光 halo 26、渐变章，hint y=442）；AOD 去刻度 + 极轻帽柔光；DETAIL/HUB/SUBPAGE hint 统一 y_top=442（安全区）。
- **对比度**：`AV_COL_WEEK_DIM` 调整到 `(126,132,142)`，`verify_ui_assets.py` 0 ERROR（CJK 白名单 0 违规、3504/3504 字形、所有正文/状态对比度 ≥4.5）。
- **性能**：`av_font.c`/`av_draw.c` 热点优化，24 帧 RGB565 与优化前逐字节一致；Host 仿真 QA `render_ms=0.5114`（最重 LEDGER 0.693ms）；`av_main_screen.c` 等亦受益。
- **Host Bridge**：新增 `bridge/av_bridge/live.py` 真实只读采集 Claude statusline / Codex rollout JSONL / OpenCode Go usage，sample 模式明确 DEMO；`opencode stats` 仅 local estimate；bridge 测试 64 OK。
- **验证工具**：`tools/qa_v05.py`（像素探针驱动）、`tools/verify_ui_assets.py`（CJK/字库/对比度/安全区）。注意：`qa_v05.py` 的 `about_en/about_zh` 因脚本导航误入 PAIR 子页导致这两步失败，设备最终结果 `incomplete`；ABOUT 与 NVS 跨重启已手工验证（`evidence/firmware/v0.5/device/README.md`）。

## v0.4 能力（仍保留）

- **480×480 / 30 Hz Raylib Lite**；默认 `CLAUDE CODE / NORMAL / 64% / CRUISE`，`TOKEN DIAL // 01` + `● DEMO`。
- **双语与字体**：Rajdhani SemiBold/Bold + JetBrains Mono Medium + **Noto Sans SC Medium**（`AV_FACE_CJK`：292 字形 × 12 字号，含 ASCII/符号/190 个精选中文；0 缺字）。主屏、DETAIL、Hub、子页、提示均支持 EN / 中文切换（状态章/品牌标签保留英文）。
- **视觉**：解析 SDF 抗锯齿圆环/刻度/信号帽/胶囊/斜纹/虚线/圆角；新增 `av_draw_round_rect_gradient_v`（渐变卡片）与 `av_draw_circle_glow`（信号帽/选中行柔光）；状态色+形状+文字三通道；260ms 弧过渡 + 秒级倒计时（`reduce_motion` 时静止直达）。
- **MAIN**：9 状态 / 3 来源；EN/ZH；大字模式（大 ETA/RESET/周条/章，隐藏副文与 hint）；演示电量（USB/82/12/4% → 顶栏电池 glyph、低电 caution/over 色、≤5% 底部低电条）。
- **DETAIL（三标签）**：`PULSE`（5H/WK 渐变卡、进度条、OUT/AGE/OVER、状态章）、`LEDGER`（窗口已用条 + DEMO 估算令牌/费用/来源）、`LOG`（7 天柱图，95% caution 斜纹、摘要与隐私句）。
- **COMMAND DECK**：6 行 Hub + 6 个设置子页（DISPLAY 4 / SOUND 4 / HAPTICS 2 / FOCUS 3 / SYSTEM 4 / PAIR 2）；设置可调整（亮度、音量、提示音、强度、开关、语言、演示电量、电源模式等），值即时反映在 Hub/主屏。
- **电源预览**：`DIM`（主屏 35% 亮度遮罩）、`AOD`（纯黑 + 中心 R84 8px 300° 环 + `5H` + `64%`）、`SLEEP`（纯黑）；任意指针唤醒并吞掉该次手势，不穿透导航。SYSTEM→电源模式行处于预览时，横向滑动可在 AOD→DIM→SLEEP→ACTIVE 间循环，tap 唤醒。
- **导航**：MAIN: tap 切 phase / 左右滑切来源 / 上滑或长按进 DETAIL / 下滑进 HUB；DETAIL: tap 或横滑切 tab / 下滑或长按返回；HUB: 横滑选行 / tap 打开子页 / 上下滑或长按返回；SUBPAGE: 上下滑选行 / tap 或横滑调整 / 长按返回 HUB。倒计时逻辑不变。

## 目录

```text
firmware/token_dial/
├─ POLISH_V0.3.md / POLISH_V0.4.md      版本契约、导航与分工
├─ components/app_game/                 纯 C 状态模型 + tests/test_app_game.c
├─ components/app_game_runtime/
│  ├─ app_game_runtime.c                ABI、手势、导航/唤醒、倒计时、屏幕路由
│  ├─ av_ui_state.[ch]                  UI 状态机/设置/EN-ZH 文案（无渲染）
│  ├─ av_font.[ch] + av_font_data_*.c   OFL 字体：display/bold/mono/CJK
│  ├─ av_draw.[ch]                      AA 矢量图元 + 渐变/柔光
│  ├─ av_theme.h                        颜色/几何 token
│  ├─ av_main_screen.c                  主盘（双语/大字/电池/动效）
│  ├─ av_detail_screen.c                PULSE/LEDGER/LOG
│  ├─ av_hub_screen.c                   COMMAND DECK Hub + 6 子页
│  ├─ av_power_view.c                   DIM/AOD/SLEEP 预览
│  └─ av_secondary.c                    v0.3 旧 PULSE/HUB（保留编译，不再调用）
├─ main/、CMakeLists.txt、game.sim.json、partitions.csv、sdkconfig*  官方工程配置
└─ tools/quality/
```

## 复现与验证

```powershell
$env:IDF_PATH='D:\Mosaico\esp-idf'; $env:IDF_TOOLS_PATH='D:\Mosaico\esp-idf-tools'
$env:PATH='D:\Mosaico\agent_vane_ws\.tools\host-cc\bin;D:\Mosaico\esp-idf-tools\python_env\idf6.2_py3.12_env\Scripts;' + $env:PATH
$env:CC='D:\Mosaico\agent_vane_ws\.tools\host-cc\bin\cc.cmd'
python -X utf8 mosaico.py game sim --project projects/token_dial --headless --frames 120
python -X utf8 mosaico.py game build --project projects/token_dial --target iris
python D:\Mosaico\token_dial\tools\build_firmware_fonts.py --only all   # 可选：重生成全部字形
python D:\Mosaico\token_dial\tools\qa_v04.py --device --host --tag final
python D:\Mosaico\token_dial\tools\verify_firmware.py
```

> 设备 `iris restart` 建议带 `--device-id`；`iris system-update --bundle` 不要组合 `--project`。

## v0.4 已验证证据（2026-12-22）

- 构建：`evidence/firmware/v0.4/build/token_dial-system-update.irisfw` **1,425,599 B**，SHA-256 `238efcaa009e821364faaf3225ac91966bdc589c1e8b58b58cce2828969a69ca`；固件 2.33 MiB。
- 安装：operation `b2136f50-493a-47b7-aee3-5a92875ba0d0`，应用 2,440,800 B，`app_version=0.4.0`，初始 boot_id `14791980527522356007`，healthy。
- 复核：官方 restart（`--device-id`）后 boot_id `2760518056946819676`、`crash_count=0`；`evidence/firmware/v0.4/verified/main_default_en.png` 确认默认 EN `CLAUDE CODE / NORMAL / 64% CRUISE`。
- QA final：`evidence/firmware/v0.4/final/`，30 张 480×480 真机图、93 手势、13 次 raw-pointer 长按；AOD/SLEEP 预览与唤醒、中文、低电、排版、LEDGER/LOG、Hub/6 子页均出图；Host sim 120 帧 `render_ms≈0.66`、6/6 replay PASS、`state_hash=069b0478`。**注意**：自动脚本最后语言恢复/phase 归位存在 tracker 漂移（`final_main_en.png` 与部分 `subpage_*_en.png` 实为中文状态），已在 `verified/` 用 restart 复核纠正；图像证据以逐图目检与 `verified/` 为准。
- 目标图与规格：`evidence/../design/polish-v0.4/`（11 张 480×480 目标图 + layout audit）、`docs/polish-v0.4.md`。

## 未验证 / 后续

- 真实 Host Bridge 数据接入（当前全为 DEMO 样例）、NVS/NAND 持久化、真实声音/触觉/背光驱动未实现；AOD/DIM/SLEEP、低电为预览，未做 CO5300 AOD 电流/烧屏与 BQ27220 实测；中文仅覆盖当前精选字符串表；物理手指触摸/功耗/温度仍属 Wave 0。
