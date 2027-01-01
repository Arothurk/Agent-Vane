# Token Dial（配额罗盘）v2.7 发布文案与素材包

> **生成日期**：2027-01-01 · 独立子智能体交付物  
> **输出范围**：仅写入 `D:\Mosaico\agent_vane_ws\evidence\v27-agents\`（本文件 + `publish-assets/`）；未修改公开仓库 `D:\Mosaico\token_dial\`、固件、设备或偏好；未登录/提交 mosaico.ai 表单。  
> **版本口径（重要）**：发布版本文案以 **v2.7 待发布** 为主；所有已验证的功能、数字与截图都来自 **v2.6.0（2026-12-26 真机安装与验证）**。v2.7 的具体变更尚未有最终构建与真机证据，本文只用 `[待补]` 模板占位，不编造未实装功能；发布前请用 v2.7 终版证据替换占位并重截关键图。  
> **已核对资料**：`token_dial/README.md`、`docs/polish-v2.6.md`、`docs/design-spec.md`、`docs/DECISIONS.md`、`docs/research-standby-screen.md`、`docs/hardware-fusion.md`、`docs/research-and-copy.md`、`docs/design-visualization.md`、`docs/polish-v2.5.md`、`docs/local-console.md`、`bridge/README.md`、`evidence/firmware/v2.6/`（README、polish、device/final 截图）、`design/design-study/`、`design/polish-v2.6/`；mosaico.ai 公开页：`/zh-hans/publish?type=software`、`/zh-hans/software` 及三个软件详情页（`aPRquuiXzqC7` 日照金山摆件、`QPetn9YYsJ6G` 我的圣诞树 V2、`JvgjxNa6qwuj` Mosaico-Claw）。

---

## 0. 核对要点与事实口径

| 项 | 已核对事实 | 来源 |
| --- | --- | --- |
| 项目 / 仓库 | 项目代号 **Agent Vane**，公开仓库 `https://github.com/Arothurk/Agent-Vane`；首款产品 **Token Dial / 配额罗盘** | README.md 头部；`git remote -v` |
| 当前已验证固件 | **v2.6.0**（2026-12-26 真机安装，`app_version=2.6.0`，`crash_count=0`；最终 boot `14919280185361410216`，安装后 boot `6619294014440398376`） | `docs/polish-v2.6.md`、`evidence/firmware/v2.6/README.md` |
| v2.6 构建产物 | `evidence/firmware/v2.6/build/token_dial-system-update.irisfw`：1,572,158 B，SHA-256 `0D8AFA25818DD6C0243CCAFC4EE0BE47CE894D8E6151224B4CB0378F06F762C7` | `docs/polish-v2.6.md` §4 |
| v2.7 状态 | **待发布 / 正在打磨**；无最终构建、无最终真机证据。`token_dial/` 内暂无 v2.7 文档或固件版本号；`agent_vane_ws/projects/token_dial/version.txt` 仍为 `2.6.0`；`design-audit` 采集的 `14_about.png` 显示 `TOKEN DIAL v2.6.0`（版本归属以主智能体确认为准） | 本地核对（2027-01-01） |
| 已验证基线功能 | 5H/WK/30D 三窗口；Claude Code / Codex / OpenCode 适配器；ESP-Iris RPC `0x2001/1` AVL1 64 B 快照；4 s 默认心跳、15 s 新鲜度；STALE 保留最后真实读数（`~` + 年龄），仅从未收到 LIVE 才 DEMO；NVS 保留快照；ZERO SWEEP 启动；NIGHT DIAL 软件待机 FULL/LITE/SLEEP；真实 `0x51` 亮度 30/20/15/0% 与夜间 DND 调光；触觉/提示音/语音叠层/AGENT DECK；中/英双语；5 accent；本机 Web 控制台 8791 + `host_supervisor`；Apache-2.0 SPDX 文件头 52 处 | README.md、polish-v2.6、bridge/README、local-console.md |
| 诚实边界（不可写成已实现） | 面板级 CO5300 AOD（`0x39`）、局部刷新、`0x28+0x10` 熄屏、MCU 睡眠**未接入**；`0x51=0%` 不等同已证明熄屏/功耗，不宣称续航/电流；物理 AI 键**未人工按压验证**（真机经 RPC 注入逻辑路径）；BQ27220 电池/充电为**演示/未接入**；配对页为**静态演示**；真实 ASR 端到端未验收；Claude Code / Codex 真实账号到设备的端到端 LIVE 未在 v2.6 真机复验（真机 LIVE 实测为 OpenCode Go 官方 usage；Claude/Codex 为适配器 + 文件/样例/注入链路）；自适应提示音（ADAPTIVE CHIME）仅保存偏好 | polish-v2.6 §7、README v2.3–v2.6 边界、bridge/README §3 |
| 隐私口径 | 凭证只留主机（`~/.local/share/opencode/auth.json` 或 `OPENCODE_API_KEY` 等）；固件离线、无外部素材/网络依赖；设备不存提示词/日志/API key；Host 快照仅白名单字段；`opencode stats --json` 仅本地估算（`local_estimate`）不进主环/告警/剩余%；Web 控制台仅绑定回环地址，无 CDN/外链；不上传 prompts/日志；无遥测 | DECISIONS D6/D12、bridge/README、local-console.md §5 |
| 许可证 | 建议 **Apache-2.0**；已核对 52 个源码/文档文件头含 `SPDX-License-Identifier: Apache-2.0`。**注意**：仓库当前未检出根 `LICENSE` 文件，GitHub API 的 `license` 字段为空；发布前建议在仓库根补 `LICENSE`（Apache-2.0 全文）并确认版权人署名 | 本地 `git ls-files` + GitHub API（2027-01-01） |
| 字体许可 | Rajdhani、JetBrains Mono、Noto Sans SC，SIL OFL 1.1，许可文本在 `token_dial/assets/fonts/*OFL.txt` | README §7 |

**搜到的关键诚实口径（文案中必须保持）**：
- 设备对数据状态只说三种：`● LIVE`（15 s 内有合法 AVL1 包）/ `● STALE`（超过 15 s 无新包，保留最后真实读数并显示 `~` 与年龄）/ `● DEMO`（**只有从未收到过 LIVE 快照**才显示内置样例）；不得写“15 s 后自动回 DEMO”。
- NIGHT DIAL 是**软件待机**（FULL/LITE/SLEEP，纯黑稀疏帧 + 真实 `0x51` 亮度 + 帧门控），**不是面板级 AOD**；`aod_enabled` 只控制自动待机进入软件 LITE 档。
- 不写“自检”“校准”“loading”“续航 X 小时”“还能用 X 分钟”“额度快没了”“实时精确计费”“官方合作”等虚假/误导/催促文案；百分比一律是**剩余**；无可靠 ETA 显示 `OUT —`，费用为估算（EST. 非账单）。

---

## 1. mosaico.ai 发布页与软件详情页结构研究

### 1.1 实际发布表单字段（`https://mosaico.ai/zh-hans/publish?type=software`，公开前端文案核对）

| 表单区块 | 字段 / 提示（原文） | 对 Token Dial 的填写要点 |
| --- | --- | --- |
| 类型 | 选择发布类型 → **软件**（`软件 · 分享 Idea`） | 选「软件」 |
| 媒体 | **图片**：支持 JPG / PNG / WebP 图片与 MP4 / WebM / MOV 视频，可拖拽排序，**第一张作为封面** | 至少 6–8 张；顺序见 §5.1；建议首图用主屏 LIVE（或终版封面图） |
| 基本信息 | **标题**（必填）、**简介**（summary，一小段话）、**正文**（Markdown）/ 富文本（二选一） | 标题见 §2.1；简介 ≤120 字；正文用 §2.5 的 Markdown |
| 分类 | **软件分类**（页面已见：游戏娱乐、感知交互、效率工具、摄像应用、智能家居） | 首选 **效率工具**；备选 感知交互（见 §4） |
| 属性 | **开源协议**、**难度**（入门 / 进阶 / 高级） | Apache-2.0（先补 LICENSE）；难度 **进阶** |
| 链接 | **GitHub 项目链接**、**外部链接**（linkName / linkUrl，可多条）、关联本站作品 | GitHub：`https://github.com/Arothurk/Agent-Vane`；外部链接可留空或加 README/文档链接 |
| 固件 | **固件（bin / Iris，二者互斥）**：上传 `.bin` 或上传 Iris 固件；**最多只能附带一种固件文件**；提示：若上传 `.irisfw` 附件，请基于 **Vibe Mode v0.2 以上版本**开发 | 选择 **Iris 固件**，上传 `token_dial-system-update.irisfw`（v2.7 终包；若先发 v2.6 基线则用 §0 的 v2.6 包与 SHA-256） |
| 软件附件 | **软件附件 / 软件工程**：至少上传一个文件（可多个） | 与固件栏协调；可放发布说明/校验和/源码包；不要重复上传同一 `.irisfw` 造成版本歧义（以表单实际校验为准） |
| 其他 | 允许评论；同步到社区；开发者共创计划授权；《项目上传及内容审核规则》《Mosaico 社区发布协议》勾选；**保存草稿 / 预览 / 提交审核** | 按用户意愿勾选；先保存草稿并预览，人工确认后再提交审核 |

> 详情页另有更新日志（changelog）条目管理：字段含 **版本号、标题（中文/英文）、发布日期、更新说明（中文/英文）**。发布前可在软件管理/更新日志处补充 §2.6 / §3.5 的版本条目。

### 1.2 软件详情页常见栏目（从三个公开详情页观察）

- **顶部**：封面/图集轮播（如「1 / 3」页码）、标题 + 6 位应用编号、分类标签（如 感知交互 / 游戏娱乐 / 摄像应用）、`下载 IDEA` / `在线模拟` 按钮、`附件 文件数量 · 下载次数`、一句话简介（summary）。
- **信息栏**：创作者、版本号、创建日期、关注开发者、分享、点赞/浏览/收藏计数。
- **正文区**（随作者 Markdown 变化，日照金山摆件最完整）：`项目简介` → `功能特点`（小标题 + 说明 / 项目符号列表）→ `操作方式`（操作 / 效果两列表格）→ `适配与当前版本`（应用版本、目标设备、最低 Vibe Mode 版本、屏幕、真机采样数据）→ `实现说明`（算法/取舍/已知限制）→ `安装`（社区下载或 `.irisfw` 本地更新）。
- **运行条件**（我的圣诞树 V2）：设备兼容环境、额外依赖（如 Wi-Fi）、上传/固件选择说明、图片来源与验证状态声明。
- **评论区**（`评论（N）`）。

### 1.3 推荐正文结构与风格建议

**推荐正文顺序**（同时满足详情页阅读习惯与审核可核对性）：
1. 项目简介（是什么 / 给谁用 / 数据链路一句话）
2. 功能特点（8 条，事实可验证）
3. 操作方式（表格：操作 → 效果）
4. 使用指南（安装 → 首次启动 → 触摸与 AI 键 → 待机与唤醒 / 恢复 NIGHT DIAL 手动预览 → 本机 Web 控制台与 `push_service` → 三来源数据配置 → 语音与 Agent Deck）
5. 适配与当前版本（硬件、Vibe Mode、已验证数据、v2.6 验证数字、v2.7 状态）
6. 运行要求与兼容性（设备端 + 主机端 + 端口 + 数据源前提）
7. 隐私与安全（凭证、快照白名单、离线固件、回环 WebUI、诊断字段）
8. 已知限制与诚实边界（面板 AOD 未接入、物理 AI 键未人工验证、电池/配对/ASR 等）
9. 更新日志（v2.7 模板 + v2.6 已验证 + 更早版本摘要）
10. 创作者、仓库、许可与字体

**风格建议**：
- **中英双语、中文为主**：标题与短句用中文；设备原生英文微标签（`LIVE` / `STALE` / `DEMO`、`5H` / `WK` / `30D`、`NIGHT DIAL`、`ZERO SWEEP`）保留英文并用 `·` 连接（如 `巡航 CRUISE` 可按界面实际写作 `巡航`）。英文版采用同样结构，用词简洁、现在时、短句。
- **克制专业，像工程仪表说明书**：数字、单位、阈值、端口、限制都写具体；不写“颠覆/赋能/革命性/最强/丝滑/惊艳/无限可能”等营销词；**不用感叹号**；不拟人化催促（“别让 AI 白等”等）；不承诺未测量的功耗/续航/精度；不使用“自检/校准/loading”作为产品行为描述。
- **先限制后功能**：每个“实装/已验证”附近都有对应边界或版本归属；Host 渲染/设计模拟图必须标注“渲染/模拟，非真机截图”；截图中的数值来自真机当时的 OpenCode 真实额度（96% 等），不要写成固定指标。
- **格式**：Markdown 标题层级 ≤3 级；功能点每条 “**短标题**：一句事实 + 边界”；命令使用代码块；表格控制 2–4 列；中英文之间留空格；`5H/WK/30D`、`0x51`、`AVL1`、`127.0.0.1:8791` 用反引号。

