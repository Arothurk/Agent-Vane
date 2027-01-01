# Token Dial · 配额罗盘（ESP-Mosaico 桌面 AI 配额仪表）

> **v2.7.0**（2027-01-01 构建并真机验证）· 项目代号 **Agent Vane**
> 一台放在桌面的 AI 编码配额仪表：**还剩多少，一眼知道。 / Know your runway.**
> ESP-Mosaico（ESP32-S31，480×480 AMOLED 触控）· 固件离线运行 · 凭证只留主机

**Token Dial（配额罗盘）** 把 Claude Code、Codex、OpenCode 三个编码智能体来源的
**5H / WK / 30D** 额度窗口，呈现为一块 300° 余量开环：大号剩余百分比、状态胶囊、
重置倒计时、WK 分段条和窗口详情。放在桌边，用余光就能读完，不必常开网页仪表盘。

数据链路：本机 **Host Bridge**（Python 3.12，仅标准库）采集并归一化只读快照 →
官方 **ESP-Iris RPC**（service `0x2001` method 1，64 字节 `AVL1` 包，默认 4 s 心跳）→
设备校验后显示 `● LIVE`。15 s 无新包即保留最后真实读数并标记 `● STALE`（`~` 与年龄），
只有从未收到过 LIVE 快照才显示 `● DEMO`；最后一份真实快照保存在设备 NVS，主机离线重启
仍显示 STALE。**额度在这里，凭证留在主机。 / Quota here. Credentials stay home.**

---

## v2.7.0 更新亮点

- **交互修复**：修复 MAIN 弧扫期间切屏后状态卡住导致的 30 Hz 全屏矢量重绘；
  重写触摸状态机（预览不误判 tap、tap 使用按下坐标、无 0.5–0.6 s 点击死区、
  调节区增加中性带、拖动中不触发长按）；滑动 settle 改为距离自适应 4–7 tick
  速度感知 Hermite 曲线；转场淡出统一为 4 tick/alpha100 并去掉 RGB565 尾帧回跳；
  SLEEP（含手动预览）触摸按下即唤醒，并带 2 tick 柔和微淡入。
- **画面与性能**：页缓存拆分为“静态底图 + 10 Hz 动态叠加层”，恢复 MAIN/DETAIL 的
  2 s smoothstep 呼吸（LIVE 点与主弧端帽），不再退化为 1 Hz 方波；boot/standby
  独立逐帧计时日志（`av_boot: perf`、`av_standby: frame ... us=`），boot 30 帧
  实测平均 25.7 ms / 最大 29.1 ms（33.3 ms 预算内）。
- **设计打磨**：MAIN lens 指示器放大为 9×5 px 胶囊 + 4 px 点；状态胶囊改为填充式；
  AI 胶囊放大为 48×24 px；DETAIL/LOG 底部留白与返回胶囊不再贴边；AGENTS STOP
  改为危险色并补充中文提示；SYSTEM 与 ABOUT 版本统一为 `v2.7.0`；NIGHT DIAL DND
  图标放大为 16×16；PAIR 底部提示改为准确的配对说明。
- **本地 Web 控制台 2.7**：清理旧版可见文案，`/design` 设计页更新为 v2.7 状态；
  Bridge 单元测试 322 项通过。

完整实现说明：`docs/polish-v2.7.md`；验证证据：`evidence/firmware/v2.7/`。

---

## 功能特点

- **三窗口余量开环**：主屏 300° 开环 + 大号剩余百分比，支持 5H / WK / 30D 切换；
  状态胶囊（巡航 / 收油 / 收尾 / 停火）、重置倒计时与 WK 分段条。百分比一律表示剩余；
  无可靠 ETA 时保持克制的占位显示，不用 0% 冒充剩余。主窗口按“已触顶/已用 ≥100% →
  最早可靠耗尽 → 最低剩余”自动选择，同级 `5H > WK > EXTRA`。
- **三来源适配，一次一个来源**：OpenCode（OpenCode Go 官方 usage
  `rolling/weekly/monthly → 5H/WK/30D`，或本机 OpenCode 服务
  `/api/experimental/usage/limits`）、Claude Code（statusline
  `rate_limits.five_hour/seven_day`）、Codex（rollout `token_count.rate_limits`）。
  不合并不同来源数据；`opencode stats --json` 仅作本机估算（`local_estimate`），
  不进入主环、告警或剩余%结论。
