# Token Dial · 配额罗盘（ESP-Mosaico 桌面 AI 配额仪表）

> 当前发布版本：**v2.7.0**（2027-01-01 构建并真机验证）。
> 一台放在桌面的 AI 编码配额仪表：**还剩多少，一眼知道。 / Know your runway.**
> ESP-Mosaico（ESP32-S31，480×480 AMOLED 触控屏）· 固件离线运行 · 凭证只留主机。

## 项目简介

Token Dial（配额罗盘）把 Claude Code、Codex、OpenCode 三个编码智能体来源的 **5H / WK / 30D** 额度窗口，呈现为一块 300° 余量开环：大号剩余百分比、状态胶囊、重置倒计时、WK 分段条和窗口详情。放在桌边，用余光就能读完，不必常开网页仪表盘。

数据链路：本机 **Host Bridge**（Python 3.12，仅标准库）采集并归一化只读快照 → 官方 **ESP-Iris RPC**（service `0x2001` method 1，64 字节 `AVL1` 包，默认 4 s 心跳）→ 设备校验后显示 `● LIVE`。15 s 无新包即保留最后真实读数并标记 `● STALE`（`~` 与年龄），只有从未收到过 LIVE 快照才显示 `● DEMO`；最后一份真实快照保存在设备 NVS，主机离线重启仍显示 STALE。**额度在这里，凭证留在主机。**

## v2.7.0 更新亮点

- **交互修复**：修复 MAIN 弧扫期间切屏后状态卡住导致的 30 Hz 全屏矢量重绘；重写触摸状态机（预览不误判 tap、tap 使用按下坐标、无 0.5–0.6 s 点击死区、调节区增加中性带、拖动中不触发长按）；滑动 settle 改为距离自适应 4–7 tick 速度感知 Hermite 曲线；转场淡出统一为 4 tick/alpha100 并去掉 RGB565 尾帧回跳；SLEEP 触摸按下即唤醒并带 2 tick 柔和微淡入。
- **画面与性能**：页缓存拆分为“静态底图 + 10 Hz 动态叠加层”，恢复 MAIN/DETAIL 的 2 s smoothstep 呼吸（LIVE 点与主弧端帽）；boot 30 帧实测平均 25.7 ms / 最大 29.1 ms（33.3 ms 预算内）；补齐 boot/standby 逐帧计时日志。
- **设计打磨**：MAIN lens 指示器改为 9×5 px 胶囊 + 4 px 点；状态胶囊改为填充式；AI 胶囊放大为 48×24 px；DETAIL/LOG 底部与返回胶囊留出清晰间距；AGENTS STOP 改为危险色并补充中文提示；SYSTEM/ABOUT 版本统一为 `v2.7.0`；NIGHT DIAL DND 图标放大为 16×16；PAIR 底部提示改为准确的配对说明。
- **本地 Web 控制台 2.7**：清理旧版文案，`/design` 更新为 v2.7。

## 功能特点