---

## 2. 中文文案（可直接粘贴）

### 2.1 标题 / 短副标题 / Tagline（3 组备选，推荐 A）

| 组 | 标题（≤平台标题栏） | 短副标题 | Tagline |
| --- | --- | --- | --- |
| **A（推荐）** | **Token Dial · 配额罗盘** | 一台放在桌面的 AI 编码配额仪表 | **还剩多少，一眼知道。** / Know your runway. |
| B | Token Dial · ESP-Mosaico 配额罗盘 | Claude Code / Codex / OpenCode 额度，余光可见 | **配额在这里，凭证留在主机。** / Quota here. Credentials stay home. |
| C | Token Dial · 桌面配额罗盘 | 5H / WK / 30D 三窗口 · LIVE / STALE / DEMO 诚实状态 | **RUNWAY // 余量开环** — 不催促，只陈述事实。 |

> 推荐 A：标题与官方仓库名一致、短且可搜索；tagline 来自设计基线 `docs/design-spec.md` 的一句话（`还剩多少，一眼知道。/ Know your runway.`），与设备调性一致。  
> 版本标识建议放副标题或正文首行（`v2.7 待发布 · 已验证基线 v2.6.0`），不要塞进标题。

### 2.2 短简介（表单「简介」字段）

**版本 1（推荐，109 字 / ≤120 字）**  
> ESP-Mosaico 桌面 AI 配额罗盘：显示 Claude Code、Codex、OpenCode 的 5H/WK/30D 剩余额度，LIVE / STALE / DEMO 状态诚实；凭证只留主机，固件离线运行。

**版本 2（带版本状态，116 字）**  
> ESP-Mosaico 桌面 AI 配额罗盘：显示 Claude Code、Codex、OpenCode 的 5H/WK/30D 剩余额度，LIVE / STALE / DEMO 状态诚实；凭证只留主机，固件离线。v2.7 待发布。

**版本 3（更短，84 字）**  
> 放在桌面的 ESP-Mosaico 配额仪表：Claude Code、Codex、OpenCode 的 5H/WK/30D 剩余额度，一眼读完；凭证只留主机，固件离线。

**English short summary（193 字符 / ≤200 字符）**  
> Desktop quota gauge for ESP-Mosaico: Claude Code / Codex / OpenCode 5H·WK·30D quota with honest LIVE/STALE/DEMO states on a 480×480 AMOLED. Credentials stay on your host; firmware runs offline.

### 2.3 较长介绍（300–600 字；595 字符，含标点与换行）

Token Dial（配额罗盘）是 Agent Vane 为 ESP-Mosaico（ESP32-S31，480×480 AMOLED）打造的桌面配额仪表。它把 Claude Code、Codex、OpenCode 三个来源的 5H、WK、30D 额度窗口，呈现为 300° 余量开环：大字剩余百分比、重置倒计时、WK 条与状态胶囊，桌边一眼读完，不必常开网页仪表盘。

数据由本机 Host Bridge（Python 3.12，仅标准库）采集归一化快照，经官方 ESP-Iris RPC（0x2001/1，64 字节 AVL1 包，默认 4 s 心跳）推送到设备。设备对数据状态保持诚实：15 s 无新包就保留最后真实读数并标注 STALE（带 ~ 与年龄），只有从未收到 LIVE 才显示 DEMO；最后真实快照写入 NVS，主机离线重启仍显示 STALE。凭证只留主机，设备不存 API key、提示词或日志。

v2.6 已实装并通过真机验证：ZERO SWEEP 归零扫针启动与 NIGHT DIAL 夜航罗盘软件待机（FULL/LITE/SLEEP，60 s 进入 FULL、300 s 转 LITE 或 SLEEP，真实 0x51 亮度与夜间调光），以及触控多屏、指令舱、可选 AGENT DECK 语音链路、中英双语、5 套强调色与本机 Web 控制台。v2.7 待发布。

### 2.4 核心功能特点（8 条）

1. **三窗口余量开环，一眼读完**：主屏以 300° 开环 + 大号数字显示当前窗口剩余百分比（5H / WK / 30D），配状态胶囊（巡航 / 收油 / 收尾 / 停火）、重置倒计时、WK 分段条；左右滑动切换 5H / WK / 30D。主窗口按“已触顶/已用 ≥100% → 最早可靠耗尽 → 最低剩余”自动选择，同级 `5H > WK > EXTRA`；无可靠 ETA 显示 `OUT —`，缺失显示 `—`，绝不拿 0% 冒充剩余。
2. **Claude Code / Codex / OpenCode 三来源**：一次显示一个活动来源，不合并数据。OpenCode 读取本机 OpenCode 服务或 OpenCode Go 官方 usage（`rolling/weekly/monthly → 5H/WK/30D`），真机已验证真实额度持续 LIVE；Claude Code（statusline `rate_limits.five_hour/seven_day`）与 Codex（rollout `token_count.rate_limits`）走 Host 适配器归一化快照。`opencode stats --json` 只作本机估算（`local_estimate`），不进入主环、告警或剩余%结论。
3. **LIVE / STALE / DEMO 诚实状态机**：本机 Host 经官方 ESP-Iris RPC（service `0x2001`，64 B AVL1 包，默认 4 s 心跳）推送快照；15 s 无新包即保留最后真实读数并显示 `● STALE`（`~` 读数 + 年龄），不再回退假 DEMO；只有从未收到 LIVE 才显示 `● DEMO`。最后一份真实快照写入设备 NVS，重启或主机暂时离线仍可直接显示 STALE，恢复推送后回到 LIVE。
4. **ZERO SWEEP 归零扫针启动**：首帧后约 1000 ms（30 tick）完成轨道描出、刻度擦亮、铭牌淡入与主题色探针 420°→120° 归零，再交接真实 MAIN；启动期间不显示任何数据、状态、时间或假进度；任意触摸或 AI 键一下立即跳过并吞掉该次输入；`reduce_motion` 下为 400 ms 静态铭牌硬切；启动全程无声音、无触觉、无亮度命令、无 NVS 写。
5. **NIGHT DIAL 夜航罗盘软件待机**：480×480 纯黑 300° 开环内显示 64 px 本地时钟与余量，环下 WK/30D 与 RESET；60 s 无交互进入 FULL（数据不可用直接 SLEEP），再过 240 s（总 300 s）在 `aod_enabled` 开启时进入精简的 LITE，否则 SLEEP；面朝下 0.8 s 直接 SLEEP。真实 `0x51` 亮度：FULL 日间最高 30%（不超过用户亮度）/ 夜间 20%，LITE 20% / 夜间 15%，SLEEP 0%；夜间 22:00–08:00 显示 DND 图标并调光；唤醒立即恢复用户亮度。稳态 ≤1 帧/分钟，SLEEP 提交 1 帧纯黑后 0 帧；触摸/AI 键只唤醒并消费，不误触、不录音。
6. **完整触控界面与设置**：主屏轻点进详情（PULSE / LEDGER / LOG 三标签；PULSE 显示三窗口卡与燃烧率，LEDGER/LOG 在真实 LIVE 下明确标 `NOT LIVE`，不作账单或历史结论）；下滑打开 COMMAND DECK 2×3 指令舱（显示 / 声音 / 触觉 / 专注 / 系统 / 配对设备）；中/英双语、5 套强调色（SIGNAL / CYAN / AMBER / VIOLET / CORAL）、大字模式、减弱动效、亮度 20–100、触觉 LIGHT/STANDARD、ES8311 合成提示音（默认 OFF，RELAY / SOFT，音量 20–100）、免打扰 22:00–08:00 与面朝下 DND；16 项偏好写入私有 NVS v2。
7. **本机 Host Bridge 与 Web 控制台**：`python -m av_bridge.host_supervisor` 常驻管理本机 Web 控制台（默认 `127.0.0.1:8791`）与 `push_service` 心跳，子进程退出自动重启；可选用登录自启脚本生成隐藏 `TokenDialHost.vbs`。离线单页控制台提供实时预览、真实设备截图、三窗口数据、远程切屏/切窗、16 项偏好表单与预设、Agents 面板（仅本机 OpenCode）、启停自有推送服务和 `/design` 设计实验室；页面无 CDN、无外链、无凭据读取。
8. **可选的 AGENT DECK 语音链路**：连接本机 OpenCode 服务后，设备端 Agent Deck 列出最多 4 个顶层会话（S1–S4，标 running/idle），按住 AI 键经 ES8311 录音（+24 dB），Host 端 `AgentWorker` 默认使用本机离线转写（Hex Qwen3-ASR CLI 或 Windows SAPI zh-CN；仅显式设置 `TOKEN_DIAL_ASR_MODEL` 才启用云端转写），再把文本发送到所选会话，语音叠层显示目标与 SENT/ERROR 状态。物理 AI 键未经人工按压验证，真实 ASR 端到端尚未验收。

### 2.5 正文（Markdown，可整段粘贴到发布表单「正文」）

````markdown
# Token Dial · 配额罗盘（ESP-Mosaico 桌面 AI 配额仪表）

> 当前发布版本：**v2.7（待发布）**。以下功能与验证数据基于已验证的 **v2.6.0**（2026-12-26 真机安装与验证）；v2.7 的最终变更与验证以发布时更新日志为准。

## 项目简介

Token Dial（配额罗盘）是 Agent Vane 为 ESP-Mosaico（ESP32-S31，480×480 AMOLED 触控屏，16 MiB Flash）打造的桌面配额仪表。它把 Claude Code、Codex、OpenCode 三个编码智能体来源的 5H、WK、30D 额度窗口，呈现为一块 300° 余量开环：大号剩余百分比、状态胶囊、重置倒计时、WK 分段条与 5H/WK/30D 三窗口详情，放在桌边用余光就能读完，不必常开网页仪表盘。

数据链路：本机 **Host Bridge**（Python 3.12，仅标准库）采集并归一化只读快照 → 官方 **ESP-Iris RPC**（service `0x2001` method 1，64 字节 `AVL1` 包，默认 4 s 心跳）→ 设备校验后显示 `● LIVE`。15 s 无新包即保留最后真实读数并标记 `● STALE`（`~` 与年龄），只有从未收到过 LIVE 快照才显示 `● DEMO`；最后一份真实快照保存在设备 NVS，主机离线重启仍显示 STALE。

**额度在这里，凭证留在主机。/ Quota here. Credentials stay home.**

## 功能特点

- **三窗口余量开环**：主屏 300° 开环 + 大号剩余百分比，支持 5H / WK / 30D 切换；状态胶囊（巡航 / 收油 / 收尾 / 停火）、重置倒计时与 WK 分段条。百分比一律表示剩余；缺失显示 `—`；无可靠 ETA 显示 `OUT —`。主窗口按“已触顶/已用 ≥100% → 最早可靠耗尽 → 最低剩余”自动选择，同级 `5H > WK > EXTRA`。
- **三来源适配，一次一个来源**：OpenCode（OpenCode Go 官方 usage `rolling/weekly/monthly → 5H/WK/30D`，或本机 OpenCode 服务 `/api/experimental/usage/limits`）、Claude Code（statusline `rate_limits.five_hour/seven_day`）、Codex（rollout `rate_limits`）。不合并不同来源数据；`opencode stats --json` 仅作本机估算（`local_estimate`），不参与主环、告警或剩余%结论。
- **LIVE / STALE / DEMO 诚实状态**：15 s 无新 AVL1 包进入 STALE 并保留最后真实读数（`~` + 年龄），不再回退假 DEMO；仅从未收到 LIVE 才显示 DEMO。NVS 保留最后真实快照，重启后离线直接显示 STALE，恢复推送后回到 LIVE。
- **ZERO SWEEP 归零扫针启动**：首帧后约 1000 ms 完成轨道描出、刻度擦亮、铭牌与主题色探针 420°→120° 归零，交接真实 MAIN；不显示数据、状态、时间或假进度；任意触摸/AI 键立即跳过并吞掉输入；`reduce_motion` 为 400 ms 静态铭牌硬切；全程无音频/触觉/亮度命令/NVS 写。
- **NIGHT DIAL 夜航罗盘软件待机**：480×480 纯黑 300° 开环内显示 64 px 本地时钟与余量，环下 WK/30D 与 RESET（LITE 省略次窗与 RESET）。60 s 无交互进入 FULL；再过 240 s（总 300 s）在 `aod_enabled` 开启时进入 LITE，否则 SLEEP；面朝下 0.8 s 直接 SLEEP。真实 `0x51` 亮度 FULL 最高 30%（不超过用户亮度）/ 夜间 20%、LITE 20/15%、SLEEP 0%（日夜由 22:00–08:00 DND 判定）；唤醒恢复用户亮度，不写 NVS。稳态 ≤1 帧/分钟，SLEEP 1 帧纯黑后 0 帧；触摸/AI 键仅唤醒并消费，待机全程静音。
- **触控多屏与设置**：主屏轻点进详情（PULSE / LEDGER / LOG；PULSE 显示 5H/WK/30D 卡与燃烧率，LEDGER/LOG 在 LIVE 下明确标 `NOT LIVE`，不作账单或历史结论）；下滑打开 COMMAND DECK 2×3 指令舱；6 个子页 + 关于/手势指南；中/英双语、5 套强调色、大字模式、减弱动效、亮度 20–100、触觉 LIGHT/STANDARD、ES8311 合成提示音（默认 OFF，RELAY/SOFT，音量 20–100）、DND 22:00–08:00 与面朝下 DND；16 项偏好写入私有 NVS v2。
- **本机 Host Bridge 与 Web 控制台**：`host_supervisor` 常驻管理 Web 控制台（默认 `127.0.0.1:8791`）与 `push_service` 心跳并自动重启子进程；支持 Windows 当前用户登录自启（隐藏 `TokenDialHost.vbs`）。离线单页控制台含实时预览、真实设备截图、三窗口数据、远程切页/切窗、16 项偏好表单与预设、Agents 面板（仅本机 OpenCode）、推送服务启停与 `/design` 设计实验室。
- **可选的 AGENT DECK 语音链路**：读取本机 OpenCode 顶层会话（最多 4 个，S1–S4），按住 AI 键经 ES8311 录音（+24 dB），Host `AgentWorker` 默认使用本机离线转写（Hex Qwen3-ASR CLI 或 Windows SAPI zh-CN；显式设置 `TOKEN_DIAL_ASR_MODEL` 才允许云端转写），发送到所选会话并显示语音叠层。物理 AI 键未经人工按压验证。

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