- **LIVE / STALE / DEMO 诚实状态**：15 s 无新 AVL1 包进入 STALE 并保留最后真实读数
  （`~` + 年龄），不再回退假 DEMO；仅从未收到 LIVE 才显示 DEMO。NVS 保留最后真实
  快照，重启后离线直接显示 STALE，恢复推送后回到 LIVE。
- **ZERO SWEEP 归零扫针启动**：首帧后约 1000 ms 完成轨道描出、刻度擦亮、铭牌与
  主题色探针 420°→120° 归零，交接真实 MAIN；不显示数据、状态、时间或假进度；
  任意触摸/AI 键立即跳过并吞掉输入；`reduce_motion` 为 400 ms 静态铭牌硬切；
  全程无音频/触觉/亮度命令/NVS 写。
- **NIGHT DIAL 夜航罗盘软件待机**：480×480 纯黑 300° 开环内显示 64 px 本地时钟
  与余量，环下 WK/30D 与 RESET（LITE 省略次窗与 RESET）。60 s 无交互进入 FULL
  （数据不可用直接 SLEEP），再过 240 s（总 300 s）在 `aod_enabled` 开启时进入 LITE，
  否则 SLEEP；面朝下 0.8 s 直接 SLEEP。真实 `0x51` 亮度：FULL 日间 ≤30% / 夜间 20%、
  LITE 20/15%、SLEEP 0%，唤醒恢复用户亮度，不写 NVS。稳态 ≤1 帧/分钟，SLEEP 1 帧
  纯黑后 0 帧；触摸/AI 键仅唤醒并消费输入，待机全程静音。
- **触控多屏与设置**：主屏轻点进详情（PULSE / LEDGER / LOG；PULSE 显示 5H/WK/30D 卡
  与燃烧率，LEDGER/LOG 在 LIVE 下明确标 `NOT LIVE`，不作账单或历史结论）；下滑打开
  COMMAND DECK 2×3 指令舱；6 个子页 + 关于/手势指南；中/英双语、5 套强调色、大字模式、
  减弱动效、亮度 20–100、触觉 LIGHT/STANDARD、ES8311 合成提示音（默认 OFF，
  RELAY/SOFT，音量 20–100）、DND 22:00–08:00 与面朝下 DND；16 项偏好写入私有 NVS v2。
- **本机 Host Bridge 与 Web 控制台**：`host_supervisor` 常驻管理本机 Web 控制台
  （默认 `127.0.0.1:8791`）与 `push_service` 心跳并自动重启子进程；支持 Windows
  当前用户登录自启（隐藏 `TokenDialHost.vbs`）。离线单页控制台含实时预览、真实设备
  截图、三窗口数据、远程切页/切窗、16 项偏好表单与预设、Agents 面板（仅本机 OpenCode）、
  推送服务启停与 `/design` 设计实验室；无 CDN、无外链、无凭据读取。
- **可选的 AGENT DECK 语音链路**：读取本机 OpenCode 顶层会话（最多 4 个，S1–S4），
  按住 AI 键经 ES8311 录音（+24 dB），Host 端 `AgentWorker` 默认使用本机离线转写
  （Hex Qwen3-ASR CLI 或 Windows SAPI zh-CN；仅显式设置 `TOKEN_DIAL_ASR_MODEL`
  才启用云端转写），再把文本发送到所选会话并显示语音叠层。物理 AI 键未人工按压验证，
  真实 ASR 端到端尚未验收。

---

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
| 再无操作 240 s（总计 300 s） | `aod_enabled` 开启 → LITE；否则 → SLEEP |
| 设备面朝下 0.8 s | 进入 SLEEP（`face_dnd` 开启时）；翻回正面或触摸唤醒 |
| 待机中触摸 / 按 AI 键 | 仅唤醒并消费本次输入，恢复进入待机前的页面，不误触、不录音、无提示音/触觉 |
| 启动动画中触摸 / 按 AI 键 | 立即跳过启动并吞掉该次输入；释放后再操作生效 |

---

## 使用指南

### 1. 安装固件

- 设备要求：ESP-Mosaico（ESP32-S31，480×480 AMOLED 触控），Vibe Mode **0.2 及以上**
  （官方 `.irisfw` 附件要求；本项目真机实测环境为 Vibe Mode 0.5.1）。
