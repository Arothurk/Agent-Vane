# Token Dial 设计可视化页（侧边栏展示）— v2.5 页面 · v2.6 已实装注记

> 目的：把 `docs/research-boot-animation.md` 与 `docs/research-standby-screen.md` 里的两项设计通过 480×480 交互页在 OpenCode 侧边栏直接观看。
> 性质：**设计模拟（Concept Simulation），不是实机遥测**。两项已在固件 **v2.6** 实装（ZERO SWEEP 启动唤醒 + NIGHT DIAL 待机画面，见 `docs/polish-v2.6.md` 与 `evidence/firmware/v2.6/`）；此页保留为设计分镜/状态规则的可视化对照，不连接设备、不读写偏好。

## 打开方式

- 地址：`http://127.0.0.1:8791/design`
- 也可从本地控制台顶部导航最右侧 **Design lab** 打开（`index.html` 的 `/design` 链接）。
- 在 OpenCode 侧边栏浏览器中打开该地址即可展示（已通过 `browser.tabs` 在侧边栏中实际打开并截图）。

## 页面内容

### 01 启动动画 — ZERO SWEEP / 归零扫针

- 480×480 Canvas，按研究报告逐 tick（30 Hz）模拟：
  - 0–9 轨道描出；2–12 刻度沿角度擦亮；5–12 中心铭牌淡入（主标 48/40/36 自适应 + `QUOTA COMPASS` + hairline）；
  - 6–8 探针淡入就位；8–26 主题色探针从满量程端（60°/420°）逆时针沿 300° 扫回零位（120°），带 18° 外尾迹 + 6° 内尾迹；26–30 收束淡出；
  - 30 tick（1000 ms）交接 MAIN，30–34 tick 叠加 4 tick 黑纱；
  - `Reduce motion` 切换为 **STATIC PLATE**（400 ms 静态铭牌，12 tick 硬切 MAIN，无 fade）。
- 控件：暂停/播放、重播、跳过 → MAIN（点击画布同样模拟触摸跳过）、循环、Reduce motion、时间轴手动 scrub、主题色 5 档。
- 交接状态切换：`LIVE` / `STALE` / `DEMO`，模拟交接后 MAIN 的诚实状态与 `~` 读数 / 虚线环 / DEMO 标记；启动动画期间绝不显示百分比/provider/状态。
- 右侧分镜高亮当前阶段；页面标注 **CONCEPT SIMULATION / NO TELEMETRY / FW v2.6 IMPLEMENTED**。

### 02 待机画面 — NIGHT DIAL / 夜航罗盘

- 按研究报告实现软件 FULL / LITE / SLEEP 三档：
  - **FULL · DIM**：300° 开环（圆心 240,236 · R96）内 `5H` / 64px 时钟 / 余量（68%）；环下 `WK 41% · 30D 52%` 与 `RESET 22:40`；
  - **LITE · AOD**：5px 环、省略次窗口与 RESET；无光晕/呼吸/秒针；
  - **SLEEP**：纯黑、零提交（`0x51 · 0% / 无提交`）。
- 状态切换：`LIVE`、`STALE`（45 s 宽限时钟可见 / 12 min 隐藏时钟 / 35 min 自动回退 SLEEP）、`DEMO`（sync 顶边斜纹 + DEMO 章 + SAMPLE 64%，无 LIVE 环/时钟）、`UNPAIRED`（sync 虚线环 + NO DATA）。
- 控件：本地时间滑条（20:25 日间 / 23:00 夜间 / 08:30 日间快捷按钮）、DND 静音时段（22:00–08:00 显示喇叭斜线 glyph 与夜间亮度档）、30D 窗口显隐、STALE 年龄、每 10 分钟 2px 像素移位四相位手动循环。
- 亮度标签按报告显示真实目标 `0x51 30/20/15/0%`；Canvas 仅用轻微 CSS brightness 示意调光，页内明确说明不是光度测量。
- 右侧列出状态诚实性规则、FULL/LITE/SLEEP 差异与 v2.6 已补齐的实现项（自动 idle、AI 键唤醒/消费、待机静音与停输出、帧门控、`0x51` 亮度）；硬件 AOD 仍标未接入。