## 使用指南

### 1. 安装固件

- 设备要求：ESP-Mosaico（ESP32-S31，480×480 AMOLED 触控），Vibe Mode **0.2 及以上**（官方 `.irisfw` 附件要求；本项目真机实测环境为 Vibe Mode 0.5.1）。
- 方式 A（社区）：在 Mosaico 社区/软件详情页下载 IDEA 并按页面提示安装。
- 方式 B（本地 .irisfw，本项目实测方式）：使用官方 ESP-Iris 工具执行 `system-update` 安装发布包 `token_dial-system-update.irisfw`：
  ```powershell
  python mosaico.py iris system-update --bundle token_dial-system-update.irisfw --device-id <id>
  ```
- 安装会替换设备上的系统应用分区，请先备份重要数据（含 `/nand` 中的个人文件与规则）；安装期间不要断开 USB。

### 2. 首次启动与主屏

- 上电后出现 ZERO SWEEP 归零扫针启动（约 1 s；`reduce_motion` 约 0.4 s）。启动不显示任何数据或假进度，随后进入真实 MAIN：未连接主机时首次显示 `● DEMO` 样例；收到真实快照后显示 `● LIVE`。
- 主屏顶栏固定 `TOKEN DIAL // 01` 与状态点（`● LIVE` / `● STALE` / `● DEMO`）；环内显示来源与主窗口（如 `OPENCODE · 5H`），大号数字为剩余百分比，下方为重置倒计时与 WK 分段条。
- 若长时间无真实快照，设备显示 `● STALE` 并保留最后真实读数（带 `~` 与年龄），不会用假数据覆盖。

### 3. 主机端：启动 Host Bridge（让设备进入 LIVE）

主机端需要 Windows（实测环境）与 Python **3.12**（仅标准库，无需 `pip install`），并准备包含 `mosaico.py` 的 ESP-Mosaico workspace、ESP-Iris Gateway 与 USB 连接的设备。

```powershell
cd D:\Mosaico\token_dial\bridge
# 常驻方式（推荐）：同时管理本机 Web 控制台 127.0.0.1:8791 与 push_service 心跳
python -m av_bridge.host_supervisor
# 可选：注册当前用户登录自启（生成隐藏的 TokenDialHost.vbs）
powershell -ExecutionPolicy Bypass -File scripts\register_startup.ps1
```

- 推送服务默认 `--source opencode --interval 4`（心跳间隔必须小于 15 s）；设备约每 4 s 收到一包 `AVL1` 后保持 `● LIVE`。
- 停止推送后超过 15 s，设备进入 `● STALE` 并保留最后真实读数；只有从未收到过 LIVE 的设备才显示 `● DEMO`。
- 单独运行 Web 控制台（不常驻守护）：`python -m av_bridge.webui --project projects/token_dial --workspace D:\Mosaico\agent_vane_ws`（默认 `127.0.0.1:8765`；端口占用时可 `--port 8791`）。
- 单独运行心跳：`python -m av_bridge.push_service --source opencode --interval 4 --project projects/token_dial --workspace <workspace> --device-id <id>`。

### 4. 数据源配置

- **OpenCode（真机已验证的实时来源）**：本机 OpenCode 已登录并具备 OpenCode Go 额度。凭证只留主机，默认读取 `%USERPROFILE%\.local\share\opencode\auth.json` 的 `opencode-go` 条目，或在 auth 文件不存在时读取环境变量 `OPENCODE_API_KEY`；`opencode_live` 优先请求本机 OpenCode 服务 `http://127.0.0.1:<port>/api/experimental/usage/limits`，失败再回退官方 `https://opencode.ai/inference/go/v1/usage`。未登录/无订阅/401/403/429/字段缺失时不会伪造 0% 或沿用其它来源。
- **Claude Code**：由适配器读取 statusline JSON 的 `rate_limits.five_hour` / `rate_limits.seven_day`。将本机数据保存为 `claude_statusline.json` 放在输入目录，使用 `python -m av_bridge.live --source claude --input-dir <dir> --out out` 生成归一化快照，再以 `push_service --source claude --input-dir <dir> ...` 推送。Bridge 自身不读取也不保存 Claude Code 凭证。
- **Codex**：读取 rollout JSONL 中最新有效 `token_count` / `rate_limits` 记录（`codex_rollout.jsonl`），命令同上（`--source codex`）。损坏/缺失数据不会造数，失败保留已有有效快照。
- **说明**：以上三来源一次只显示一个活动来源，不合并数据；Claude Code / Codex 为适配器与文件输入链路，未在 v2.6 真机上用真实账号做端到端复验；真机 LIVE 实测为 OpenCode Go 真实额度。
- `/design` 设计可视化页（`http://127.0.0.1:8791/design`）为概念分镜与规则对照，不连接设备、不读写偏好，不是设备遥测。

### 5. 本机 Web 控制台

- 浏览器打开 `http://127.0.0.1:8791/`（默认仅绑定回环地址 `127.0.0.1`；非回环地址必须显式加 `--allow-remote`，无认证，不建议在不可信网络使用）。
- 功能：顶栏状态（DEVICE / DATA / SERVICE）、实时 SVG 预览、设备真实截图（`Capture screenshot`）、5H/WK/30D 窗口卡、远程切页/切窗、16 项偏好表单（Apply / Reload / Reset defaults / Focus·Showcase·Night 预设）、Agents 面板（仅本机 OpenCode 会话）、推送服务 Start/Stop 与日志尾、`/design` 设计实验室。
- 控制台不读取、不展示、不记录任何 API key / cookie / token；所有静态资源离线提供，无 CDN/外链。

### 6. 触摸、AI 键与语音（可选）

- 触摸：轻点表盘进详情；左右滑切 5H/WK/30D；下滑开指令舱；左上角返回箭头回上一级；详情标签与 HUB 磁贴均可直接点选。
- AI 键：轻点进入 AGENT DECK；按住说话（长按录音，松开发送到选中会话）；启动动画中只跳过启动；待机中只唤醒并消费输入（长按也不录音、不进 AGENT DECK）。
- 语音链路可选：需要本机 OpenCode 服务（state 文件 `~/.local/state/opencode/service.json` 或 `TOKEN_DIAL_OPENCODE_STATE`）；`push_service --source opencode` 默认启用 AgentWorker（可用 `--no-agent-deck` 或 `TOKEN_DIAL_AGENT_DECK=0` 关闭）。转写默认本机离线（Hex Qwen3-ASR CLI → Windows SAPI zh-CN），仅当显式设置 `TOKEN_DIAL_ASR_MODEL=providerID/modelID` 时才调用本机 OpenCode 的转写端点。Host 日志只记录事件与计数，不记录转写文本、音频或凭据。
- 重要边界：物理 AI 按键尚未经人工手指按压验证（真机验证采用官方 RPC 注入逻辑路径）；真实 ASR 端到端未验收。

### 7. 待机与唤醒（NIGHT DIAL）· 恢复手动预览

- 自动待机：60 s 无触摸/AI 键输入 → NIGHT DIAL FULL（数据不可用则直接 SLEEP）；再过 240 s（总 300 s）→ `aod_enabled` 开启则 LITE，关闭则 SLEEP；`face_dnd` 开启时面朝下 0.8 s 直接 SLEEP。
- 唤醒：任意触摸或按 AI 键唤醒并恢复进入待机前的页面；本次输入只用于唤醒，不触发点击/滑动/录音；无提示音与触觉。
- **手动预览 NIGHT DIAL**：`COMMAND DECK → 系统 → 电源模式` 行，点右侧「+ / −」或左右滑动切换 `常亮 (ACTIVE) / 微光 (DIM/FULL) / 息屏显示 (AOD/LITE) / 睡眠 (SLEEP)`；手动预览不会自动切换，触摸或 AI 键唤醒回到 SYSTEM 页。无真实快照时预览按规则标注 DEMO/SAMPLE，不画 LIVE 环。
- 亮度：ACTIVE 使用用户亮度（20–100）；FULL 日间 30% / 夜间 20%；LITE 20% / 夜间 15%；SLEEP 0%；唤醒恢复用户亮度；待机不写 NVS。
- 边界：NIGHT DIAL 是**软件待机**，不是面板级 AOD；面板级 CO5300 AOD（`0x39`）、局部刷新、`0x28+0x10` 熄屏与 MCU 睡眠未接入；`0x51=0%` 不等同已证明熄屏或最低功耗，不宣称续航或电流数值。

### 8. 常见现象

| 现象 | 说明 / 处理 |
| --- | --- |
| 设备显示 `● DEMO` | 尚未收到过真实 LIVE 快照。启动 `host_supervisor` 或 `push_service` 并确认设备 USB 在线、数据源有效后恢复 LIVE；DEMO 是样例，不参与告警 |
| 设备显示 `● STALE` | 超过 15 s 没有新包（主机关机/推流停止/采集失败）；设备保留最后真实读数，恢复推送后回到 LIVE |
| 设备一直 `● STALE` 且日志显示 `sent=error` | 查看 Web 控制台 SERVICE 日志尾或 `push_service` 输出；检查 OpenCode 登录/额度（`missing_credentials` / `unauthorized` / `rate_limited`）、Gateway 与设备连接；不要同时运行多个 `push_service` 实例 |
| 等待时屏幕变黑（SLEEP） | 60 s 进入 FULL、再 240 s 进入 LITE 或 SLEEP；触摸或按 AI 键即可唤醒并恢复原页面 |
| Web 控制台 `/api/prefs` 报 RPC 错误 | 确认设备固件为 v0.9+（推荐 v2.6+）且设备在线；旧固件不支持 0x2001/2/3/4 |

## 适配与当前版本

- **当前发布版本**：v2.7（待发布，最终固件与验证证据以发布时为准）
- **已验证基线**：Token Dial **v2.6.0**（2026-12-26 安装与真机验证；设备 `app_version=2.6.0`，`crash_count=0`）
- **目标设备**：ESP-Mosaico（ESP32-S31，16 MiB Flash，480×480 AMOLED 触控屏）
- **最低 Vibe Mode 版本**：0.2.0（官方要求；真机实测 Vibe Mode 0.5.1）
- **屏幕**：480 × 480
- **v2.6.0 开发真机验证**：boot/待机专项 **24/24**、`qa_v20` **20/20**、`qa_v21` **8/8**、触觉/声音 **21/21**、DND/声音 **10/10**、亮度压力 **120/120**（恢复原偏好、无死锁）；Host/静态：`verify_firmware` **9/9**（460 checks）、boot **20/20**、待机帧 **15/15**、契约 **22/22**、UI 资源 0 errors / 5 既有 warnings、Bridge **316 tests OK**。以上为 v2.6.0 数据；v2.7 验证完成前不要改写为 v2.7 验证结果。
- **v2.6.0 发布包**：`token_dial-system-update.irisfw`，1,572,158 B，SHA-256 `0D8AFA25818DD6C0243CCAFC4EE0BE47CE894D8E6151224B4CB0378F06F762C7`；v2.7 包与 SHA-256：`[待补]`。