- 方式 A（社区）：在 Mosaico 社区软件详情页下载 IDEA 并按页面提示安装。
- 方式 B（本地 `.irisfw`，本项目实测方式）：使用官方 ESP-Iris 工具执行
  `system-update` 安装 `token_dial-system-update.irisfw`：

  ```powershell
  python mosaico.py iris system-update --bundle token_dial-system-update.irisfw --device-id <id>
  ```

- 安装会替换设备上的系统应用分区，请先备份重要数据（含 `/nand` 中的个人文件与规则）；
  安装期间不要断开 USB。

### 2. 首次启动与主屏

- 上电后出现 ZERO SWEEP 归零扫针启动（约 1 s；`reduce_motion` 为 0.4 s）。
  启动不显示任何数据或假进度，随后进入真实 MAIN：未连接主机时首次显示 `● DEMO` 样例；
  收到真实快照后显示 `● LIVE`。
- 主屏顶栏固定 `TOKEN DIAL // 01` 与状态点（`● LIVE` / `● STALE` / `● DEMO`）；
  环内显示来源与主窗口（如 `OPENCODE · 5H`），大号数字为剩余百分比，下方为重置倒计时
  与 WK 分段条。
- 若长时间无真实快照，设备显示 `● STALE` 并保留最后真实读数（带 `~` 与年龄），
  不会用假数据覆盖。

### 3. 主机端：启动 Host Bridge（让设备进入 LIVE）

主机端需要 Windows（实测环境）、Python **3.12**（仅标准库，无需 `pip install`），
并准备包含 `mosaico.py` 的 ESP-Mosaico workspace、ESP-Iris Gateway 与 USB 连接的设备。

```powershell
cd D:\Mosaico\token_dial\bridge
# 常驻方式（推荐）：同时管理本机 Web 控制台 127.0.0.1:8791 与 push_service 心跳
python -m av_bridge.host_supervisor
# 可选：注册当前用户登录自启（生成隐藏的 TokenDialHost.vbs）
powershell -ExecutionPolicy Bypass -File scripts\register_startup.ps1
```

- 推送服务默认 `--source opencode --interval 4`（心跳间隔必须小于 15 s）；
  设备约每 4 s 收到一份 `AVL1` 后保持 `● LIVE`。
- 停止推送后超过 15 s，设备进入 `● STALE` 并保留最后真实读数；只有从未收到过 LIVE
  的设备才显示 `● DEMO`。
- 单独运行 Web 控制台（不常驻守护）：
  `python -m av_bridge.webui --project projects/token_dial --workspace D:\Mosaico\agent_vane_ws`
  （默认 `127.0.0.1:8765`；端口占用时可加 `--port 8791`）。
- 单独运行心跳：`python -m av_bridge.push_service --source opencode --interval 4
  --project projects/token_dial --workspace <workspace> --device-id <id>`。

### 4. 数据源配置

- **OpenCode（真机已验证的实时来源）**：本机 OpenCode 已登录并具备 OpenCode Go 额度。
  凭证只留主机，默认读取 `%USERPROFILE%\.local\share\opencode\auth.json` 的
  `opencode-go` 条目，或在 auth 文件不存在时读取环境变量 `OPENCODE_API_KEY`；
  `opencode_live` 优先请求本机 OpenCode 服务
  `http://127.0.0.1:<port>/api/experimental/usage/limits`，失败再回退官方
  `https://opencode.ai/inference/go/v1/usage`。未登录/无订阅/401/403/429/字段缺失时
  不会伪造 0% 或沿用其它来源。
- **Claude Code**：由适配器读取 statusline JSON 的 `rate_limits.five_hour` /
  `rate_limits.seven_day`。将本机数据保存为 `claude_statusline.json` 放在输入目录，
  使用 `python -m av_bridge.live --source claude --input-dir <dir> --out out`
  生成归一化快照，再以 `push_service --source claude --input-dir <dir> ...` 推送。
  Bridge 自身不读取也不保存 Claude Code 凭证。
- **Codex**：读取 rollout JSONL 中最新有效 `token_count` / `rate_limits` 记录
  （`codex_rollout.jsonl`），命令同上（`--source codex`）。损坏/缺失数据不会造数，
  失败保留已有有效快照。
