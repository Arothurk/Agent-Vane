<p align="center">
  <img src="release/media/00_cover_16x9.png" alt="Token Dial · 配额罗盘 — ESP-Mosaico desktop AI quota gauge" width="100%">
</p>

<p align="center">
  <img src="docs/assets/badges/firmware-v2.7.0.svg" alt="firmware: v2.7.0">
  <img src="docs/assets/badges/platform-esp32-s31.svg" alt="platform: ESP32-S31 / ESP-Mosaico">
  <img src="docs/assets/badges/display-480x480.svg" alt="display: 480x480 AMOLED">
  <img src="docs/assets/badges/verified-v2.7.svg" alt="verified: device + host">
  <img src="docs/assets/badges/license-apache-2.0.svg" alt="license: Apache-2.0">
</p>

<h1 align="center">Token Dial · 配额罗盘</h1>

<p align="center">
  <strong>还剩多少，一眼知道。</strong> / <strong>Know your runway.</strong><br>
  ESP-Mosaico（ESP32-S31 · 480×480 AMOLED）桌面 AI 编码配额仪表<br>
  <em>Agent Vane 项目 · 固件离线运行 · 凭证只留主机</em>
</p>

<p align="center">
  <a href="#-screenshots">真机截图</a> ·
  <a href="#-为什么是-token-dial">产品亮点</a> ·
  <a href="#-架构">架构</a> ·
  <a href="#-快速开始">快速开始</a> ·
  <a href="#-验证记录">验证记录</a> ·
  <a href="#-诚实边界">诚实边界</a> ·
  <a href="#english-summary">English</a>
</p>

---

## 🧭 为什么是 Token Dial？

**Token Dial** 把 **Claude Code / Codex / OpenCode** 的 **5H / WK / 30D** 额度窗口，
做成一块放在桌边的 300° 余量开环：大号剩余百分比、状态胶囊、重置倒计时、WK 分段条，
余光一扫就能读完，不必常开网页仪表盘。