## 运行要求与兼容性

**设备端**
- ESP-Mosaico（ESP32-S31，480×480 AMOLED，ESP-Iris USB 连接）。
- Vibe Mode **0.2+**（官方 `.irisfw` 要求；实测 0.5.1）。
- 固件离线运行：无外部素材、无 CDN、无网络请求；字体 Rajdhani / JetBrains Mono / Noto Sans SC（SIL OFL 1.1）随包编译。
- 可选硬件能力：ES8311 音频（提示音/录音）、触觉马达、BMI270 IMU（面朝下睡眠）——均为内置外设；BQ27220 电量计未接入（电量行为演示）。

**主机端（仅 LIVE 推送、Web 控制台、语音需要）**
- 操作系统：Windows（PowerShell 示例，真机实测环境）；官方 `mosaico.py` CLI 与 ESP-Iris Gateway。
- Python **3.12**（Host Bridge 仅用标准库，无需 `pip install`；如缺失 `jsonschema` 则跳过可选 schema 校验，不影响运行）。
- Node.js：**不是** Host Bridge 的依赖；仅在 OpenCode CLI 或其它本机工具自身需要时安装。
- ESP-Mosaico workspace（含 `mosaico.py`，默认 `D:\Mosaico\agent_vane_ws`）与已连接 USB 设备。
- OpenCode：使用 OpenCode 实时额度需本机 OpenCode 登录并具 OpenCode Go 额度；使用 Agents 面板 / 语音链路需本机 OpenCode 服务运行（本机接口 `~/.local/state/opencode/service.json` 或 `TOKEN_DIAL_OPENCODE_STATE`）。
- Claude Code / Codex：仅在需要对应来源时提供本机 statusline / rollout 数据文件（`claude_statusline.json` / `codex_rollout.jsonl`）；不强制安装，Bridge 不读取其凭证。
- 本机 Web 控制台：默认回环端口 `127.0.0.1:8791`（`host_supervisor` 常驻）或 `127.0.0.1:8765`（单独 `python -m av_bridge.webui`）；只读 daemon 默认 `127.0.0.1:8765`；`--allow-remote` 仅用于可信局域网临时调试（无认证）。
- 设备需在线（USB + Gateway）才能接收推送、截图、远程偏好与 Agents 交互；Web 控制台页面在设备离线时仍可打开并给出错误提示。

## 隐私与安全

- **凭证只留主机**：OpenCode 凭证（默认 `~/.local/share/opencode/auth.json` 的 `opencode-go` 条目，或环境变量 `OPENCODE_API_KEY`）仅由 Host 端采集器放入请求头，不打印、不落日志、不进快照、不进设备。Quick check：`auth.json` 与 `OPENCODE_API_KEY` 不要贴到终端记录、截图、issue 或 git。
- **设备不存提示词与日志**：固件不保存 API key、提示词、项目名、邮箱、会话标题或原始响应；只保存 16 项偏好（私有 NVS v2 + CRC32）与最近一份 AVL1 真实快照（NVS，用于重启显示 STALE）。ABOUT 页固定隐私句：`额度在这里，凭证留在主机。`
- **快照白名单字段**：Host 归一化快照只包含协议白名单字段（provider、窗口标签/分钟数、已用/剩余百分比、reset 时间、ETA/pace、状态、观测时间、序号等）；不转发上游原始 payload 或未知敏感字段。
- **OpenCode 估算隔离**：`opencode stats --json` 只以 `source="local_estimate"` 出现在 LEDGER 估算，不进入主环、ETA、告警、主窗口选择或剩余%结论，也不得冒充官方额度。
- **固件离线**：固件不发起网络请求，不加载外部素材/字体/脚本；Web 控制台页面无 CDN、无外链、无外部字体、无 `eval` / `innerHTML`，CSP `default-src 'self'`。
- **WebUI 仅回环**：默认只绑定 `127.0.0.1`；非回环必须显式 `--allow-remote` 并打印无认证警告；无登录鉴权，不要暴露到不可信网络。所有 `mosaico.py` 调用均为参数列表、无 shell；JSON body ≤16 KiB；静态资源白名单防路径遍历；请求日志静默；响应不返回原始 header、CLI 输出或环境变量；日志尾对环境变量值脱敏。
- **不发起外部遥测/上传**：Host 仅在 OpenCode 采集时访问本机 OpenCode 服务或官方 `opencode.ai` usage 端点；不向任何服务器上传 prompts、日志、设备截图或会话内容；Agents 面板只与本机 OpenCode 服务通信，且不返回原始 prompt/异常文本。
- **公共仓库与许可证**：源码文件头标注 Apache-2.0（`SPDX-License-Identifier: Apache-2.0`）；发布前建议补充仓库根 `LICENSE` 文件，并确认第三方字体 OFL 许可文本随仓库分发。

## 已知限制与诚实边界

- **不是面板级 AOD**：NIGHT DIAL 的 FULL/LITE/SLEEP 是软件待机（纯黑稀疏帧 + 已验证 `0x51` 亮度 + 帧门控）。CO5300 面板级 AOD（`0x39`）、局部刷新、`0x28+0x10` 熄屏与 MCU 睡眠**未接入、未验证**；`0x51=0%` 不等同已证明熄屏/最低电流，不宣称续航、电流或 8 小时烧屏结果。
- **自动待机的部分路径未做真机长测**：真机已验证启动、手动 FULL/LITE/SLEEP 日夜亮度、STALE 18 s、AI 键唤醒、60 s 自动 DIM 与触摸唤醒；自动 300 s → LITE/SLEEP、STALE >30 min 回退、面朝下睡眠由模型与 Host harness 覆盖，未做真实 5 分钟等待与翻面动作实测；10 分钟 2 px 像素移位为既有规则。
- **物理 AI 按键未人工验证**：真机验证经官方 RPC 注入逻辑路径；实际手指按压手感、去抖与长按录音未验收。真实 ASR 端到端（Hex CLI / SAPI / 可选云端转写）未做人工验收。
- **电池与充电未接入**：BQ27220 电量/充电状态没有接入固件；SYSTEM 中“演示电量”及低电显示为演示选项，不反映真实电量，也不据此关机或宣称续航。配对页（PAIR DEVICE）为静态演示，未接真实配对流程。
- **数据源边界**：真机 LIVE 实测为 OpenCode Go 真实额度；Claude Code 与 Codex 通过 Host 适配器/本地文件输入链路支持，未在 v2.6 真机上用真实账号端到端复验；OpenCode 官方接口字段若变更或返回 401/403/429，会停止推送并保留上次有效数据，不会伪造 0%。30D 重置倒计时在固件中为小时精度（如 `22d08h`）。
- **LEDGER / LOG 不是账单**：DETAIL 的 LEDGER 与 LOG 在 LIVE 下明确标 `NOT LIVE`，在 DEMO 下标注 DEMO；费用为估算（EST. 非账单），不存每日聚合历史或提示词，不作财务或用量审计依据。
- **设置项边界**：`ADAPTIVE CHIME` 仅保存偏好；`AOD` 开关控制自动待机是否进入软件 LITE 档；`aod_enabled` 默认关闭。配对、真实电量等见上。
- **主机环境**：Host Bridge 当前以 Windows 为实测环境；需 Python 3.12；LIVE 需要 USB + ESP-Iris Gateway 在线；`push_service` 与 WebUI 管理的推送服务同一时间只应运行一个实例。
- **v2.7 待发布**：v2.7 的改动、修复与验证数字在最终构建前不在本文档中声明；发布时请补齐 `[待补]` 并更新版本号、包大小、SHA-256 与验证结果。

## 更新日志

### v2.7.0（待发布）

- **版本号**：v2.7.0（待发布）
- **标题**：`[待补：v2.7 主题标题（中/英）]`
- **发布日期**：`[待补：最终构建与真机验证通过后的日期]`
- **新增**：`[待补：逐条列出经真机验证的新增项，并附证据路径]`
- **改进**：`[待补：交互/视觉/性能/文档等经核实的改进]`
- **修复**：`[待补：问题现象、根因与修复验证]`
- **验证**：`[待补：真机 x/x、Host/静态 x/x、Bridge 测试数、v2.7 bundle 大小与 SHA-256]`
- **边界变化**：`[待补：如无变化写“未接入能力清单与 v2.6 相同”]`

### v2.6.0（已验证，2026-12-26）· ZERO SWEEP 启动动画 + NIGHT DIAL 待机画面

- **新增 ZERO SWEEP 归零扫针启动**（约 1000 ms / 30 tick）：首帧后描出 300° 轨道、擦亮刻度、淡入中心铭牌 `TOKEN DIAL / QUOTA COMPASS`、主题色探针 420°→120° 扫回零位后交接真实 MAIN 并叠 4 tick 黑纱；不显示任何数据/状态/时间或假进度；任意触摸或 AI 键 1 tick 内跳过并吞掉本次输入；启动中面朝下/录音/重置取消；`reduce_motion` 为 12 tick（400 ms）静态铭牌硬切；启动全程无音频、无触觉、无亮度 `0x51`、无 NVS 写。
- **新增 NIGHT DIAL 夜航罗盘软件待机**（480×480 纯黑、圆心 (240,236) R96 的 300° 开环）：FULL（6 px 环、64 px 本地时钟 + 余量、WK/30D 与 RESET）与 LITE（5 px 环、省略次窗与 RESET）及 SLEEP（纯黑 1 帧后零提交）；时钟仅由 AVL1 `observed_second_of_day + age_seconds` 外推并处理 23:59→00:00 回绕；STALE 15 s 起珠链 + `~NN%` + 灰时钟，>120 s 隐藏时钟，>30 min 自动回退 SLEEP；10 分钟四相位 2 px 像素移位；DEMO/UNPAIRED 只在手动预览显式标记。
- **自动待机状态机与唤醒**：60 s 无交互进入 FULL（数据不可用直接 SLEEP）；再过 240 s（总 300 s）在 `aod_enabled=true` 时进入 LITE，否则 SLEEP；面朝下 0.8 s（`face_dnd`）直接 SLEEP 锁存；进入待机立即停音频与触觉并清动画；触摸与 AI 键只唤醒并消费（不误触、不录音、不进 AGENT DECK、无提示音/触觉），唤醒恢复原页面；待机帧门控稳态 ≤1 帧/分钟、SLEEP 提交 1 帧纯黑后 0 帧。
- **真实 `0x51` 亮度与夜间 DND 调光**：ACTIVE 用户亮度；FULL 日间 `min(用户亮度, 30)` / 夜间 20；LITE 日间 20 / 夜间 15；SLEEP 0；夜间按 `dnd && 有效时钟 ∈ [22:00, 08:00)` 判定并显示 DND 图标；全部先排空显示队列（250 ms）成功再下发亮度，失败 30 tick 重试；不写 NVS，唤醒恢复用户亮度。
- **v2.6.0 验证**：真机 boot/待机专项 **24/24 PASS**（普通启动约 1003 ms、reduce_motion 约 422 ms、LITE/FULL 日夜亮度 30/20/15/0、SLEEP 单帧零续帧、AI 键唤醒消费、STALE 18 s、自动 idle 60 s→DIM 与触摸唤醒恢复 100、原偏好 readback 一致、crash 0）；`qa_v20` **20/20**、`qa_v21` **8/8**、`verify_hw_feedback` **21/21**、`test_dnd_sound` **10/10**、亮度压力 **120/120**；`verify_firmware` **9/9**（460 checks）、`verify_boot_standby` **20/20**、`verify_standby_frames` **15/15**、契约 **22/22**、UI 资源 0 errors / 5 既有 warnings、Bridge **316 tests OK**。
- **v2.6.0 包**：`token_dial-system-update.irisfw` 1,572,158 B，SHA-256 `0D8AFA25818DD6C0243CCAFC4EE0BE47CE894D8E6151224B4CB0378F06F762C7`。
- **边界**：上述面板级 AOD/局部刷新/熄屏/MCU 睡眠未接入；`0x51=0%` 不等同已证明熄屏/功耗；物理 AI 键、真实 ASR、电池与配对未接入或未人工验证。

### 更早版本摘要（v1.0 – v2.5，均已在当时真机验证）