- **说明**：以上三来源一次只显示一个活动来源，不合并数据；Claude Code / Codex 为
  适配器与文件输入链路，未在真机上用真实账号做端到端复验；真机 LIVE 实测为
  OpenCode Go 真实额度。`/design` 设计可视化页（`http://127.0.0.1:8791/design`）
  为概念分镜与规则对照，不连接设备、不读写偏好，不是设备遥测。

### 5. 本机 Web 控制台

- 浏览器打开 `http://127.0.0.1:8791/`（默认仅绑定回环地址 `127.0.0.1`；
  非回环地址必须显式传 `--allow-remote`，无认证，不建议在不可信网络使用）。
- 功能：顶栏状态（DEVICE / DATA / SERVICE）、实时 SVG 预览、设备真实截图
  （`Capture screenshot`）、5H/WK/30D 窗口卡、远程切页/切窗、16 项偏好表单
  （Apply / Reload / Reset defaults / Focus·Showcase·Night 预设）、Agents 面板
  （仅本机 OpenCode 会话）、推送服务 Start/Stop 与日志尾、`/design` 设计实验室。
- 控制台不读取、不展示、不记录任何 API key / cookie / token；所有静态资源离线提供，
  无 CDN/外链。

### 6. 触摸、AI 键与语音（可选）

- 触摸：轻点表盘进详情；左右滑动切换 5H/WK/30D；下滑开指令舱；左上角返回箭头回上一级；
  详情标签与 HUB 磁贴均可直接点选。
- AI 键：轻点进入 AGENT DECK；按住说话（长按录音，松开发送到选中会话）；启动动画中只跳过
  启动；待机中只唤醒并消费输入（长按也不录音、不进 AGENT DECK）。
- 语音链路可选：需要本机 OpenCode 服务（state 文件
  `~/.local/state/opencode/service.json` 或 `TOKEN_DIAL_OPENCODE_STATE`）；
  `push_service --source opencode` 默认启用 AgentWorker（可用 `--no-agent-deck` 或
  `TOKEN_DIAL_AGENT_DECK=0` 关闭）。转写默认本机离线（Hex Qwen3-ASR CLI 或
  Windows SAPI zh-CN），仅当显式设置 `TOKEN_DIAL_ASR_MODEL=providerID/modelID`
  时才调用本机 OpenCode 的转写端点。Host 日志只记录事件与计数，不记录转写文本、音频或凭据。
- 重要边界：物理 AI 按键尚未经人工手指按压验证（真机验证采用官方 RPC 注入逻辑路径）；
  真实 ASR 端到端未验收。

### 7. 待机与唤醒（NIGHT DIAL）· 恢复手动预览

- 自动待机：60 s 无触摸/AI 键输入 → NIGHT DIAL FULL（数据不可用则直接 SLEEP）；
  再过 240 s（总 300 s）→ `aod_enabled` 开启则 LITE，关闭则 SLEEP；`face_dnd` 开启时
  面朝下 0.8 s 直接 SLEEP。
- 唤醒：任意触摸或按 AI 键唤醒并恢复进入待机前的页面；本次输入只用于唤醒，不触发
  点击/滑动/录音；无提示音与触觉。SLEEP 状态触摸按下即唤醒。
- 手动预览 NIGHT DIAL：`COMMAND DECK → 系统 → 电源模式` 行，点右侧「+ / −」或左右滑动
  切换 `常亮 (ACTIVE) / 微光 (DIM/FULL) / 息屏显示 (AOD/LITE) / 睡眠 (SLEEP)`；
  手动预览不会自动切换，触摸/AI 键唤醒回到 SYSTEM 页。无真实快照时预览按规则标注
  DEMO/SAMPLE，不画 LIVE 环。
- 亮度：ACTIVE 使用用户亮度（20–100）；FULL 日间 30% / 夜间 20%；LITE 20% / 夜间 15%；
  SLEEP 0%；唤醒恢复用户亮度；待机不写 NVS。
- 边界：NIGHT DIAL 是**软件待机**，不是面板级 AOD；面板级 CO5300 AOD（`0x39`）、
  局部刷新、`0x28+0x10` 熄屏与 MCU 睡眠未接入；`0x51=0%` 不等同已证明熄屏或最低功耗，
  不宣称续航或电流数值。

### 8. 常见现象