- **三窗口余量开环**：主屏 300° 开环 + 大号剩余百分比，支持 5H / WK / 30D 切换；状态胶囊（巡航 / 收油 / 收尾 / 停火）、重置倒计时与 WK 分段条；百分比一律表示剩余；无可靠 ETA 不使用 0% 冒充；主窗口按已触顶/最早可靠耗尽/最低剩余自动选择。
- **三来源适配，一次一个来源**：OpenCode（OpenCode Go 官方 usage 或本机 OpenCode 服务）、Claude Code（statusline `rate_limits.five_hour/seven_day`）、Codex（rollout `token_count.rate_limits`）。不合并来源数据；`opencode stats --json` 仅作本机估算（`local_estimate`），不进入主环、告警或剩余%结论。
- **LIVE / STALE / DEMO 诚实状态**：15 s 无新 AVL1 包进入 STALE 并保留最后真实读数（`~` + 年龄），不再回退假 DEMO；仅从未收到 LIVE 才显示 DEMO；NVS 保留最后真实快照，重启后离线直接显示 STALE，恢复推送后回到 LIVE。
- **ZERO SWEEP 归零扫针启动**：首帧后约 1000 ms 完成轨道描出、刻度擦亮、铭牌与主题色探针 420°→120° 归零，交接真实 MAIN；不显示数据、状态、时间或假进度；任意触摸/AI 键立即跳过并吞掉输入；`reduce_motion` 为 400 ms 静态铭牌硬切；全程无音频/触觉/亮度命令/NVS 写。
- **NIGHT DIAL 夜航罗盘软件待机**：纯黑 300° 开环内显示 64 px 本地时钟与余量，FULL 含 WK/30D 与 RESET。60 s 无交互进入 FULL（数据不可用直接 SLEEP），再过 240 s 在 `aod_enabled` 开启时进入 LITE，否则 SLEEP；面朝下 0.8 s 直接 SLEEP。真实 `0x51` 亮度：FULL 日间 ≤30% / 夜间 20%、LITE 20/15%、SLEEP 0%；唤醒恢复用户亮度且不写 NVS；稳态 ≤1 帧/分钟，SLEEP 1 帧纯黑后 0 帧；待机触摸/AI 键仅唤醒并消费输入。
- **触控多屏与设置**：主屏轻点进 DETAIL（PULSE / LEDGER / LOG；LEDGER/LOG 在 LIVE 下明确标 `NOT LIVE`）；下滑打开 COMMAND DECK 2×3 指令舱；6 个子页 + 关于/手势指南；中/英双语、5 套强调色、大字模式、减弱动效、亮度 20–100、触觉 LIGHT/STANDARD、ES8311 合成提示音（默认 OFF，RELAY/SOFT）、DND 22:00–08:00 与面朝下 DND；16 项偏好写入私有 NVS v2。
- **本机 Host Bridge 与 Web 控制台**：`host_supervisor` 常驻管理 `127.0.0.1:8791` 控制台与 `push_service` 心跳并自动重启子进程；支持 Windows 当前用户登录自启。离线单页控制台含实时预览、设备真实截图、三窗口数据、远程切页/切窗、16 项偏好表单与预设、Agents 面板、推送服务启停与 `/design` 设计实验室；无 CDN、无外链、无凭据读取。
- **可选的 AGENT DECK 语音链路**：读取本机 OpenCode 顶层会话（最多 4 个，S1–S4），按住 AI 键经 ES8311 录音（+24 dB），Host `AgentWorker` 默认本机离线转写（Hex Qwen3-ASR CLI 或 Windows SAPI zh-CN；显式设置 `TOKEN_DIAL_ASR_MODEL` 才启用云端转写），发送文本并显示语音叠层。物理 AI 键未经人工按压验证。

## 操作方式

| 操作 | 效果 |
| --- | --- |
| 轻点主屏表盘 | 进入 DETAIL 详情（PULSE / LEDGER / LOG 三标签） |
| 主屏左右滑动 | 切换窗口：5H / WK / 30D |
| 主屏下滑 | 打开 COMMAND DECK 指令舱（显示 / 声音 / 触觉 / 专注 / 系统 / 配对设备） |
| 指令舱轻点磁贴 | 进入对应子页；子页点行选中，点右侧「+ / −」或左右滑动调整，点左上角返回 |
| 轻点 AI 键 | 进入 AGENT DECK（已在其中则切换选中会话 S1–S4） |
| 按住 AI 键说话 | 录音并发送到当前选中的 OpenCode 会话（需本机 OpenCode 服务与 Host AgentWorker） |
| 无操作 60 s | 进入 NIGHT DIAL 待机 FULL（数据不可用时直接 SLEEP） |
| 再无操作 240 s | `aod_enabled` 开启 → LITE；否则 → SLEEP |
| 设备面朝下 0.8 s | 进入 SLEEP（`face_dnd` 开启时）；翻回正面或触摸唤醒 |
| 待机中触摸 / 按 AI 键 | 仅唤醒并消费本次输入，恢复进入待机前的页面，不误触、不录音、无提示音/触觉 |
| 启动动画中触摸 / 按 AI 键 | 立即跳过启动并吞掉该次输入；释放后再操作生效 |

## 安装与使用指南

### 1. 安装固件