- **v2.5**：统一 2 s 呼吸动效 token、转场与滑动打磨；WebUI 设置面板中文化（42 个 i18n 钩子）；新增 `/design` 设计实验室（概念模拟）；启动/待机设计调研。
- **v2.4**：修复异步显示与亮度并发死锁（先 flush 250 ms 再写 `0x51`）；ES8311 合成提示音（RELAY/SOFT）；DND 22:00–08:00 静音门控；触觉 LIGHT/STANDARD 全局缩放；WebUI 设置即时预览。
- **v2.3**：真实 `0x51` 亮度与真实 LEDC 触觉输出修复；渲染计时与视觉材质精修。
- **v2.2**：PSRAM 三页 480×480 滑动缓存，拖动/落位热路径零矢量绘制。
- **v2.1**：松手 5 tick 滑动落位缓动；语音目标 S1–S4 与三行叠层；NVS 持久 STALE；语音输入 +24 dB。
- **v2.0**：断联保留最后真实读数显示 STALE（不再回退 DEMO）；滑动跟手；主机自启 `host_supervisor` 与隐藏控制台；空闲 10 Hz 帧预算。
- **v1.0**：Agent Deck 与本地语音链路（AGS1/AGP1/AVS1/AUD1）；5 accent 主题、30D 开关、默认窗口；远程配置 RPC `0x2001/2/3/4`（AVC1 24 B）；本机 Web 控制台。
- **v0.9**：NVS v2 偏好、远程 RPC、Web 控制台；**v0.8**：直接触控与 5H/WK/30D 三窗口上屏；**v0.7**：OpenCode Go 官方额度采集与常驻 `push_service`；**v0.6**：首次真机 LIVE 推送。

## 安装

- 通过 Mosaico 社区软件详情页下载 IDEA 并按提示安装；或使用官方 ESP-Iris 工具执行 `mosaico.py iris system-update --bundle token_dial-system-update.irisfw --device-id <id>`。发布包同时保留标准 `.irisfw` 固件更新包，便于本地系统更新。
- 设备需 Vibe Mode 0.2+（实测 0.5.1）。安装可能替换设备上已有应用与数据，请提前备份。
- LIVE 数据需要主机端运行 `python -m av_bridge.host_supervisor`（或 `push_service`）并提供有效数据源；仅安装固件时设备显示内置 DEMO 样例或保留的 STALE 快照。

## 创作者与链接

- **创作者**：Arothurk（项目代号 Agent Vane）
- **GitHub**：https://github.com/Arothurk/Agent-Vane
- **文档**：仓库内 `README.md`、`docs/polish-v2.6.md`、`docs/local-console.md`、`docs/DECISIONS.md`、`evidence/firmware/v2.6/`
- **许可**：Apache-2.0（源码文件头 SPDX；仓库根 `LICENSE` 待补）；字体 SIL OFL 1.1（Rajdhani、JetBrains Mono、Noto Sans SC）
````

### 2.6 版本更新日志（独立可粘贴片段，供更新日志表单用）

**v2.7.0（待发布）**
- 标题（中）：`[待补]`；标题（英）：`[待补]`
- 发布日期：`[待补]`
- 更新说明（中）：
  - 新增：`[待补：经真机验证的新增项]`
  - 改进：`[待补]`
  - 修复：`[待补]`
  - 验证与包信息：`[待补：真机/Host/Bridge 数字、bundle 大小、SHA-256]`
- 更新说明（英）：`[待补：与中文版一致的英文更新说明]`

**v2.6.0（已验证，2026-12-26）**
- 标题（中）：ZERO SWEEP 启动动画 + NIGHT DIAL 待机画面
- 标题（英）：ZERO SWEEP boot wake + NIGHT DIAL standby
- 更新说明（中）：见 §2.5 正文「更新日志 / v2.6.0」（获真机 24/24 专项与 qa_v20/qa_v21 门禁验证；包与 SHA-256 已核对）。
- 更新说明（英）：见 §3.5。

### 2.7 创作者信息

- 创作者名称建议：**Arothurk**（项目代号 Agent Vane）；如平台显示昵称与 GitHub 用户名不同，以主账号为准。
- 个人简介建议：独立开发者，Agent Vane 项目作者；Token Dial / 配额罗盘是其为 ESP-Mosaico 打造的首款硬件融合配额仪表。
- 仓库与问题反馈：`https://github.com/Arothurk/Agent-Vane/issues`（可写入外部链接或正文末尾）。

---

## 3. English Version (paste-ready)

### 3.1 Title / subtitle / tagline options

| Set | Title | Short subtitle | Tagline |
| --- | --- | --- | --- |
| **A (recommended)** | **Token Dial · Quota Compass** | A desktop quota gauge for AI coding agents | **Know your runway.** / 还剩多少，一眼知道。 |
| B | Token Dial · ESP-Mosaico Quota Compass | Claude Code / Codex / OpenCode quota at a glance | **Quota here. Credentials stay home.** |
| C | Token Dial · Desktop Quota Compass | 5H / WK / 30D windows · honest LIVE / STALE / DEMO states | **RUNWAY // open-ring gauge** — no nagging, just facts. |

### 3.2 Short summary (≤200 characters)

> Desktop quota gauge for ESP-Mosaico: Claude Code / Codex / OpenCode 5H·WK·30D quota with honest LIVE/STALE/DEMO states on a 480×480 AMOLED. Credentials stay on your host; firmware runs offline.

**Alternate (with version state, 155 chars)**  
> ESP-Mosaico desktop quota gauge for Claude Code / Codex / OpenCode 5H·WK·30D limits. Honest LIVE/STALE/DEMO states, credentials on host only. v2.7 pending.

### 3.3 Long introduction (≈260 words)

Token Dial is a desktop quota instrument built by Agent Vane for ESP-Mosaico (ESP32-S31, 480×480 AMOLED touch display). It turns the 5H, WK and 30D quota windows of Claude Code, Codex and OpenCode into one 300° open-ring gauge: a large remaining percentage, a status capsule, reset countdown, WK segment bar and a three-window detail view. You can read it from the edge of your desk instead of keeping a web dashboard open.

Data flows from a local Host Bridge (Python 3.12, standard library only) through the official ESP-Iris RPC (`0x2001/1`, 64-byte AVL1 packet, 4 s default heartbeat). The device stays honest about data state: after 15 s without a new packet it keeps the last real reading and marks it `● STALE` (`~` value and age); only a device that has never received a LIVE snapshot shows `● DEMO`. The last real snapshot is kept in NVS, so an offline reboot still shows STALE. Credentials stay on the host; the firmware stores no API keys, prompts or logs.

Verified baseline v2.6.0 adds the ZERO SWEEP boot wake (about 1 s, no fake progress, skippable by touch or the AI key) and the NIGHT DIAL software standby (FULL / LITE / SLEEP, 60 s to FULL, 300 s to LITE or SLEEP, real `0x51` brightness at 30/20/15/0% with 22:00–08:00 DND dimming), alongside touch navigation, Command Deck, the optional Agent Deck voice path, bilingual UI, five accent themes and a loopback-only local web console. v2.7 is in polish and pending release.

### 3.4 Feature highlights (8)

1. **Three-window open-ring gauge**: a 300° open ring with a large remaining percentage (5H / WK / 30D), status capsule, reset countdown and WK segment bar. Swipe left/right to change windows. Percentages always mean remaining; missing values show `—`; no reliable ETA shows `OUT —`. The master window follows blocked/used ≥100% → earliest reliable ETA → lowest remaining; ties use `5H > WK > EXTRA`.
2. **Claude Code / Codex / OpenCode sources, one at a time**: OpenCode reads OpenCode Go official usage (`rolling/weekly/monthly → 5H/WK/30D`) or the local OpenCode service endpoint, verified live on device; Claude Code (statusline `rate_limits.five_hour/seven_day`) and Codex (rollout `rate_limits`) are normalized by host adapters. Sources are never merged. `opencode stats --json` is a local estimate only (`local_estimate`) and never enters the ring, alerts or remaining-percent conclusions.
3. **Honest LIVE / STALE / DEMO state machine**: the host sends snapshots over official ESP-Iris RPC (service `0x2001`, 64-byte AVL1, default 4 s heartbeat). After 15 s without a packet the device keeps the last real reading and shows `● STALE` (`~` and age) instead of falling back to fake DEMO; DEMO appears only if LIVE was never received. The last real snapshot is saved to NVS, so an offline reboot shows STALE and returns to LIVE when pushing resumes.
4. **ZERO SWEEP boot wake**: about 1000 ms (30 ticks) after the first frame, the track draws in, ticks light up, the nameplate fades in and the accent probe sweeps 420°→120° before handing off to the real MAIN screen. No data, state, time or fake progress is shown during boot. Any touch or AI-key press skips it in one tick and swallows that input. `reduce_motion` uses a 400 ms static plate. Boot emits no audio, haptics, brightness commands or NVS writes.
5. **NIGHT DIAL software standby**: a 480×480 pure-black 300° open ring with a 64 px local clock and remaining percentage, plus WK/30D and RESET in FULL (LITE omits secondary windows and RESET). 60 s idle enters FULL (or SLEEP directly when data is unusable); after 240 more seconds (300 s total) it enters LITE when `aod_enabled` is on, otherwise SLEEP; face-down for 0.8 s enters SLEEP. Real `0x51` brightness: FULL up to 30% day (capped by user brightness) / 20% night, LITE 20% / 15%, SLEEP 0%, with DND icon and dimming during 22:00–08:00. Waking restores the user brightness without NVS writes. Steady state is ≤1 frame/min; SLEEP submits one black frame then 0 frames; touch and AI key only wake and consume.
6. **Touch UI and settings**: tap the dial for DETAIL (PULSE / LEDGER / LOG; PULSE shows three window cards and burn rate; LEDGER/LOG are explicitly marked `NOT LIVE` under real LIVE data and are not a bill or history log); swipe down for the 2×3 COMMAND DECK (Display / Sound / Haptics / Focus / System / Pair device); bilingual Chinese/English, five accent themes, large type, reduce motion, brightness 20–100, haptics LIGHT/STANDARD, ES8311 synthesized chimes (default OFF, RELAY/SOFT, volume 20–100), DND 22:00–08:00 and face-down DND; 16 preferences stored in private NVS v2.
7. **Local Host Bridge and web console**: `python -m av_bridge.host_supervisor` keeps the local web console (`127.0.0.1:8791` by default) and the `push_service` heartbeat alive with auto-restart, plus optional Windows login auto-start via a hidden `TokenDialHost.vbs`. The offline single-page console provides a live preview, real device screenshot, window data, remote page/window switching, a 16-field preference form with presets, an Agents panel (local OpenCode only), push-service start/stop and the `/design` lab. No CDN, no external requests, no credential access.
8. **Optional AGENT DECK voice path**: with the local OpenCode service running, Agent Deck lists up to four top-level sessions (S1–S4, running/idle). Holding the AI key records through ES8311 (+24 dB); the host `AgentWorker` transcribes locally by default (Hex Qwen3-ASR CLI or Windows SAPI zh-CN; cloud transcription only when `TOKEN_DIAL_ASR_MODEL` is explicitly set) and sends text to the selected session, with an overlay showing target and SENT/ERROR. Physical AI-key presses and end-to-end ASR are not manually verified yet.

### 3.5 Full body Markdown (English)

````markdown
# Token Dial · Quota Compass (ESP-Mosaico desktop AI quota gauge)

> Current release: **v2.7 (pending)**. Features and test figures below are based on verified **v2.6.0** (installed and verified on device on 2026-12-26). Final v2.7 changes and verification will be recorded at release time.

## Overview

Token Dial is a desktop quota instrument built by Agent Vane for ESP-Mosaico (ESP32-S31, 480×480 AMOLED touch display, 16 MiB flash). It turns the 5H, WK and 30D quota windows of Claude Code, Codex and OpenCode into a 300° open-ring gauge: a large remaining percentage, status capsule, reset countdown, WK segment bar and a three-window detail view.

Data path: local **Host Bridge** (Python 3.12, standard library only) collects normalized read-only snapshots → official **ESP-Iris RPC** (service `0x2001`, method 1, 64-byte `AVL1` packet, default 4 s heartbeat) → device shows `● LIVE`. After 15 s without a new packet the device keeps the last real reading and marks `● STALE` (`~` and age); only a device that has never received LIVE shows `● DEMO`. The last real snapshot is saved in device NVS, so a reboot while the host is offline still shows STALE.

**Quota here. Credentials stay home.**

## Features