| 现象 | 说明 / 处理 |
| --- | --- |
| 设备显示 `● DEMO` | 尚未收到过真实 LIVE 快照。启动 `host_supervisor` 或 `push_service` 并确认设备 USB 在线、数据源有效后恢复 LIVE；DEMO 是样例，不参与告警 |
| 设备显示 `● STALE` | 超过 15 s 没有新包（主机关闭/推流停止/采集失败）；设备保留最后真实读数，恢复推送后回到 LIVE |
| 设备一直 `● STALE` 且日志显示 `sent=error` | 查看 Web 控制台 SERVICE 日志尾或 `push_service` 输出；检查 OpenCode 登录/额度（`missing_credentials` / `unauthorized` / `rate_limited`）、Gateway 与设备连接；不要同时运行多个 `push_service` 实例 |
| 等待时屏幕变黑（SLEEP） | 60 s 进入 FULL、再 240 s 进入 LITE 或 SLEEP；触摸或按 AI 键即可唤醒并恢复原页面 |
| Web 控制台 `/api/prefs` 或 RPC 错误 | 确认设备固件为 v2.7+ 且设备在线；旧固件不支持 0x2001/2/3/4 |

---

## 适配与当前版本

- **当前发布版本**：Token Dial **v2.7.0**（2027-01-01 构建并真机验证）
- **目标设备**：ESP-Mosaico（ESP32-S31，16 MiB Flash，480×480 AMOLED 触控屏）
- **最低 Vibe Mode 版本**：0.2.0（官方要求；真机实测 Vibe Mode 0.5.1）
- **屏幕**：480 × 480
- **v2.7.0 验证记录**：
  - 真机：boot/standby 专项 **24/24**、`qa_v20` **20/20**、`qa_v21` **8/8**、
    硬件反馈 **21/21**、DND/声音 **10/10**、亮度压力 **120/120**（恢复原偏好、无死锁）；
    app `2.7.0`，`crash_count=0`，WebUI `2.7`。
  - Host/静态：`verify_v27` **17/17**、`verify_firmware` **9/9**（模型契约 495 checks，
    gesture replay 3 场景通过）、`verify_boot_standby` **20/20**、
    `verify_standby_frames` **15/15**、静态契约 **22/22**、UI 资源 0 errors / 5 既有
    warnings（CJK 白名单 0 违规、0 missing glyph）、Bridge **322 tests OK**。
  - 真机 boot 计时：普通 30 帧平均 **25.7 ms**、最大 **29.1 ms**（33.3 ms 预算内）；
    待机单帧约 4–14 ms。
- **v2.7.0 发布包**：`token_dial-system-update.irisfw`，**1,574,567 B**，
  SHA-256 `2420E15CA64FF8A19EE2AB45C929AAF26B19EBC5DE7103172B2C11B2BA5D85B2`；
  目标应用 `token_dial.bin` 2,666,368 B，SHA-256
  `8387491E39BC96B1574247B7885B07C7ADFF54E2CBA2DA4CEF257F16F3250B0C`。
- **v2.6.0 历史发布包**：`token_dial-system-update.irisfw`，1,572,158 B，
  SHA-256 `0D8AFA25818DD6C0243CCAFC4EE0BE47CE894D8E6151224B4CB0378F06F762C7`。

---

## 运行要求与兼容性

**设备端**
- ESP-Mosaico（ESP32-S31，480×480 AMOLED，ESP-Iris USB 连接）。
- Vibe Mode **0.2+**（官方 `.irisfw` 要求；实测 0.5.1）。
- 固件离线运行：无外部素材、无 CDN、无网络请求；字体 Rajdhani / JetBrains Mono /
  Noto Sans SC（SIL OFL 1.1）随包编译。
- 可选硬件能力：ES8311 音频（提示音/录音）、触觉马达、BMI270 IMU（面朝下睡眠）——
  均为内置外设；BQ27220 电量计未接入（电量行为演示）。

**主机端（可选 LIVE 推送、Web 控制台、语音需要）**
- 操作系统：Windows（PowerShell 示例，真机实测环境）；官方 `mosaico.py` CLI 与
  ESP-Iris Gateway。
- Python **3.12**（Host Bridge 仅用标准库，无需 `pip install`；如缺失 `jsonschema`
  则跳过可选 schema 校验，不影响运行）。
- Node.js **不是** Host Bridge 的依赖；仅在 OpenCode CLI 或其它本机工具自身需要时安装。
- ESP-Mosaico workspace（含 `mosaico.py`，默认 `D:\Mosaico\agent_vane_ws`）与已连接
  USB 设备。