- 设备要求：ESP-Mosaico（ESP32-S31，480×480 AMOLED 触控），Vibe Mode **0.2 及以上**（真机实测环境为 Vibe Mode 0.5.1）。官方 `.irisfw` 附件需 Vibe Mode 0.2+。
- 社区安装：在 Mosaico 社区软件详情页下载 IDEA 并按页面提示安装。
- 本地安装（本项目实测方式）：使用官方 ESP-Iris 工具执行：

  ```powershell
  python mosaico.py iris system-update --bundle token_dial-system-update.irisfw --device-id <id>
  ```

- 安装会替换设备上的系统应用分区，请先备份重要数据（含 `/nand` 中的个人文件与规则）；安装期间不要断开 USB。

### 2. 主机端：启动 Host Bridge（让设备进入 LIVE）

主机端需要 Windows（实测环境）、Python **3.12**（仅标准库，无需 `pip install`），并准备包含 `mosaico.py` 的 ESP-Mosaico workspace、ESP-Iris Gateway 与 USB 连接的设备。

```powershell
cd D:\Mosaico\token_dial\bridge
# 常驻方式（推荐）：同时管理本机 Web 控制台 127.0.0.1:8791 与 push_service 心跳
python -m av_bridge.host_supervisor
# 可选：注册当前用户登录自启（生成隐藏的 TokenDialHost.vbs）
powershell -ExecutionPolicy Bypass -File scripts\register_startup.ps1
```

- 推送服务默认 `--source opencode --interval 4`（心跳间隔必须小于 15 s）；设备约每 4 s 收到一份 `AVL1` 后保持 `● LIVE`。
- 停止推送超过 15 s，设备进入 `● STALE` 并保留最后真实读数；只有从未收到过 LIVE 的设备才显示 `● DEMO`。
- 单独运行 Web 控制台：`python -m av_bridge.webui --project projects/token_dial --workspace D:\Mosaico\agent_vane_ws`（默认 `127.0.0.1:8765`；端口占用可加 `--port 8791`）。

### 3. 数据源配置

- **OpenCode（真机已验证的实时来源）**：本机 OpenCode 已登录并具备 OpenCode Go 额度。凭证只留主机，默认读取 `%USERPROFILE%\.local\share\opencode\auth.json` 的 `opencode-go` 条目，或环境变量 `OPENCODE_API_KEY`；`opencode_live` 优先请求本机 OpenCode 服务，失败再回退官方 usage 端点。未登录/无订阅/401/403/429/字段缺失时不会伪造 0% 或沿用其它来源。
- **Claude Code**：适配器读取 statusline JSON 的 `rate_limits.five_hour` / `rate_limits.seven_day`；将本机数据保存为 `claude_statusline.json` 放在输入目录，使用 `--source claude --input-dir <dir>` 生成/推送；Bridge 不读取也不保存 Claude Code 凭证。
- **Codex**：读取 rollout JSONL 中最新有效 `token_count` / `rate_limits` 记录（`codex_rollout.jsonl`），使用 `--source codex`；损坏/缺失数据不会造数，失败保留已有有效快照。
- **说明**：三来源一次只显示一个活动来源，不合并数据；Claude Code / Codex 为适配器与文件输入链路，未在真机上用真实账号做端到端复验；真机 LIVE 实测为 OpenCode Go 真实额度。

### 4. 本机 Web 控制台

- 浏览器打开 `http://127.0.0.1:8791/`（默认仅绑定回环地址；非回环必须显式传 `--allow-remote`，无认证，不建议在不可信网络使用）。
- 功能：顶栏状态（DEVICE / DATA / SERVICE）、实时 SVG 预览、设备真实截图、5H/WK/30D 窗口卡、远程切页/切窗、16 项偏好表单与预设、Agents 面板、推送服务 Start/Stop 与日志尾、`/design` 设计实验室。
- 控制台不读取、不展示、不记录任何 API key / cookie / token；所有静态资源离线提供，无 CDN/外链。

### 5. 待机与唤醒（NIGHT DIAL）· 手动预览