- **Three-window open-ring gauge**: 300° ring, large remaining percentage, 5H / WK / 30D switching, status capsule, reset countdown and WK bar. Missing values show `—`; no reliable ETA shows `OUT —`.
- **Three sources, one active at a time**: OpenCode (Go official usage `rolling/weekly/monthly → 5H/WK/30D`, or local OpenCode service `/api/experimental/usage/limits`), Claude Code (statusline `rate_limits.five_hour/seven_day`), Codex (rollout `rate_limits`). Sources are never merged; `opencode stats --json` is a local estimate only and never enters the main ring, alerts or remaining-percent conclusions.
- **LIVE / STALE / DEMO honesty**: STALE keeps the last real reading after 15 s without an AVL1 packet; DEMO only when LIVE was never received. NVS keeps the last real snapshot across reboots.
- **ZERO SWEEP boot wake**: about 1000 ms; no data, status, time or fake progress; skippable by touch or AI key with the input swallowed; 400 ms static plate under `reduce_motion`; no audio, haptics, brightness commands or NVS writes during boot.
- **NIGHT DIAL software standby**: pure black 300° ring with 64 px local clock and remaining value; FULL/LITE/SLEEP; 60 s → FULL (or SLEEP when data is unusable), 300 s → LITE when `aod_enabled` else SLEEP; face-down 0.8 s → SLEEP; real `0x51` brightness FULL up to 30/20% (capped by user brightness), LITE 20/15%, SLEEP 0% day/night; wake restores user brightness; ≤1 frame/min steady state, SLEEP 1 frame then 0 frames; touch/AI key wake and consume only.
- **Touch screens and settings**: DETAIL (PULSE / LEDGER / LOG; LEDGER and LOG are marked `NOT LIVE` under LIVE data), COMMAND DECK 2×3 tiles, six subpages, About/gesture guide; EN/ZH, five accents, large type, reduce motion, brightness 20–100, haptics LIGHT/STANDARD, ES8311 chimes (default OFF, RELAY/SOFT, volume 20–100), DND 22:00–08:00 and face-down DND; 16 preferences in private NVS v2.
- **Local Host Bridge and web console**: `host_supervisor` manages the console (`127.0.0.1:8791`) and `push_service` with auto-restart; optional Windows login auto-start (hidden `TokenDialHost.vbs`); offline console with live preview, real screenshot, window cards, remote switching, 16 preference fields and presets, local Agents panel, service control and `/design` lab.
- **Optional AGENT DECK voice path**: up to four local OpenCode sessions (S1–S4), ES8311 recording (+24 dB), local-first transcription (Hex CLI or Windows SAPI zh-CN; opt-in cloud only via `TOKEN_DIAL_ASR_MODEL`), send to the selected session with overlay. Physical AI-key presses and end-to-end ASR are not manually verified.

## Controls

| Action | Result |
| --- | --- |
| Tap the main dial | Open DETAIL (PULSE / LEDGER / LOG) |
| Swipe left/right on MAIN | Switch window: 5H / WK / 30D |
| Swipe down on MAIN | Open COMMAND DECK (Display / Sound / Haptics / Focus / System / Pair device) |
| Tap a deck tile | Open subpage; tap row to select, tap + / − or swipe to adjust, back arrow returns |
| Tap AI key | Open AGENT DECK (or move selection S1–S4 inside it) |
| Hold AI key and speak | Record and send to the selected OpenCode session (requires local OpenCode service and host AgentWorker) |
| 60 s idle | Enter NIGHT DIAL FULL (or SLEEP directly if data is unusable) |
| 240 s more (300 s total) | LITE if `aod_enabled`, else SLEEP |
| Face down for 0.8 s | Enter SLEEP (`face_dnd` on); flip back or touch to wake |
| Touch / AI key in standby or boot | Standby: wake and consume only. Boot: skip and swallow. No accidental action, recording, chime or haptics |

## Setup guide

### 1. Install firmware

- Device: ESP-Mosaico (ESP32-S31, 480×480 AMOLED touch), Vibe Mode **0.2 or later** (official `.irisfw` requirement; tested on Vibe Mode 0.5.1).
- Option A (community): download the IDEA from the Mosaico software page and follow the on-screen install flow.
- Option B (local `.irisfw`, the method used in this project): use the official ESP-Iris tooling:
  ```powershell
  python mosaico.py iris system-update --bundle token_dial-system-update.irisfw --device-id <id>
  ```
- Installation replaces the on-device system app partition. Back up important data first and keep USB connected during the update.

### 2. Host Bridge (to get LIVE)

Host requirements: Windows (tested), Python **3.12** (standard library only, no `pip install`), an ESP-Mosaico workspace containing `mosaico.py`, ESP-Iris Gateway, and the device connected over USB.

```powershell
cd D:\Mosaico\token_dial\bridge
python -m av_bridge.host_supervisor
# optional: register hidden per-user login auto-start
powershell -ExecutionPolicy Bypass -File scripts\register_startup.ps1
```

- Default heartbeat: `--source opencode --interval 4` (must stay under 15 s). After the service stops, the device shows `● STALE` after 15 s and keeps the last real reading; only a device that never received LIVE shows `● DEMO`.
- Standalone console: `python -m av_bridge.webui --project projects/token_dial --workspace D:\Mosaico\agent_vane_ws` (default `127.0.0.1:8765`; use `--port 8791` if occupied).
- Standalone heartbeat: `python -m av_bridge.push_service --source opencode --interval 4 --project projects/token_dial --workspace <workspace> --device-id <id>`.

### 3. Data sources

- **OpenCode (live source verified on device)**: log in to OpenCode with OpenCode Go quota. Credentials stay on the host: `%USERPROFILE%\.local\share\opencode\auth.json` (`opencode-go` entry) or `OPENCODE_API_KEY` when the auth file is absent. `opencode_live` prefers the local OpenCode endpoint `http://127.0.0.1:<port>/api/experimental/usage/limits` and falls back to `https://opencode.ai/inference/go/v1/usage`. Missing login, 401/403/429 or missing fields never produce a fake 0%.
- **Claude Code**: supply statusline JSON (`rate_limits.five_hour` / `seven_day`) as `claude_statusline.json` in an input directory; run `python -m av_bridge.live --source claude --input-dir <dir> --out out`, then `push_service --source claude --input-dir <dir> ...`.
- **Codex**: supply rollout JSONL as `codex_rollout.jsonl` (latest valid `token_count` / `rate_limits`); same commands with `--source codex`. Missing or malformed input never fabricates data and keeps the last valid snapshot.
- Note: Claude Code and Codex are supported through host adapters and local file input; they were not end-to-end re-verified on device with real accounts in v2.6. Live device verification used real OpenCode Go quota.

### 4. Local web console and standby

- Open `http://127.0.0.1:8791/` (loopback only; non-loopback hosts require explicit `--allow-remote` and have no authentication).
- Console: status pills, live SVG preview, real device screenshot, 5H/WK/30D cards, remote switching, 16-field preference form with presets, local Agents panel, push-service start/stop and log tail, `/design` lab (concept simulation, not device telemetry).
- Manual NIGHT DIAL preview: `COMMAND DECK → System → Power mode`, then + / − or swipe to cycle `ACTIVE / DIM (FULL) / AOD (LITE) / SLEEP`. Manual preview does not auto-switch; wake returns to the System page. Without real data the preview is explicitly labeled DEMO/SAMPLE.
- NIGHT DIAL is software standby, not panel-level AOD. CO5300 panel AOD (`0x39`), partial refresh, `0x28+0x10` display-off and MCU sleep are not integrated; `0x51=0%` is not a claim of display-off or minimum power, and no battery-life or current figures are claimed.

## Requirements and compatibility

- **Device**: ESP-Mosaico (ESP32-S31, 16 MiB flash, 480×480 AMOLED touch); Vibe Mode 0.2+ (tested 0.5.1); firmware runs fully offline with bundled OFL fonts.
- **Host (for LIVE, console and voice)**: Windows (tested), Python 3.12 stdlib only; official `mosaico.py` workspace and ESP-Iris Gateway; USB-connected device. Node.js is not a Host Bridge dependency (install only if your OpenCode CLI or other local tools need it). OpenCode login/Go quota for OpenCode live data; local OpenCode service for Agents panel and voice; Claude Code / Codex only if you want those sources (provide local payload files; bridge reads no credentials).
- **Ports**: `127.0.0.1:8791` (`host_supervisor` web console), `127.0.0.1:8765` (standalone webui or read-only daemon).
- **Verified baseline v2.6.0**: device boot/standby 24/24, qa_v20 20/20, qa_v21 8/8, haptics/audio 21/21, DND/sound 10/10, brightness stress 120/120, crash_count 0; host/static verify_firmware 9/9 (460 checks), boot 20/20, standby frames 15/15, contracts 22/22, UI assets 0 errors / 5 existing warnings, Bridge 316 tests OK.

## Privacy and security

- Credentials stay on the host; OpenCode credentials are never printed, logged, put into snapshots or sent to the device.
- The device stores no API keys, prompts, project names, emails, session titles or raw responses; it stores 16 preferences (private NVS v2 + CRC32) and the latest real AVL1 snapshot for STALE after reboot.
- Snapshots contain only whitelisted protocol fields. `opencode stats --json` is isolated as a local estimate and never used for remaining quota.
- Firmware makes no network requests and loads no external assets. The web console is served offline with no CDN, no external links, no `eval` / `innerHTML`, CSP `default-src 'self'`, loopback binding by default, no shell calls, 16 KiB JSON body limit, silent request logs, redacted logs and no credential access.
- No external telemetry or uploads: the host only contacts the local OpenCode service or the official `opencode.ai` usage endpoint for OpenCode collection; prompts, logs, screenshots and session content are not uploaded.

## Known limitations and honest boundaries

- NIGHT DIAL is software standby; panel-level CO5300 AOD (`0x39`), partial refresh, `0x28+0x10` display-off and MCU sleep are not integrated or verified. `0x51=0%` is not a proof of display-off or power; no battery-life, current or 8-hour burn-in claims.
- Auto 300 s → LITE/SLEEP, STALE >30 min fallback and face-down sleep are covered by model tests and host harness, not by a real 5-minute wait or physical flip on device. Real-device auto idle was verified to 60 s.
- Physical AI-key presses and end-to-end ASR (Hex CLI / SAPI / optional cloud) are not manually verified; device tests used official RPC injection for the logic path.
- Battery gauge/charging (BQ27220) is not integrated; the battery row in System is a demo option. Pair Device is a static demo.
- OpenCode is the live source verified on device; Claude Code and Codex are adapter/file-input paths. OpenCode API changes or 401/403/429 stop pushing and keep the last valid snapshot rather than faking 0%. 30D reset countdown is hour-granular on device.
- LEDGER / LOG are not a bill: marked `NOT LIVE` under LIVE data and DEMO under demo data; costs are estimates (EST., not a bill); no prompt or history storage.
- `ADAPTIVE CHIME` only saves the preference; the `AOD` toggle controls whether auto standby enters the software LITE tier.
- Host Bridge is tested on Windows; only one push service instance should run per device; LIVE requires online USB + ESP-Iris Gateway.
- v2.7 is pending: its changes, fixes and test figures are intentionally left as placeholders until the final build and on-device verification.

## Changelog

### v2.7.0 (pending)

- Version: v2.7.0 (pending)
- Title (EN): `[TBD]`
- Release date: `[TBD]`
- Added / Improved / Fixed: `[TBD — list only verified changes with evidence paths]`
- Verification: `[TBD — device/host/Bridge results, bundle size and SHA-256]`
- Boundary changes: `[TBD]`

### v2.6.0 (verified, 2026-12-26) · ZERO SWEEP boot wake + NIGHT DIAL standby

- Added the ZERO SWEEP boot wake (~1000 ms / 30 ticks): track draw, tick wipe, nameplate fade and accent probe sweep 420°→120° into the real MAIN screen; no data, status, time or fake progress; skipped and swallowed on any touch or AI key; 12-tick (400 ms) static plate under `reduce_motion`; no audio, haptics, `0x51` brightness or NVS writes during boot.
- Added NIGHT DIAL software standby (480×480 pure black, 300° ring, center (240,236) R96): FULL (6 px ring, 64 px clock + remaining, WK/30D and RESET), LITE (5 px ring, no secondary windows or RESET), SLEEP (one black frame then zero frames); clock extrapolated only from AVL1 `observed_second_of_day + age_seconds`; STALE beaded ring from 15 s, `~NN%`, grey clock, clock hidden after 120 s, auto SLEEP after 30 min; 2 px shift every 10 minutes; DEMO/UNPAIRED only in manual preview with explicit labels.
- Auto standby: 60 s idle → FULL (or SLEEP when data is unusable); 240 s more (300 s total) → LITE if `aod_enabled`, else SLEEP; face-down 0.8 s → SLEEP latch; standby entry stops audio and haptics immediately; touch and AI key wake and consume only (no accidental tap, recording, Agent Deck entry, chime or haptics); steady state ≤1 frame/min; SLEEP 1 frame then 0 frames.
- Real `0x51` brightness and night DND dimming: ACTIVE user brightness; FULL day `min(user, 30)` / night 20; LITE 20 / night 15; SLEEP 0; night detected from `dnd && valid clock in [22:00, 08:00)` with DND glyph; flush display queue (250 ms) before writing; retry every 30 ticks on failure; NVS untouched; wake restores user brightness.
- v2.6.0 verification: device boot/standby 24/24 (normal boot ~1003 ms, reduce_motion ~422 ms, LITE/FULL day/night brightness 30/20/15/0, SLEEP one frame with zero follow-up frames, AI-key wake consume, STALE 18 s, auto idle 60 s → DIM and touch wake to 100, prefs readback identical, crash 0); qa_v20 20/20, qa_v21 8/8, verify_hw_feedback 21/21, test_dnd_sound 10/10, brightness stress 120/120; verify_firmware 9/9 (460 checks), verify_boot_standby 20/20, verify_standby_frames 15/15, contracts 22/22, UI assets 0 errors / 5 existing warnings, Bridge 316 tests OK.
- v2.6.0 bundle: `token_dial-system-update.irisfw`, 1,572,158 B, SHA-256 `0D8AFA25818DD6C0243CCAFC4EE0BE47CE894D8E6151224B4CB0378F06F762C7`.
- Boundaries: panel AOD/partial refresh/display-off/MCU sleep not integrated; `0x51=0%` is not a display-off/power proof; physical AI key, real ASR, battery and pairing are not integrated or manually verified.