- OpenCode：使用 OpenCode 实时额度需本机 OpenCode 登录并具 OpenCode Go 额度；
  使用 Agents 面板 / 语音链路需本机 OpenCode 服务运行（本机接口
  `~/.local/state/opencode/service.json` 或 `TOKEN_DIAL_OPENCODE_STATE`）。
- Claude Code / Codex：仅在需要对应来源时提供本机 statusline / rollout 数据文件
  （`claude_statusline.json` / `codex_rollout.jsonl`）；不强制安装，Bridge 不读取其凭证。
- 本机 Web 控制台：默认回环端口 `127.0.0.1:8791`（`host_supervisor` 常驻）或
  `127.0.0.1:8765`（单独 `python -m av_bridge.webui`）；只读 daemon 默认
  `127.0.0.1:8765`；`--allow-remote` 仅用于可信局域网临时调试（无认证）。
- 设备需在线（USB + Gateway）才能接收推送、截图、远程偏好与 Agents 交互；
  Web 控制台页面在设备离线时仍可打开并给出错误提示。

---

## 隐私与安全

- **凭证只留主机**：OpenCode 凭证（默认 `~/.local/share/opencode/auth.json` 的
  `opencode-go` 条目，或环境变量 `OPENCODE_API_KEY`）仅在 Host 端采集器放入请求头，
  不打印、不落日志、不进快照、不进设备。`auth.json` 或 `OPENCODE_API_KEY` 不要贴到
  终端记录、截图、issue 或 git。
- **设备不存提示词与日志**：固件不保存 API key、提示词、项目名、邮箱、会话标题或原始
  响应；只保存 16 项偏好（私有 NVS v2 + CRC32）与最近一份 AVL1 真实快照（NVS，用于
  重启显示 STALE）。ABOUT 页固定隐私句：`额度在这里，凭证留在主机。`
- **快照白名单字段**：Host 归一化快照只包含协议白名单字段（provider、窗口标签/分钟数、
  已用/剩余百分比、reset 时间、ETA/pace、状态、观测时间、序号等）；不转发上游原始
  payload 或未知敏感字段。
- **OpenCode 估算隔离**：`opencode stats --json` 只以 `source="local_estimate"` 出现在
  LEDGER 估算，不进入主环、ETA、告警、主窗口选择或剩余%结论，也不得冒充官方额度。
- **固件离线**：固件不发起网络请求，不加载外部素材/字体/脚本；Web 控制台页面无 CDN、
  无外链、无外部字体、无 `eval` / `innerHTML`，CSP `default-src 'self'`。
- **WebUI 仅回环**：默认只绑定 `127.0.0.1`；非回环必须显式 `--allow-remote` 并打印
  无认证警告；无登录鉴权，不要暴露到不可信网络。所有 `mosaico.py` 调用均为参数列表、
  无 shell；JSON body ≤ 6 KiB；静态资源白名单防路径遍历；请求日志静默；响应不返回原始
  header、CLI 输出或环境变量；日志尾对环境变量值脱敏。
- **不发起外部遥测/上传**：Host 仅在 OpenCode 采集时访问本机 OpenCode 服务或官方
  `opencode.ai` usage 端点；不向任何服务器上传 prompts、日志、设备截图或会话内容；
  Agents 面板只与本机 OpenCode 服务通信，且不返回原始 prompt/异常文本。
- **许可证**：仓库根 `LICENSE` 为 Apache License 2.0；源码文件头标注
  `SPDX-License-Identifier: Apache-2.0`；第三方字体许可见 `assets/fonts/*OFL.txt`。

---

## 已知限制与诚实边界

- **不是面板级 AOD**：NIGHT DIAL 的 FULL/LITE/SLEEP 是软件待机（纯黑稀疏帧 + 已验证的
  `0x51` 亮度 + 帧门控）。CO5300 面板级 AOD（`0x39`）、局部刷新、`0x28+0x10` 熄屏与
  MCU 睡眠**未接入、未验证**；`0x51=0%` 不等同已证明熄屏/最低电流，不宣称续航、电流
  或烧屏时长。
- **自动待机的部分路径未做真机长稳**：真机已验证启动、手动 FULL/LITE/SLEEP 日夜亮度、
  STALE 18 s、AI 键唤醒、60 s 自动 DIM 与触摸唤醒；自动 300 s → LITE/SLEEP、
  STALE >30 min 回退、面朝下睡眠由模型与 Host harness 覆盖，未做真机 5 分钟等待与翻面
  动作实测；10 分钟 2 px 像素移位为既有规则。