### 共享主题

- 顶部 ACCENT 5 档（SIGNAL / CYAN / AMBER / VIOLET / CORAL）只改变探针/端帽颜色；语义状态色固定（signal/caution/over/sync 等）；`<html>` 主题变量驱动页面强调色。

## 实现与安全约束

- 新文件：
  - `bridge/webui/design.html`
  - `bridge/webui/design.css`
  - `bridge/webui/design.js`
- `bridge/av_bridge/webui.py` 静态路由 `/design`、`/design.html`、`/design.css`、`/design.js`（沿用 `_CSP_POLICY`：`default-src 'self'; style-src 'self'; script-src 'self'` 等）。
- `bridge/webui/index.html` 顶部 `.section-nav` 增加 `Design lab` 链接（`/design`）。
- 无 CDN、无外部字体/图片/脚本、无 `innerHTML`/`eval`、无 inline script/style；Canvas 全部本地绘制；不发起网络请求、不读写设备 API。
- `bridge/tests/test_webui.py` 的 `test_design_study_page_and_assets_are_local_and_csp_safe`：验证 `/design` 及 CSS/JS 200、CSP/no-store、HTML/JS 关键内容、无外部资源和 unsafe API。全量 Bridge 测试：**316 tests OK**（2026-12-26）。
- WebUI 版本随 v2.6 更新为 `2.6`（`CONSOLE_VERSION="2.6"`）；页面状态文案在 2026-12-26 已由 `NOT IMPLEMENTED` 更新为 `FW v2.6 IMPLEMENTED` 并指向 `docs/polish-v2.6.md`。

## 浏览器侧边栏实测（v2.5 页面构建时）

在 OpenCode 侧边栏浏览器打开 `http://127.0.0.1:8791/design`（tab in sidebar）：

- 无控制台错误；
- Boot：默认自动播放，p=26 截图显示探针收束；scrub 到 p=34 显示 `HANDOFF → LIVE` MAIN 稳态；切换 STALE/DEMO 更新交接说明与画面；Reduce motion 显示 STATIC PLATE（`12 tick / 400 ms`，slider max 16），p=12 硬切 MAIN；主题 CYAN 更新 `--accent=#4DE8FF`。
- Standby：默认 FULL/LIVE/20:25 显示时钟环与 WK/30D/RESET；切 23:00 显示 DND glyph + `0x51 · 20% · 夜间`；STALE 12m 显示珠链环 + `~68%` 并启用年龄选择；LITE 省去次窗口/RESET 且亮度 15% 夜间；SLEEP 黑屏 + `0x51 · 0% / 无提交`；状态键/模式键 aria-pressed 同步。
- 截图证据：`design/design-study/`（`boot_zero_sweep.png`、`boot_handoff_live.png`、`boot_static_plate.png`、`standby_full_live.png`、`standby_night_dnd.png`、`standby_stale.png`、`standby_lite_aod.png`、`standby_sleep.png`）。

## 边界

- 本页是设计交互模拟，不是设备遥测；启动动画与待机画面已在固件 v2.6 实装，设备行为/亮度/日志以 `docs/polish-v2.6.md` 与 `evidence/firmware/v2.6/` 为准。
- 待机硬件 AOD（`0x39`）/局部刷新能力未验证/未接入；固件 v2.6 与页面一致使用 FULL / LITE / SLEEP 软件策略与已验证的 `0x51` 亮度（FULL 30%/夜间 20%，LITE 20%/夜间 15%，SLEEP 0%）。
- 页面数值（68%、41%、52%、20:25 等）仍为研究文档示例值，不代表设备遥测。
- 未改 `homing/`、`desk_clock/`、`esp-mosaico-claw/`、`submodule/esp-mosaico-utils/`、NVS/协议；未改主用户 OpenCode 会话。