### Earlier versions (v1.0 – v2.5, each verified on device at the time)

- **v2.5**: unified 2 s breathing motion tokens; Chinese WebUI settings panel; `/design` lab (concept simulation); boot/standby research.
- **v2.4**: fixed brightness/display concurrency freeze (flush before `0x51` write); ES8311 synthesized chimes (RELAY/SOFT); DND 22:00–08:00 gating; haptic LIGHT/STANDARD scaling; WebUI live preview.
- **v2.3**: real `0x51` brightness and LEDC haptics fix; render timing and material polish.
- **v2.2**: three-page PSRAM 480×480 swipe cache.
- **v2.1**: 5-tick swipe settle; voice target S1–S4 overlay; NVS-persisted STALE; +24 dB mic gain.
- **v2.0**: STALE retention on lost link; follow-finger swipe; `host_supervisor` auto-start with hidden console windows; 10 Hz idle budget.
- **v1.0**: Agent Deck and local voice path; five accents, 30D toggle, default window; remote prefs/action RPC `0x2001/2/3/4` (AVC1 24 B); local web console.
- **v0.9**: NVS v2 prefs, remote RPC, web console; **v0.8**: direct touch and 5H/WK/30D on screen; **v0.7**: OpenCode Go official usage and persistent `push_service`; **v0.6**: first live device push.

## Installation

- Install from the Mosaico community software page, or with the official ESP-Iris tool: `mosaico.py iris system-update --bundle token_dial-system-update.irisfw --device-id <id>`. The standard `.irisfw` system-update bundle is retained for local updates.
- Requires Vibe Mode 0.2+ (tested 0.5.1). Back up existing data before installing.
- LIVE needs the host `python -m av_bridge.host_supervisor` (or `push_service`) with a valid data source; firmware alone shows the built-in DEMO sample or the retained STALE snapshot.

## Creator and links

- Creator: Arothurk (project: Agent Vane)
- GitHub: https://github.com/Arothurk/Agent-Vane
- License: Apache-2.0 (SPDX headers; root `LICENSE` file to be added); fonts SIL OFL 1.1 (Rajdhani, JetBrains Mono, Noto Sans SC)
````

### 3.6 English changelog snippets

**v2.7.0 (pending)** — Title: `[TBD]`; date: `[TBD]`; notes: `[TBD: only verified additions/fixes with evidence paths; device/host/Bridge counts; bundle size and SHA-256]`.

**v2.6.0 (verified, 2026-12-26)** — Title: ZERO SWEEP boot wake + NIGHT DIAL standby; notes: see §3.5 Changelog.

---

## 4. 发布表单待填元数据建议

| 字段 | 建议值 | 备注 / 待确认 |
| --- | --- | --- |
| 发布类型 | 软件（分享 Idea） | 页面 `?type=software` |
| 标题（中） | `Token Dial · 配额罗盘` | 备选见 §2.1 |
| 标题（英，如后台有） | `Token Dial · Quota Compass` | — |
| 简介（中） | §2.2 版本 1（109 字） | ≤120 字；发布前如需带版本状态用版本 2（116 字），更短版为 84 字 |
| 简介（英） | §3.2 | 193 字符 |
| 正文（中） | §2.5 代码块内容 | Markdown；含 `[待补]` 占位，发布前替换 v2.7 信息 |
| 正文（英） | §3.5 代码块内容 | 如需只维护一份，可用中文正文为主、表单语言选择中文 |
| 软件分类 | **效率工具** | 备选：感知交互（设备交互属性）；对照软件列表已见类别：游戏娱乐、感知交互、效率工具、摄像应用、智能家居 |
| 难度 | **进阶** | 需要 Vibe Mode、主机端 Python / Gateway 与数据源配置 |
| 开源协议 | **Apache-2.0** | **先补仓库根 LICENSE**（当前 52 个文件头有 SPDX Apache-2.0，但 GitHub 未识别 LICENSE 文件） |
| GitHub 项目链接 | `https://github.com/Arothurk/Agent-Vane` | 公开仓库 |
| 外部链接 | 可留空；或 `README / 文档` → 仓库 README 链接 | 只放可公开访问 URL |
| 软件附件 / 软件工程 | 至少 1 个文件；建议附发布说明/校验和文本（或源码包），避免与固件栏重复 | 表单提示“请至少上传一个文件” |
| 固件（Iris，与 bin 互斥） | **v2.7 终包：`[待补：文件名/大小/SHA-256]`**；若先发布 v2.6 基线：`token_dial-system-update.irisfw`（1,572,158 B，SHA-256 `0D8AFA25818DD6C0243CCAFC4EE0BE47CE894D8E6151224B4CB0378F06F762C7`） | 选择 **Iris 固件** 栏；官方 `.irisfw` 要求 Vibe Mode ≥ 0.2；**不要把 v2.6 包标成 v2.7** |
| 版本号 | `2.7.0`（待发布）；若平台由固件自动读取则以终包为准 | `agent_vane_ws/projects/token_dial/version.txt` 当前仍为 `2.6.0`，需在 v2.7 构建时更新 |
| 支持设备 | ESP-Mosaico（ESP32-S31，16 MiB Flash，480×480 AMOLED 触控）+ 主机端 Windows / Python 3.12 | 主机端为可选 LIVE/控制台/语音依赖 |
| 语言 | 简体中文、English（设备与商店文案均双语） | 设备设置内可切换 中文 / EN |
| 标签（建议 6–10 个） | `ESP-Mosaico`、`ESP32-S31`、`Token Dial`、`配额罗盘`、`Claude Code`、`Codex`、`OpenCode`、`桌面仪表`、`效率工具`、`Host Bridge`、`隐私`、`NIGHT DIAL`、`ZERO SWEEP` | 以平台标签输入限制为准 |
| 创作者 | `Arothurk`（Agent Vane） | 以登录账号/创作者主页为准 |
| 截图顺序 | 见 §5.1（8 槽：7 张现成 + 1 张待补） | 第一张自动作为封面；建议顺序 1 → 8；Web 控制台与 Agent Deck 图补拍后再上传 |
| 勾选项 | 允许评论：按用户意愿；同步到社区：按用户意愿；开发者共创计划授权与发布协议：需用户本人阅读同意 | 子智能体不代为勾选/提交 |
| 更新日志条目 | v2.6.0 已验证 + v2.7.0 模板 | 见 §2.6 / §3.6 |

---

## 5. 发布视觉素材清单与现有图映射

> 所有现有图已按“真机截图 / Host 渲染 / 网页模拟 / 浏览器旧版”分类；**Host 渲染与网页模拟不得冒充真机截图**。候选图与联系表已生成在 `D:\Mosaico\agent_vane_ws\evidence\v27-agents\publish-assets\`（索引 `manifest.json`、`README.md`）。

### 5.1 推荐截图顺序（8 槽，第一张自动作为封面）

| 槽位 | 发布文件名（`publish-assets/gallery/`） | 来源与类型 | 图注（中） | 图注（EN） | 状态 |
| --- | --- | --- | --- | --- | --- |
| 01 | `01_main_live_5h.png` | 真机截图 v2.6（`evidence/firmware/v2.6/final/v2_main_live_5h.png`） | 主屏 MAIN：OPENCODE · 5H 剩余 96% · `● LIVE` · 重置倒计时与 WK 条 | MAIN: OPENCODE · 5H, 96% left, LIVE, reset countdown and WK bar | ✅ 可用（v2.7 终版建议重截） |
| 02 | `02_detail_pulse_live.png` | 真机截图 v2.6（`final/v2_detail_pulse.png`） | 详情 PULSE：5H/WK 窗口卡、OFFICIAL 来源、30D 胶囊 | DETAIL PULSE: 5H/WK window cards, OFFICIAL source, 30D pill | ✅ 可用 |
| 03 | `03_night_dial_full_day.png` | 真机截图 v2.6（`device/standby_live_full_day.png`） | NIGHT DIAL 待机 FULL 日间：64 px 时钟 + 96% + WK/30D/RESET（真实 `0x51` 30%） | NIGHT DIAL standby FULL (day): 64 px clock, 96%, WK/30D/RESET (real `0x51` 30%) | ✅ 可用 |
| 04 | `04_night_dial_full_night.png` | 真机截图 v2.6（`device/standby_live_full_night.png`） | NIGHT DIAL 待机 FULL 夜间：23:00 + DND 图标 + 夜间 20% 调光 | NIGHT DIAL standby FULL (night): 23:00, DND glyph, 20% night dimming | ✅ 可用 |
| 05 | `05_zero_sweep_storyboard_host_render.png` | **Host 渲染**（`design/polish-v2.6/host_boot_zero_sweep.png`） | ZERO SWEEP 启动分镜 p=0…p=34（**Host 渲染帧，非真机截屏**） | ZERO SWEEP boot storyboard p=0…p=34 (**host render, not a device capture**) | ⚠️ 可用但必须标注“渲染/模拟”；最好补真机录屏 |
| 06 | `06_stale_retention.png` | 真机截图 v2.6（`final/v2_stale_retention.png`） | 断流 24 s：保留最后真实读数 `~96%` 并标注 `STALE · 24s` | After 24 s offline: keeps last real reading `~96%`, marked `STALE · 24s` | ✅ 可用 |
| 07 | `07_command_deck_hub.png` | 真机截图 v2.6（`device/hw_hub.png`） | COMMAND DECK 指令舱：显示/声音/触觉/专注/系统/配对设备 2×3 磁贴 | COMMAND DECK 2×3 tiles: Display / Sound / Haptics / Focus / System / Pair device | ✅ 可用 |
| 08 | `[待补：08_webui_console.png]` 或 `[待补：08_agent_deck_voice.png]` | 待补（本机 Web 控制台 v2.6+ 整页截图，或脱敏后的 AGENT DECK + 语音叠层） | 本机 Web 控制台：实时预览 / 窗口卡 / 偏好表单（`127.0.0.1:8791`） | Local web console: live preview, window cards, preference form (`127.0.0.1:8791`) | ⏳ 见 §5.3 待补项 |

**备选顺序替换**：若想更突出“三窗口”，可把 `alternates/alt_main_30d_lens.png`（真机 v2.6，主屏 30D 44%）作为第 3 张，或把 `alt_night_dial_lite_day.png`（真机 v2.6，NIGHT DIAL LITE）并入待机组（但站点单图不支持拼贴时可拆为两张，总数 ≤8–10）。

### 5.2 备选与不可直接使用的素材（`publish-assets/alternates/`）

| 文件 | 来源 / 类型 | 用途与限制 |
| --- | --- | --- |
| `alt_main_30d_lens.png` | 真机 v2.6（`final/v2_swipe_left_30d.png`） | 可用：主屏 30D 窗口 44%，图注“左滑切换 30D 窗口” |
| `alt_night_dial_lite_day.png` | 真机 v2.6（`device/standby_live_lite_day.png`） | 可用：NIGHT DIAL LITE 日间（省次窗与 RESET） |
| `alt_agents_live_PRIVACY_REVIEW.png` | 真机 v2.6（`final/v2_agents_live.png`） | **不可直接公开**：含本机真实 OpenCode 会话标题，需用户确认或重拍脱敏标题（联系表内标题已遮罩） |
| `alt_voice_overlay_sent_PRIVACY_REVIEW.png` | 真机 v2.6（`final/v2_voice_overlay_sent.png`） | **不可直接公开**：语音叠层含真实会话标题，需确认或重拍 |
| `alt_device_contact_sheet_v26.png` | 真机 v2.6 联系表（`device/device_contact.png`） | 内部索引；可作详情页“更多截图”但 960×720 拼图不适合做首图 |
| `alt_host_night_dial_grid_render.png` | **Host 渲染**（`design/polish-v2.6/host_night_dial.png`） | 仅可作说明图，必须标注“Host 渲染/模拟，非真机截图” |
| `alt_webui_console_v24_OLD.png`、`alt_webui_live_preview_v24_OLD.png` | 真实浏览器整页截图，但为 **v2.4 旧版**（`design/polish-v2.4/`） | **不要直接发布**：页面版本与布局已迭代到 v2.6；需用 v2.6+ 控制台重截并脱敏（设备 ID、会话标题、路径） |
| `alt_design_study_standby_sim.png` | 网页设计实验室 `/design`（`design/design-study/standby_full_live.png`） | **概念模拟**，不是设备遥测；不建议放发布图集（可作正文“实现说明”参考） |
| `alternates/v27_design_audit/` | design-audit 子智能体真机采集 01–23（22 张，缺 20 号；来源 `evidence/v27-agents/design-audit/shots/`） | 目录生成时已存在 22 张（主屏 5H/WK/30D、PULSE/LEDGER/LOG、Agents、Hub、6 子页、About、Pair、待机 LITE 日/夜、FULL 夜/日/自动、SLEEP、STALE）。`14_about.png` 显示 `TOKEN DIAL v2.6.0`，**固件版本归属与是否代表 v2.7 终版待主智能体确认**；`07_agents.png` 含真实会话标题，公开前需确认/重拍。若确认可用，可替换 §5.1 的 01–04、07 与备选 LITE 图 |

**素材映射结论**：当前 `gallery/` 01–07 可直接作为 v2.6 基线候选（05 必须标注 Host 渲染）；08 待补。等 v2.7 终包与终版真机截图出来后再统一替换（见 §5.3）。

### 5.3 需补拍 / 补做清单

| 优先级 | 待补项 | 做法 / 要求 | 验收 |
| --- | --- | --- | --- |
| P0 | **v2.7 终版真机截图套件** | 在 v2.7 终包安装后，用官方 `/api/screenshot` 重截：MAIN 5H / WK / 30D、DETAIL PULSE、COMMAND DECK Hub、NIGHT DIAL FULL 日/夜、LITE、STALE、ABOUT。可先核对 `design-audit/shots` 是否已是终版；注意 `14_about.png` 目前显示 v2.6.0 | 480×480、版本号一致、无真实会话/凭证/设备 ID 泄露 |
| P0 | **本机 Web 控制台 v2.6+ 整页截图** | 启动 `host_supervisor` 后打开 `http://127.0.0.1:8791/`，用 1440–1536 px 宽窗口截整页（或 16:10 主区域）；截前确认页面不显示真实会话标题/设备 ID/敏感路径，可用任意示例快照但页面自身会标 DEMO/STALE；不要用 v2.4 旧图冒充 | 页面显示版本 2.6+、数据状态与图注一致、脱敏 |
| P0 | **AGENT DECK / 语音叠层脱敏图** | 用中性会话标题（如演示/示例会话）重拍，或经用户确认可公开现有标题；如用演示快照不得宣称真实 LIVE 会话 | 会话标题可公开；保留 S1–S4 / HOLD AI→S1 等界面事实 |
| P1 | **ZERO SWEEP 真机启动录屏/GIF** | 真机重启录屏 1–2 s（30 Hz 分镜）转 MP4/WebM/GIF；若不做，发布图集第 05 张保留 Host 渲染并在图注与正文清楚标注“Host 渲染，非真机截屏” | 不以渲染冒充真机；视频文件小于平台限制 |
| P1 | **16:9 / 1:1 封面终版** | 基于 `covers/cover_draft_16x9.png`、`cover_draft_1x1.png` 与 `cover_16x9_layout_DRAFT.html` 重排：替换 v2.7 终版截屏、去掉 DRAFT 徽标与“v2.7 待发布”占位、更新版本/日期/包信息；第一张图即封面 | 1920×1080 与 1600×1600（或平台要求尺寸）；文字无截断 |
| P1 | **仓库根 LICENSE** | 若确认 Apache-2.0，在 `Arothurk/Agent-Vane` 根目录添加 `LICENSE`（Apache-2.0 全文）并更新 README 许可段；确认版权人署名；字体 OFL 文本随仓库 | GitHub 识别 license；表单选项与仓库一致 |
| P2 | **v2.7 更新日志与验证数字** | 依据 `docs/polish-v2.7.md`（如届时存在）、真机日志与 `evidence/firmware/v2.7/` 填写 §2.6 / §3.6 与正文 `[待补]`；更新 bundle 大小与 SHA-256 | 每个数字有证据路径；不写未验证项 |
| P2 | **发布说明/附件文档** | 可另附 `PUBLISHING.md`/校验和文本作为软件附件；确认表单“固件（Iris）”与“软件附件”不冲突 | 至少 1 个附件；版本号一致 |
| P2 | **去除 DEMO/样例敏感项检查** | 核对全部上传图不存在本机用户名/设备 ID/会话标题/真实路径/凭证；`evidence/...` 路径不写进公开正文（仅内部参考） | 人工逐图检查 |