| 它解决什么 | Token Dial 的做法 |
| --- | --- |
| 额度网页开在后台标签里，总要切过去看 | 独立 480×480 AMOLED 硬件仪表，放在桌边余光可见 |
| 断网/主机关机后，仪表还在骗你“实时” | **LIVE / STALE / DEMO** 三态诚实标注；15 s 断流保留最后真实读数并降级 STALE |
| 仪表要连云端/需要登录？ | 本机 Host Bridge 只读采集；设备 **不存 API key、提示词、日志或会话标题** |
| 设置页只有冷冰冰的选项 | ZERO SWEEP 启动、NIGHT DIAL 软件待机、触控多屏、AGENT DECK、Web 控制台 |
| 快速检查 | 不是“能亮就算”：v2.7.0 通过真机 + Host 完整验证（见 [验证记录](#-验证记录)） |

> **额度在这里，凭证留在主机。 / Quota here. Credentials stay home.**

---

## 📸 Screenshots

> 全部为 **480×480 AMOLED 真机截图**（v2.7.0，ESP-Mosaico，2027-01-01 验证设备）。
> 截图中的数字来自当时本机 OpenCode 真实额度；不同时间/账号数值会变化。

<table>
  <tr>
    <td align="center" width="33%">
      <img src="release/media/01_main_live_5h.png" width="240" alt="MAIN LIVE 5H"><br>
      <sub><b>MAIN · 5H LIVE</b><br>300° 余量开环 · 剩余 84% · 重置倒计时 · WK 分段条</sub>
    </td>
    <td align="center" width="33%">
      <img src="release/media/02_detail_pulse.png" width="240" alt="DETAIL PULSE"><br>
      <sub><b>DETAIL · PULSE</b><br>5H / WK 窗口卡 · 燃烧率与耗尽 ETA · 来源与新鲜度</sub>
    </td>
    <td align="center" width="33%">
      <img src="release/media/03_hub.png" width="240" alt="COMMAND DECK"><br>
      <sub><b>COMMAND DECK</b><br>2×3 指令舱：显示 / 声音 / 触觉 / 专注 / 系统 / 配对</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="33%">
      <img src="release/media/04_night_dial_full_day.png" width="240" alt="NIGHT DIAL FULL day"><br>
      <sub><b>NIGHT DIAL · FULL</b><br>60 s 无交互进入软件待机：本地时钟 + 余量 + WK/30D + RESET</sub>
    </td>
    <td align="center" width="33%">
      <img src="release/media/05_night_dial_lite_night.png" width="240" alt="NIGHT DIAL LITE night"><br>
      <sub><b>NIGHT DIAL · LITE（夜间）</b><br>只保留时钟/余量 · DND 图标 · 夜间 0x51 15% 调光</sub>
    </td>
    <td align="center" width="33%">
      <img src="release/media/06_stale_retention.png" width="240" alt="STALE retention"><br>
      <sub><b>STALE · 保留最后真实读数</b><br>15 s 无新包：虚线珠环 + ~96% + 年龄，绝不伪造 LIVE</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="33%">
      <img src="release/media/07_about.png" width="240" alt="ABOUT"><br>
      <sub><b>ABOUT / 手势指南</b><br>隐私声明 + 触控/按键速查 · 版本 v2.7.0</sub>
    </td>
    <td align="center" width="33%">
      <img src="release/media/08_system.png" width="240" alt="SYSTEM settings"><br>
      <sub><b>SYSTEM 子页</b><br>语言 / 演示电量 / 电源模式 / 默认窗口 / 关于版本</sub>
    </td>
    <td align="center" width="33%">
      <img src="release/media/00_cover_16x9.png" width="240" alt="Release cover"><br>
      <sub><b>16:9 发布封面</b><br>由 v2.7.0 真机截图组合排版（非单张截图）</sub>
    </td>
  </tr>
</table>

---

## ✨ 产品亮点

### 🎛 三窗口 · 一眼读完
- **300° 余量开环**：大号剩余百分比、状态胶囊（巡航 / 收油 / 收尾 / 停火）、重置倒计时、WK 分段条；主屏左右滑切换 **5H / WK / 30D**。
- **自动主窗口**：按“已触顶/已用 ≥100% → 最早可靠耗尽 → 最低剩余”选择，同级 `5H > WK > EXTRA`。
- **percentage 永远是剩余**：缺失显示 `—`；无可靠 ETA 保持克制占位，不用 0% 冒充。

### 🔌 三来源适配 · 一次一个来源
- **OpenCode**：读 OpenCode Go 官方 usage（`rolling/weekly/monthly → 5H/WK/30D`）或本机 OpenCode 服务 `/api/experimental/usage/limits`；真机 LIVE 实测来源。
- **Claude Code**：Host 适配器读 statusline `rate_limits.five_hour/seven_day`。
- **Codex**：Host 适配器读 rollout `token_count.rate_limits`。
- 不合并不同来源；`opencode stats --json` 只作本机估算 `local_estimate`，不进主环 / 告警 / 剩余%结论。

### 🫧 诚实状态机
| 状态 | 触发条件 | 画面 |
| --- | --- | --- |
| `● LIVE` | 15 s 内收到合法 AVL1 包 | 实心弧 + 端帽 + 呼吸 LIVE 点 |
| `● STALE` | 超过 15 s 无新包（主机关闭 / 推流停止 / 采集失败） | 保留最后真实读数，`~` + 年龄，虚线珠环，无 LIVE 绿 |
| `● DEMO` | **只有从未收到过 LIVE 快照** | 内置样例，明确标 DEMO，不参与告警 |

最后一份真实快照写入设备 NVS：主机离线重启后仍显示 STALE，推流恢复后自动回到 LIVE。

### 🚀 ZERO SWEEP 启动 · NIGHT DIAL 待机
- **ZERO SWEEP（约 1000 ms）**：首帧后完成轨道描出、刻度擦亮、铭牌与主题色探针 420°→120° 归零，再交接真实 MAIN；不显示数据、状态、时间或假进度。任意触摸/AI 键立即跳过并吞掉输入；`reduce_motion` 为 400 ms 静态铭牌硬切；全程无音频/触觉/亮度命令/NVS 写。
- **NIGHT DIAL 软件待机**：纯黑 300° 开环内显示 64 px 本地时钟与余量；60 s 无交互 → FULL（数据不可用直接 SLEEP），+240 s → `aod_enabled` 时 LITE，否则 SLEEP；面朝下 0.8 s → SLEEP。真实 `0x51` 亮度：FULL 30/20%、LITE 20/15%、SLEEP 0%，唤醒恢复用户亮度且不写 NVS。稳态 ≤1 帧/分钟，SLEEP 1 帧纯黑后 0 帧；待机全程静音，触摸/AI 键只唤醒并消费。

### 🧰 完整触控体验
- 主屏轻点 → DETAIL（PULSE / LEDGER / LOG）；下滑 → COMMAND DECK 2×3 指令舱；6 个子页 + ABOUT 手势指南。
- 中/英双语、5 套强调色、大字模式、减弱动效、亮度 20–100、触觉 LIGHT/STANDARD、ES8311 合成提示音（默认 OFF，RELAY/SOFT）、DND 22:00–08:00 与面朝下 DND；16 项偏好写入私有 NVS v2。
- **v2.7 交互打磨**：主屏弧扫状态泄漏修复；触摸预览不再误判 tap、tap 锚定按下坐标、无 0.5–0.6 s 死区、调节区 6 px 中性带、拖动中不触发长按；滑动 settle 为距离自适应 4–7 tick 速度感知 Hermite；统一 4 tick 淡出与尾帧截断；SLEEP 按下即醒 + 微淡入。

### 💻 本机 Host Bridge + Web 控制台 2.7
- `host_supervisor` 常驻管理本机 Web 控制台（默认 `127.0.0.1:8791`）与 `push_service`（4 s 心跳；子进程退出自动重启）；可选 Windows 当前用户登录自启。
- 离线单页控制台：实时 SVG 预览、设备真实截图、5H/WK/30D 窗口卡、远程切页/切窗、16 项偏好表单与预设、Agents 面板（仅本机 OpenCode）、推送服务启停与日志尾、`/design` 设计实验室。无 CDN、无外链、无凭据读取。
- 可选的 **AGENT DECK 语音链路**：读取本机 OpenCode 顶层会话（S1–S4），按住 AI 键经 ES8311 录音（+24 dB），Host `AgentWorker` 默认本机离线转写（Hex Qwen3-ASR CLI 或 Windows SAPI zh-CN；显式设置 `TOKEN_DIAL_ASR_MODEL` 才启用云端转写），发送文本并显示语音叠层。

---

## 🏗 架构

```mermaid
flowchart LR
    subgraph HOST["本机（凭证只留这里）"]
        direction TB
        SRC["OpenCode Go usage<br>Claude statusline<br>Codex rollout"] --> ADAPT["Host Bridge 适配器<br>归一化只读快照"]
        ADAPT --> PUSH["push_service<br>4 s 心跳"]
        ADAPT --> WEB["本地 Web 控制台<br>127.0.0.1:8791"]
        ADAPT --> AGENT["AgentWorker（可选）<br>离线转写 → OpenCode 会话"]
    end

    subgraph DEVICE["ESP-Mosaico · ESP32-S31 · 480×480 AMOLED"]
        direction TB
        RPC["ESP-Iris RPC 0x2001/1<br>64 B AVL1 包（校验/状态机）"] --> UI["MAIN / DETAIL / HUB / AGENTS<br>ZERO SWEEP · NIGHT DIAL"]
        UI --> NVS["私有 NVS v2<br>16 项偏好 + 最后真实快照"]
    end

    PUSH -->|"USB High-Speed"| RPC
    DEVICE -. "只显示真实数据/状态" .-> USER["桌边一眼读取"]
```

**协议与诚实规则**：OpenCode / Bridge 之间只传输白名单字段的归一化快照；设备侧 15 s 过期判定、状态显示与 NVS 保留都在固件内完成。固件不发起网络请求，不加载外部素材/字体/脚本。

---

## 🚀 快速开始

### 1. 安装固件（设备端）

**要求**：ESP-Mosaico（ESP32-S31，480×480 AMOLED 触控），Vibe Mode **0.2+**（本项目实测 0.5.1）。

- **社区下载**：在 Mosaico 社区软件详情页下载 IDEA，按页面提示安装。
- **本地安装（本仓库实测方式）**：使用官方 ESP-Iris CLI：

```powershell
python mosaico.py iris system-update --bundle token_dial-system-update.irisfw --device-id <id>
```

> 安装会替换设备上的系统应用分区，请先备份重要数据（含 `/nand` 中的个人文件与规则）；安装期间不要断开 USB。

### 2. 启动 Host Bridge（让设备进入 LIVE）

需要 Windows（实测环境）、Python **3.12**（仅标准库，无需 `pip install`）、包含 `mosaico.py` 的 ESP-Mosaico workspace、ESP-Iris Gateway 与 USB 连接的设备。

```powershell
cd D:\Mosaico\token_dial\bridge

# 推荐：常驻管理 Web 控制台 127.0.0.1:8791 + push_service 心跳
python -m av_bridge.host_supervisor

# 可选：注册当前用户登录自启（生成隐藏的 TokenDialHost.vbs）
powershell -ExecutionPolicy Bypass -File scripts\register_startup.ps1
```

- 推送服务默认 `--source opencode --interval 4`（心跳必须 <15 s）；约 4 s 后设备进入 `● LIVE`。
- 单独启动 Web 控制台：`python -m av_bridge.webui --project projects/token_dial --workspace D:\Mosaico\agent_vane_ws`（默认 `127.0.0.1:8765`；可加 `--port 8791`）。
- 停止推送 >15 s → `● STALE`（保留最后真实读数）；从未收到 LIVE 的设备才显示 `● DEMO`。

### 3. 数据源配置

| 来源 | 输入 / 采集 | 状态 |
| --- | --- | --- |
| **OpenCode** | 本机 OpenCode 登录 + OpenCode Go 额度；`opencode_live` 优先本机服务 `/api/experimental/usage/limits`，失败回退官方 usage | ✅ 真机 LIVE 已实测 |
| **Claude Code** | statusline JSON 的 `rate_limits.five_hour` / `rate_limits.seven_day` → `claude_statusline.json` → `--source claude` | 适配器 / 文件链路已验证；未做真机真实账号端到端 |
| **Codex** | rollout JSONL 中最新有效 `token_count` / `rate_limits` → `codex_rollout.jsonl` → `--source codex` | 适配器 / 文件链路已验证；未做真机真实账号端到端 |

- 凭证只留主机：OpenCode 默认读取 `%USERPROFILE%\.local\share\opencode\auth.json` 的 `opencode-go` 条目，或环境变量 `OPENCODE_API_KEY`；不打印、不落日志、不进快照/设备。
- 三来源一次只显示一个活动来源，不合并数据。

### 4. 本机 Web 控制台

浏览器打开 `http://127.0.0.1:8791/`（默认仅绑定回环；非回环必须显式 `--allow-remote`，无认证，不建议暴露到不可信网络）。页面完全离线，无 CDN / 外链 / 外部字体；不读取/展示/记录任何 API key、cookie 或 token。

### 5. 操作方式

| 操作 | 效果 |
| --- | --- |
| 轻点主屏表盘 | 进入 DETAIL 详情（PULSE / LEDGER / LOG） |
| 主屏左右滑动 | 切换窗口：5H / WK / 30D |
| 主屏下滑 | 打开 COMMAND DECK 指令舱 |
| 指令舱轻点磁贴 | 进入子页；子页点行选中，点右侧「+ / −」或横向滑动调整，左上角返回 |
| 轻点 AI 键 | 进入 AGENT DECK（已在其中则切换选中会话 S1–S4） |
| 按住 AI 键说话 | 录音并发送到当前选中的 OpenCode 会话（需本机 OpenCode 服务与 Host AgentWorker） |
| 无操作 60 s | 进入 NIGHT DIAL FULL（数据不可用则直接 SLEEP） |
| 再无操作 240 s | `aod_enabled` 开 → LITE；关 → SLEEP |
| 设备面朝下 0.8 s | 进入 SLEEP（`face_dnd` 开时）；翻回正面或触摸唤醒 |
| 待机中触摸 / 按 AI 键 | 仅唤醒并消费本次输入，恢复进入待机前的页面；无提示音/触觉 |
| 启动动画中触摸 / 按 AI 键 | 立即跳过启动并吞掉该次输入；释放后再操作生效 |

**手动预览 NIGHT DIAL**：`COMMAND DECK → 系统 → 电源模式` 行，点「+ / −」或左右滑动切换 `常亮 / 微光 (FULL) / 息屏显示 (LITE) / 睡眠`。手动预览不会自动切换；无真实快照时按规则标 DEMO/SAMPLE。

---

## ✅ 验证记录

**v2.7.0（2027-01-01 构建并真机验证）** — 证据目录 `evidence/firmware/v2.7/`，实现说明 `docs/polish-v2.7.md`。

| 层 | 检查 | 结果 |
| --- | --- | --- |
| 真机 | boot/standby 专项（启动、待机三态、日夜亮度、SLEEP、唤醒、偏好恢复） | **24/24 PASS** |
| 真机 | `qa_v20`（MAIN 5H/WK/30D、DETAIL PULSE、AGENTS、STALE→LIVE、语音叠层） | **20/20 PASS** |
| 真机 | `qa_v21`（NVS 保留最后真实快照：重启后 STALE，推流恢复 LIVE） | **8/8 PASS** |
| 真机 | 硬件反馈（触觉 LIGHT/STANDARD、ES8311 提示音、亮度 0x51） | **21/21 PASS** |
| 真机 | DND / 声音门控 | **10/10 PASS** |
| 真机 | 亮度压力（120 次快速切换，无死锁、恢复原偏好） | **120/120 OK** |
| 真机计时 | boot 30 帧 | **平均 25.7 ms / 最大 29.1 ms**（33.3 ms 预算内） |
| Host | `verify_v27`（呼吸、动画泄漏、手势、settle、淡出、待机唤醒） | **17/17 PASS** |
| Host | `verify_firmware` + 模型契约 | **9/9 PASS**，**495 checks** |
| Host | `verify_boot_standby` / `verify_standby_frames` | **20/20** / **15/15 PASS** |
| 静态 | 契约 `verify_v06_contracts --strict` / UI assets | **22/22 PASS** / 0 errors（5 既有 warnings） |
| Bridge | 单元测试（WebUI 2.7、安全/CSP/静态） | **322 tests OK** |

- 固件版本：`2.7.0`；app `2.7.0`，WebUI `2.7`，`crash_count=0`。
- 发布产物：`token_dial-system-update.irisfw`，**1,574,567 B**，SHA-256 `2420E15CA64FF8A19EE2AB45C929AAF26B19EBC5DE7103172B2C11B2BA5D85B2`。
- 官方发布 ZIP：`release/token-dial-v2.7.0-release.zip`（27 文件，`project validate` valid，version `2.7.0`）。
- 复现命令：`python tools\verify_v27.py` 等 `tools/` 下脚本（主机/静态测试均不需要设备；设备测试脚本位于 `evidence/firmware/v2.7/device/`）。

<details>
<summary><b>v2.7 主要修复与性能说明（点击展开）</b></summary>

- 修复 MAIN 弧扫 8 tick 内切屏后 `s_anim.animating` 卡死导致全机 30 Hz 矢量重绘与页缓存失效（Host 场景 60/60 → 20/60 空闲提交帧）。
- 页缓存拆为静态底图 + 10 Hz 动态叠加层（LIVE 点 + 主弧端帽），恢复 MAIN / DETAIL 2 s smoothstep 呼吸（150 tick 12 值 / 50–51 次变化；v2.6 为 4 值 / 7 次）。
- 手势状态机重写：预览 sticky，tap 锚定按下坐标，移除 15 tick 点击上限，调节区 6 px 中性带，对角滑动主轴判定；长按触觉与 tap 区分（72%/70 ms vs 60%/40 ms）。
- 滑动 settle 改为 4–7 tick 速度感知 Hermite（回弹 4 tick smoothstep）；转场淡出统一 4 tick/alpha100 + alpha<12 截断，消除 RGB565 尾帧跳变；SLEEP 触摸按下即醒 + 2 tick 微淡入。
- 设计打磨：lens 指示器 9×5 px 胶囊 + 4 px 点、填充式状态 chip、AI 胶囊 48×24、PULSE/LOG 页脚间距、STOP 危险色、SYSTEM/ABOUT 版本统一 v2.7.0、DND 图标 16×16、PAIR 准确提示。
- 仍留待 v2.8：重置倒计时秒级整页刷新、HUB/子页缓存扩展、弧扫局部圆环重绘、邻页 prewarm 峰值（偶发 69–84 ms）、0x51 亮度异步写入。
</details>

---

## 🔐 隐私与安全

- **凭证只留主机**：OpenCode 凭证仅在 Host 端采集器放入请求头；不打印、不落日志、不进快照、不进设备。
- **设备不存提示词与日志**：只保存 16 项偏好（私有 NVS v2 + CRC32）与最近一份 AVL1 真实快照（NVS，用于重启显示 STALE）。ABOUT 固定隐私句：`额度在这里，凭证留在主机。`
- **快照白名单**：Host 归一化快照只包含协议白名单字段；不转发原始 payload 或未知敏感字段。
- **估算隔离**：`opencode stats --json` 只以 `source="local_estimate"` 出现在 LEDGER，不进入主环 / ETA / 告警 / 剩余%结论。
- **WebUI 仅回环**：默认只监听 `127.0.0.1`；非回环必须显式 `--allow-remote` 并打印无认证警告；离线资产，无 CDN/外链，CSP `default-src 'self'`。
- **无外部遥测/上传**：Host 仅在 OpenCode 采集时访问本机 OpenCode 服务或官方 usage 端点；不上传 prompts、日志、设备截图或会话内容。
- **许可证**：仓库根 `LICENSE` 为 Apache License 2.0；源码文件头 `SPDX-License-Identifier: Apache-2.0`；字体 Rajdhani / JetBrains Mono / Noto Sans SC 为 SIL OFL 1.1（`assets/fonts/*OFL.txt`）。

---

## ⚠️ 诚实边界

- **不是面板级 AOD**：NIGHT DIAL FULL/LITE/SLEEP 是软件待机（纯黑稀疏帧 + 已验证 `0x51` 亮度 + 帧门控）。CO5300 面板级 AOD（`0x39`）、局部刷新、`0x28+0x10` 熄屏与 MCU 睡眠**未接入、未验证**；`0x51=0%` 不等同已证明熄屏或最低电流，不宣称续航/电流/烧屏时长。
- **自动待机的部分路径未做真机长稳**：真机已验证启动、手动 FULL/LITE/SLEEP 日夜亮度、STALE 18 s、AI 键唤醒、60 s 自动 DIM 与触摸唤醒；自动 300 s → LITE/SLEEP、STALE >30 min 回退、面朝下睡眠由模型与 Host harness 覆盖，未做真机 5 分钟等待与翻面动作实测；10 分钟 2 px 像素移位为既有规则。
- **物理 AI 按键未人工验证**：真机验证经官方 RPC 注入逻辑路径；实际手指按压手感、去抖与长按录音未验收。真实 ASR 端到端（Hex CLI / SAPI / 可选云端转写）未做人工验收。
- **电池与充电未接入**：BQ27220 电量/充电状态未接入固件；SYSTEM “演示电量”只影响显示演示值，不代表真实电量计。
- **配对页为演示**：PAIR 子页展示固定 `123 456` 与等待配对状态，未接入 mosaico.ai 真实账号配对/绑定流程。
- **Claude Code / Codex 未做真机端到端**：两者通过 Host 适配器与文件/样例/注入链路验证；真机 LIVE 实测来源为 OpenCode Go 官方 usage。
- **自适应提示音**：`adaptive_chime` 偏好已保存/读取，但未实现声学自适应算法；提示音仍为固定 RELAY/SOFT 合成音。

---

## 🧱 仓库结构

```text
token_dial/
├── README.md              # 本文件（发布/项目说明）
├── CHANGELOG.md           # 版本更新记录
├── LICENSE                # Apache License 2.0
├── firmware/token_dial/   # 固件源码快照（ESP-IDF ESP32-S31 / Raylib Lite）
├── bridge/                # Host Bridge（适配器、daemon、push_service、WebUI、/design）
├── tools/                 # 验证、QA、静态契约、字体/图标/发布素材构建脚本
├── assets/                # 字体与 OFL 许可、品牌资源
├── design/                # 设计规格、品牌资产、各版本视觉记录
├── docs/                  # 设计/研究/实现文档与发布说明
├── evidence/              # 真机/Host 验证证据、截图、构建哈希
├── release/               # 发布素材、设备展示资源、官方 release ZIP
└── prototype/, mock/      # 早期交互原型与 Mock（历史设计资料）
```

### 开发者：构建与测试

```powershell
# Host / 静态验证（token_dial 根目录）
python -X utf8 tools\verify_v27.py
python -X utf8 tools\verify_firmware.py
python -X utf8 tools\verify_boot_standby.py
python -X utf8 tools\verify_standby_frames.py
python -X utf8 tools\verify_v06_contracts.py --strict --skip-ui-assets
python -X utf8 tools\verify_ui_assets.py

# Bridge 单元测试（bridge/ 目录）
python -X utf8 -m unittest discover -s tests

# 固件构建（包含 mosaico.py 的 workspace；官方工具链）
python mosaico.py game build --project projects/token_dial --target iris

# 官方发布包（需要 workspace CLI 与已构建 .irisfw）
python mosaico.py project package --project D:\Mosaico\token_dial --output release\token-dial-v2.7.0-release.zip
python mosaico.py project validate release\token-dial-v2.7.0-release.zip --json
```

- 发布包具体 staging 说明与浏览器草稿记录见 `docs/release-v2.7.md`；完整 v2.7 证据见 `evidence/firmware/v2.7/README.md`。
- 不修改 `homing/`、`desk_clock/`、`esp-mosaico-claw/`、`submodule/esp-mosaico-utils/`、NVS 布局/协议或 Desk 启动规则。
- 真机验证只使用官方 `python mosaico.py iris ...` CLI 与本地 WebUI HTTP；不直接调用 esptool/串口。

---

<a id="english-summary"></a>

## English Summary

**Token Dial · Quota Compass** is a desktop AI coding quota gauge built for
ESP-Mosaico (ESP32-S31, 480×480 AMOLED touch display). It shows the 5H, WK and
30D quota windows from Claude Code, Codex and OpenCode as a 300° open ring:
large remaining percentage, status chip, reset countdown, weekly segmented bar
and detail screens. A local Host Bridge (Python 3.12, standard library only)
reads read-only snapshots and sends 64-byte `AVL1` packets over official
ESP-Iris RPC (`0x2001/1`, 4 s heartbeat). The device reports `LIVE`, falls back
to `STALE` with the last real reading (`~` and age) after 15 s, and only shows
`DEMO` before any real snapshot has ever arrived. The last real snapshot is
kept in NVS, so a host-offline reboot still shows `STALE`.

v2.7.0 (verified on device on 2027-01-01) fixes the MAIN arc-animation state
leak, splits page cache into a static base plus a 10 Hz live overlay for smooth
2 s breathing, rewrites touch gesture precedence (preview never becomes a tap,
press-anchored hits, no 500–600 ms dead zone, neutral adjust gutter, long press
suppressed while dragging), adds distance-adaptive 4–7 tick velocity-aware
settle, unifies 4-tick fade veils with a sub-12 quantization cutoff, wakes SLEEP
on touch press with a subtle fade, and polishes lens dots, status chips, AI
pill, detail footers, STOP danger color, version strings, DND glyph and pair
hint. Boot timing is measured per frame: 30-frame boot averages 25.7 ms with
29.1 ms max (within the 33.3 ms budget).

Verified on the v2.7.0 device: boot/standby 24/24, `qa_v20` 20/20, `qa_v21`
8/8, hardware feedback 21/21, DND/sound 10/10, brightness stress 120/120;
host/static: `verify_v27` 17/17, `verify_firmware` 9/9 (495 model checks),
`verify_boot_standby` 20/20, `verify_standby_frames` 15/15, contracts 22/22,
UI assets 0 errors / 5 existing warnings, Bridge 322 tests OK.

Privacy: credentials stay on the host; the firmware stores no prompts, logs,
session titles or API keys; only 16 preferences and the last real AVL1 snapshot
live on the device. The local web console binds to loopback by default, serves
offline assets only and never reads or returns credentials.

Honest boundaries: NIGHT DIAL is software standby using the verified `0x51`
brightness path; panel-level CO5300 AOD (`0x39`), partial refresh, `0x28+0x10`
display-off and MCU sleep are not integrated or verified. Physical AI-key
presses, real ASR end-to-end, BQ27220 battery gauge, pairing flow and real-account
Claude Code/Codex end-to-end live data are not verified. See the Chinese
sections above and `docs/polish-v2.7.md` for full details.

**License**: Apache-2.0 (`LICENSE`). Bundled fonts: Rajdhani, JetBrains Mono,
Noto Sans SC under SIL OFL 1.1 (`assets/fonts/*OFL.txt`).
**Creator / repo**: Agent Vane · https://github.com/Arothurk/Agent-Vane