- 自动待机：60 s 无触摸/AI 键输入 → NIGHT DIAL FULL（数据不可用则直接 SLEEP）；再过 240 s → `aod_enabled` 开启则 LITE，关闭则 SLEEP；`face_dnd` 开启时面朝下 0.8 s 直接 SLEEP。
- 唤醒：任意触摸或按 AI 键唤醒并恢复进入待机前的页面；本次输入只用于唤醒，不触发点击/滑动/录音；无提示音与触觉。SLEEP 状态触摸按下即唤醒。
- 手动预览：`COMMAND DECK → 系统 → 电源模式` 行，点右侧「+ / −」或左右滑动切换 `常亮 (ACTIVE) / 微光 (DIM/FULL) / 息屏显示 (AOD/LITE) / 睡眠 (SLEEP)`；手动预览不会自动切换，触摸/AI 键唤醒回到 SYSTEM 页。
- 亮度：ACTIVE 使用用户亮度（20–100）；FULL 日间 30% / 夜间 20%；LITE 20% / 夜间 15%；SLEEP 0%；唤醒恢复用户亮度；待机不写 NVS。
- 边界：NIGHT DIAL 是**软件待机**，不是面板级 AOD；面板级 CO5300 AOD（`0x39`）、局部刷新、`0x28+0x10` 熄屏与 MCU 睡眠未接入；`0x51=0%` 不等同已证明熄屏或最低功耗，不宣称续航或电流数值。

## 适配与当前版本

- **当前发布版本**：Token Dial **v2.7.0**（2027-01-01 构建并真机验证）
- **目标设备**：ESP-Mosaico（ESP32-S31，16 MiB Flash，480×480 AMOLED 触控屏）
- **最低 Vibe Mode 版本**：0.2.0（官方要求；真机实测 Vibe Mode 0.5.1）
- **v2.7.0 验证记录**：
  - 真机：boot/standby 专项 **24/24**、`qa_v20` **20/20**、`qa_v21` **8/8**、硬件反馈 **21/21**、DND/声音 **10/10**、亮度压力 **120/120**（恢复原偏好、无死锁）；app `2.7.0`，`crash_count=0`，WebUI `2.7`。
  - Host/静态：`verify_v27` **17/17**、`verify_firmware` **9/9**（模型契约 495 checks）、`verify_boot_standby` **20/20**、`verify_standby_frames` **15/15**、静态契约 **22/22**、UI 资源 0 errors / 5 既有 warnings、Bridge **322 tests OK**。
  - 真机 boot 计时：普通 30 帧平均 **25.7 ms**、最大 **29.1 ms**（33.3 ms 预算内）；待机单帧约 4–14 ms。
- **发布包**：`token_dial-system-update.irisfw`，**1,574,567 B**，SHA-256 `2420E15CA64FF8A19EE2AB45C929AAF26B19EBC5DE7103172B2C11B2BA5D85B2`。

## 运行要求与兼容性

**设备端**
- ESP-Mosaico（ESP32-S31，480×480 AMOLED，ESP-Iris USB 连接）。
- Vibe Mode **0.2+**（官方 `.irisfw` 要求；实测 0.5.1）。
- 固件离线运行：无外部素材、无 CDN、无网络请求；字体 Rajdhani / JetBrains Mono / Noto Sans SC（SIL OFL 1.1）随包编译。
- 可选硬件能力：ES8311 音频、触觉马达、BMI270 IMU（面朝下睡眠）；BQ27220 电量计未接入（电量行为演示）。

**主机端（可选 LIVE 推送、Web 控制台、语音需要）**
- Windows（实测环境）；官方 `mosaico.py` CLI 与 ESP-Iris Gateway；ESP-Mosaico workspace 与 USB 连接设备。
- Python **3.12**（Host Bridge 仅用标准库；Node.js 不是依赖）。
- OpenCode 登录并具 OpenCode Go 额度可用于实时额度；Agents 面板/语音链路需本机 OpenCode 服务运行。
- Claude Code / Codex 仅在需要对应来源时提供 statusline / rollout 数据文件；Bridge 不读取其凭证。
- 本机 Web 控制台默认 `127.0.0.1:8791` 或 `127.0.0.1:8765`；设备需 USB + Gateway 在线。

## 隐私与安全