### 5.4 封面构图描述与生成方案

**16:9 封面（1920×1080；`publish-assets/covers/cover_draft_16x9.png`）**
- 背景：近纯黑（`#050605`）带极轻径向渐晕；左侧信息区、右侧真实截屏拼贴，整体留白 ≥96 px。
- 左侧：左上角 300° 开环小徽标 + `AGENT VANE` / `RUNWAY // 余量开环`；主标题 `TOKEN DIAL`（Rajdhani Bold 164 px）与 `配额罗盘`（Noto Sans SC 800，74 px）；`QUOTA COMPASS` 等宽字距；hairline 分隔；tagline `还剩多少，一眼知道。` + 强调色 `Know your runway.`；说明三行（来源、三窗口与诚实状态、Host Bridge → ESP-Iris RPC → ESP-Mosaico）；底部细线 + `ESP-Mosaico · ESP32-S31 · 480×480 AMOLED` 与版本行。
- 右侧：1 大（MAIN 5H LIVE，520 px）+ 2 小竖排（DETAIL PULSE 270 px、NIGHT DIAL 夜间 270 px），2 px 深灰描边、18 px 圆角；下方小字图注；底部琥珀色说明“真实设备截图来自 v2.6 真机证据；封面排版为草稿，发布前请重截 v2.7 终版”。
- 右上角：`DRAFT 草稿 · 非最终发布素材` 胶囊（终版删除）。
- 配色：骨白 `#EDEAE0`、灰 `#8E938A`、轨道 `#2C312B`、强调色取自真机 LIVE 点的 `#A5CF29`、草稿提示琥珀 `#FFB24A`。
- 可编辑方案：`covers/cover_16x9_layout_DRAFT.html`（内联 CSS、相对引用 `covers/assets/*.png`，Chrome/Edge 打开后以 1920×1080 截屏即可）；亦可用 `tools/build_assets.py` 的 PIL 方案重生成（改 `cover_16x9()` 中素材与文案）。终版请移除 DRAFT 徽标与说明句，换 v2.7 截屏并补 `v2.7.0` 版本信息。

**1:1 封面（1600×1600；`publish-assets/covers/cover_draft_1x1.png`）**
- 顶部：徽标 + `AGENT VANE`；`TOKEN DIAL` + `配额罗盘` 并列；一行 tagline；hairline。
- 中部：2×2 真机截屏网格（各 524 px，间距 28 px）：MAIN 5H、DETAIL PULSE、MAIN 30D、NIGHT DIAL 夜间；每张左下角小胶囊图注。
- 底部：`ESP-Mosaico · ESP32-S31 · 480×480 AMOLED · 真机截屏 v2.6` 与版本/草稿说明；右上角 DRAFT 胶囊。终版同样删除草稿标记并换 v2.7 图。
- 其他：如需方形店铺图标可复用 `token_dial/design/brand/icon-512.png` 或 `icon-64.png`（已核对存在，8-bit RGBA 2,465 B），但需确认品牌资产为最终版。

**生成方式（可复现）**：`python -X utf8 tools/build_assets.py`（Pillow 10.4，字体取 `token_dial/assets/fonts`：Rajdhani-Bold/SemiBold、JetBrainsMono-Medium、NotoSansSC-VF；CJK 通过 `set_variation_by_axes` 调重）。脚本只读取公开仓库证据文件，写入 `publish-assets/`，不改动源文件。

### 5.5 本目录已生成资产索引（`publish-assets/`）

- `gallery/`：01–07 共 7 张发布候选（01–04、06–07 为真机 v2.6 字节级副本；05 为 Host 渲染并已标注）。
- `alternates/`：9 张备选/旧版/渲染/隐私待确认图 + `v27_design_audit/`（生成时已有 01–23 共 22 张设计审计真机采集副本，缺 20 号）。
- `contact_sheets/`：
  - `publish_candidates_contact_sheet.png`（4×2 候选联系表，08 为待补占位）
  - `alternates_contact_sheet.png`（3×3 备选联系表，A3/A4 会话标题在表内已遮罩）
  - `v27_design_audit_contact_sheet.png`（v2.7 design-audit 01–23 / 22 张联系表）
- `covers/`：`cover_draft_16x9.png`、`cover_draft_1x1.png`、`cover_16x9_layout_DRAFT.html`、`assets/`（封面引用的 5 张真机截图副本）。
- `manifest.json`：逐文件来源路径、字节数、SHA-256、类型、图注与说明；`README.md`：素材索引与使用注意；`tools/build_assets.py`：生成脚本。
- 所有副本未修改原图像素；`manifest.json` 中已注明 Host 渲染、网页模拟、旧版浏览器截图与隐私待确认项，不含“v2.7 真机已验证”之类声明。

### 5.6 图注中英对照（8 槽，可直接粘贴到图片描述）

1. `主屏 MAIN · OPENCODE · 5H · 剩余 96% · LIVE / MAIN · OPENCODE · 5H · 96% left · LIVE`
2. `详情 PULSE · 5H/WK 三窗口卡 / DETAIL PULSE · 5H/WK window cards`
3. `NIGHT DIAL 待机 FULL（日间）/ NIGHT DIAL standby FULL (day)`
4. `NIGHT DIAL 待机 FULL（夜间 23:00 · DND 调光）/ NIGHT DIAL standby FULL (night 23:00 · DND dimming)`
5. `ZERO SWEEP 启动分镜（Host 渲染，非真机截屏）/ ZERO SWEEP boot storyboard (host render, not a device capture)`
6. `断流 24 s 保留最后真实读数 STALE ~96% / STALE after 24 s offline, keeps last real reading ~96%`
7. `COMMAND DECK 指令舱 2×3 磁贴 / COMMAND DECK 2×3 tiles`
8. `本机 Web 控制台 127.0.0.1:8791 / Local web console at 127.0.0.1:8791`（待补图）

---

## 6. 待主智能体 / 用户最终确认事项

1. **v2.7 内容与版本号**：确认 v2.7.0 的最终变更、发布日期、验证数字与 bundle（大小/SHA-256）；本文所有 `[待补]` 占位由主智能体在终版证据出来后替换，不提前写“v2.7 已验证”。
2. **发布包选择**：是先上传 v2.6.0 已验证包（`1,572,158 B` / SHA-256 `0D8AFA25…62C7`）还是等 v2.7 终包后一次发布；表单“固件（Iris）”与“软件附件”如何分配（至少 1 个附件）。
3. **截图 v2.7 终版**：确认 `design-audit/shots` 的 01–23（22 张，缺 20 号）是否属于 v2.7 终版（`14_about.png` 目前显示 v2.6.0）；统一替换 `gallery/` 的 v2.6 图与封面草稿。
4. **隐私确认**：
   - AGENT DECK / 语音叠层（现有 v2.6 图与 `v27_design_audit/07_agents.png`）含真实 OpenCode 会话标题；请确认可公开或安排重拍中性标题。
   - 本机 Web 控制台图需用 v2.6+ 重截并检查设备 ID / 本机路径 / 会话标题脱敏。
5. **分类 / 难度 / 标签 / 创作者显示名**：建议 效率工具、进阶、标签见 §4；确认平台创作者名是否为 `Arothurk`。
6. **许可证**：确认 Apache-2.0 并在公开仓库根目录补 `LICENSE` 文件与 README 许可段（当前仅源码 SPDX 头，GitHub API 未识别 license）。
7. **封面与图注**：确认是否采用 v2.6 真机截屏拼贴风格；终版需删除 DRAFT 标记、更新 v2.7 版本行；第 05 张 Host 渲染图是否保留（保留则图注与正文必须标明“Host 渲染/模拟”），或补真机启动录屏。
8. **发布表单勾选项**：允许评论、同步社区、开发者共创计划授权与《项目上传及内容审核规则》《Mosaico 社区发布协议》需用户本人确认；只保存草稿不提交审核，或由主智能体按用户指示操作。
9. **外部链接**：是否加入 GitHub Issues、文档站点或演示视频链接；正文中不要引用内部本机路径（本文只在内部资料索引处出现）。