- **物理 AI 按键未人工验证**：真机验证经官方 RPC 注入逻辑路径；实际手指按压手感、去抖
  与长按录音未验收。真实 ASR 端到端（Hex CLI / SAPI / 可选云端转写）未做人工验收。
- **电池与充电未接入**：BQ27220 电量/充电状态没有接入固件；SYSTEM 中“演示电量”只影响
  显示演示值，不代表真实电量计接入。
- **配对页为演示**：PAIR 子页展示固定 `123 456` 与等待配对状态，未接入 mosaico.ai 真实
  账号配对/绑定流程。
- **Claude Code / Codex 未做真机端到端**：两者通过 Host 适配器与文件/样例/注入链路验证，
  真机 LIVE 实测来源为 OpenCode Go 官方 usage；不声称三来源均已在真机端到端验证。
- **自适应提示音**：`adaptive_chime` 偏好已保存与读取，但未实现声学自适应算法；提示音
  仍为固定 RELAY/SOFT 合成音。
- **性能边界**：v2.7 修复了 MAIN 弧扫状态泄漏与主屏呼吸缓存退化，并补齐 boot/standby
  逐帧计时；但加载新鲜 LIVE 数据时的 8 tick 主弧扫仍为 30 Hz 全屏矢量；预取邻页仍会
  产生偶发 ~70 ms 峰值（`av_perf max_us`）；重置倒计时秒级整页刷新与其它屏幕缓存
  扩展尚未完成。这些列为后续 v2.8 候选，不影响 v2.7 功能与诚实标注。
- **未声明任何“官方合作/认证”**：本项目为独立 Agent Vane 项目，基于公开的 ESP-Mosaico
  与 ESP-Iris 协议开发。

---

## 开发者：仓库结构、构建与测试

```text
token_dial/
├── README.md                 本文件（发布/项目说明）
├── CHANGELOG.md              版本更新记录
├── LICENSE                   Apache License 2.0
├── firmware/token_dial/      固件源码快照（ESP-IDF ESP32-S31 / Raylib Lite）
├── bridge/                   Host Bridge（适配器、daemon、push_service、WebUI、/design）
├── tools/                    验证、QA、静态契约、字体/图标构建工具
├── assets/                  字体与 OFL 许可、品牌资源
├── design/                   设计规格、品牌资产、各版本视觉记录
├── docs/                     设计/研究/实现文档与 v2.7 变更说明
├── evidence/                 真机/Host 验证证据、截图、构建哈希
├── release/                  发布素材（封面/截图索引）与最终发布包产物
└── prototype/, mock/         早期交互原型与 Mock（历史设计资料）
```

常用命令（在 `D:\Mosaico\token_dial` 下运行）：

```powershell
# Host / 静态验证
python -X utf8 tools\verify_v27.py
python -X utf8 tools\verify_firmware.py
python -X utf8 tools\verify_boot_standby.py
python -X utf8 tools\verify_standby_frames.py
python -X utf8 tools\verify_v06_contracts.py --strict --skip-ui-assets
python -X utf8 tools\verify_ui_assets.py

# Bridge 单元测试（在 bridge/ 下）
python -X utf8 -m unittest discover -s tests

# 固件构建（在包含 mosaico.py 的 workspace；官方工具链）
python mosaico.py game build --project projects/token_dial --target iris

# 发布包（需要 workspace 的官方 CLI 与已构建 .irisfw）
python mosaico.py project package --project D:\Mosaico\token_dial --output release\token-dial-v2.7.0-release.zip
python mosaico.py project validate release\token-dial-v2.7.0-release.zip --json
```

- 固件代码不修改 `homing/`、`desk_clock/`、`esp-mosaico-claw/`、
  `submodule/esp-mosaico-utils/`、NVS 布局/协议或 Desk 启动规则。
- 真机验证只使用官方 `python mosaico.py iris ...` CLI 与本地 WebUI HTTP；
  不直接调用 esptool/串口。
- 完整 v2.7 测试证据见 `evidence/firmware/v2.7/`；发布准备清单见
  `evidence/firmware/v2.7/README.md` 与 `docs/release-v2.7.md`。

---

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