- **凭证只留主机**：OpenCode 凭证仅在 Host 端采集器放入请求头，不打印、不落日志、不进快照、不进设备；`auth.json` 或 `OPENCODE_API_KEY` 不要贴到终端记录、截图、issue 或 git。
- **设备不存提示词与日志**：固件不保存 API key、提示词、项目名、邮箱、会话标题或原始响应；只保存 16 项偏好（私有 NVS v2 + CRC32）与最近一份 AVL1 真实快照（NVS，用于重启显示 STALE）。ABOUT 页固定隐私句：`额度在这里，凭证留在主机。`
- **快照白名单字段**：Host 归一化快照只包含协议白名单字段；不转发上游原始 payload 或未知敏感字段。
- **OpenCode 估算隔离**：`opencode stats --json` 只以 `source="local_estimate"` 出现在 LEDGER 估算，不进入主环、ETA、告警或剩余%结论。
- **固件离线**：固件不发起网络请求，不加载外部素材/字体/脚本；Web 控制台无 CDN、无外链、无外部字体、无 `eval` / `innerHTML`，CSP `default-src 'self'`。
- **WebUI 仅回环**：默认只绑定 `127.0.0.1`；非回环必须显式 `--allow-remote` 并无认证，不建议暴露到不可信网络。
- **不发起外部遥测/上传**：Host 仅在 OpenCode 采集时访问本机 OpenCode 服务或官方 usage 端点；不上传 prompts、日志或会话内容。
- **许可证**：仓库根 `LICENSE` 为 Apache License 2.0；源码 SPDX 标注；字体为 SIL OFL 1.1（`assets/fonts/*OFL.txt`）。

## 已知限制与诚实边界

- **不是面板级 AOD**：NIGHT DIAL 的 FULL/LITE/SLEEP 是软件待机（纯黑稀疏帧 + 已验证的 `0x51` 亮度 + 帧门控）。CO5300 面板级 AOD（`0x39`）、局部刷新、`0x28+0x10` 熄屏与 MCU 睡眠**未接入、未验证**；`0x51=0%` 不等同已证明熄屏/最低电流，不宣称续航、电流或烧屏时长。
- **自动待机部分路径未做真机长稳**：真机已验证启动、手动 FULL/LITE/SLEEP 日夜亮度、STALE 18 s、AI 键唤醒、60 s 自动 DIM 与触摸唤醒；自动 300 s → LITE/SLEEP、STALE >30 min 回退、面朝下睡眠由模型与 Host 覆盖，未做真机长等待/翻面实测；10 分钟 2 px 移位为既有规则。
- **物理 AI 按键未人工验证**：真机验证经官方 RPC 注入逻辑路径；实际手指按压手感、去抖与长按录音未验收。真实 ASR 端到端（Hex CLI / SAPI / 可选云端转写）未做人工验收。
- **电池与充电未接入**：BQ27220 电量/充电状态没有接入固件；SYSTEM 中“演示电量”只影响显示演示值，不代表真实电量计接入。
- **配对页为演示**：PAIR 子页展示固定 `123 456` 与等待配对状态，未接入 mosaico.ai 真实账号配对/绑定流程。
- **Claude Code / Codex 未做真机端到端**：两者通过 Host 适配器与文件/样例/注入链路验证，真机 LIVE 实测来源为 OpenCode Go 官方 usage；不声称三来源均已在真机端到端验证。
- **自适应提示音**：`adaptive_chime` 偏好已保存与读取，但未实现声学自适应算法；提示音仍为固定 RELAY/SOFT 合成音。
- **性能边界**：v2.7 修复 MAIN 弧扫状态泄漏与主屏呼吸缓存退化并补齐 boot/standby 逐帧计时；但 8 tick 主弧扫仍为 30 Hz 全屏矢量，预取邻页仍有偶发 ~70 ms 峰值，重置倒计时秒级整页刷新与其它屏幕缓存扩展尚未完成（列为 v2.8 候选）。

## 仓库、许可与链接

- 项目代号：**Agent Vane**（Token Dial / 配额罗盘）
- GitHub：https://github.com/Arothurk/Agent-Vane
- 许可证：Apache-2.0（仓库根 `LICENSE`）；字体 Rajdhani / JetBrains Mono / Noto Sans SC 为 SIL OFL 1.1（`assets/fonts/*OFL.txt`）
- 实现说明：`docs/polish-v2.7.md`；完整验证证据：`evidence/firmware/v2.7/`
