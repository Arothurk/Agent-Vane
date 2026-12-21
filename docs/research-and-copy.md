# Token Dial / 配额罗盘 — 调研与文案（research-and-copy）

> 日期：2026-12-21（Asia/Shanghai） · 对应：`docs/DESIGN_BRIEF.md` v0.1.0、`design/tokens.json` 0.1.0
> 范围：设计调研证据、参考转译、仪表/竞品启示、双语文案与口径；**不含固件实现与设备签收**。
> 配套机读文案：`docs/copy-matrix.json`（`states` / `screens` / `settings` / `pairing` / `about` / `errors`）。

## 1. 调研摘要与证据口径

### 1.1 六路调研结论（2026-12-21）

**① X / Hacker News / Product Hunt：需求真实，但“焦虑”叙事已饱和。**

- HN：`Show HN: Claude Code Usage Monitor` **245 分 / 135 评论**（2025-06-19，[item 44317012](https://news.ycombinator.com/item?id=44317012)）；`Ccusage: A CLI tool for analyzing Claude Code usage...` **75 分 / 30 评论**（2025-07-18，[item 44610925](https://news.ycombinator.com/item?id=44610925)）；`Busy Bar` **299 分 / 156 评论**（2025-04-10，[item 43643534](https://news.ycombinator.com/item?id=43643534)）；TRMNL 两次 Show HN 分别 **21 分 / 16 评论**（[item 42137513](https://news.ycombinator.com/item?id=42137513)）与 **85 分 / 24 评论**（[item 43781465](https://news.ycombinator.com/item?id=43781465)）。Clawdmeter / ClawPal / AgentDeck（puritysb）在 HN Algolia 搜索中未见对应高分主贴（命中多为同名项目或极低分帖）。
- Context：`ChatGPT and Codex usage limits merging` **236 分 / 175 评论**（2026-10-31，[item 50320588](https://news.ycombinator.com/item?id=50320588)）说明“限额/合并窗口”仍是高频痛点。
- Product Hunt：Busy Status Bar **215 分、日榜 #15**（2024-10-15，[PH 页](https://www.producthunt.com/products/busy-status-bar/launches/busy-status-bar)）；Usagebar **166 分**（2026-01-22，[PH 页](https://www.producthunt.com/products/usagebar)，菜单栏 Claude 配额）；CodexBar Lite **86 分、日榜 #13**（2026-07-26，[PH 页](https://www.producthunt.com/products/codexbar-lite/launches/codexbar-lite)）；TRMNL **16 分**（2024-06-25，[PH 页](https://www.producthunt.com/products/trmnl/launches/trmnl)）。配额追踪集中在 macOS 菜单栏，**物理桌面仪表**仍稀缺。
- X（未登录只能读到公开单帖）：Nav Toor 的 CodexBar 单帖 **272.4K 查看**（2026-02-25，[原帖](https://x.com/heynavtoor/status/2026658264264696155)）；TechCrunch 报道 Clawdmeter 单帖 **12.2K 查看**（2026-05-14，[原帖](https://x.com/TechCrunch/status/2055002626245455876)）；Om Patel 的 Clawdmeter 单帖（2026-05-12，[原帖](https://x.com/om_patel5/status/2054027527585145339)）在夸硬件之后写 **“i also don't need MORE claude usage anxiety”**——用户要的是“有数”，不是被催命。
- 结论：Token Dial 不做“配额焦虑仪表”，而做**一张诚实的余量仪表**：L1 一眼看到 剩余% / ETA / 重置，L2/L3 才展开；默认静音，缺数/过期说清楚。

**② YouTube：评测以“省心 / 专注 / 桌面玩具”叙事为主，实时配额仍小众。**

- TRMNL 评测播放最高但多为泛科技/赞助内容：Brian Tong《TRMNL - The Clever E-Ink Display...》抓取时约 **2.3 万次**（2025-12-04，描述含推广链接，[视频](https://www.youtube.com/watch?v=tib8tHqVKMc)）；Kit Betts-Masters 约 **2.7 万次**（2025-02-14，含推广码，[视频](https://www.youtube.com/watch?v=gqbytd9T2ik)）。TRMNL X 面向 AI Agent 的评测《TRMNL X Review: The E-Ink Dashboard for My AI Agent (Claude, Codex)》（JSyntax，2026-11-16，[视频](https://www.youtube.com/watch?v=re80pWl-9SI)）抓取约 **4K 次**，并把 **“Not real-time”** 列为短板——实时仪表有机会，但不能“假实时”。
- Clawdmeter 相关 Shorts 抓取 **6,829 次**（2026-05-12，[视频](https://www.youtube.com/shorts/8UjwPz32hfE)）；Claudinho 等“Claude 桌宠”教程播放很低（抓取 66 次，[视频](https://www.youtube.com/watch?v=9ZmVUXjypNw)）。像素角色是记忆点，也是“玩具 / 催命”联想的来源。
- Busy Bar：Flipper BUSY Bar 评测约 **1.3 万次**（David Tabachnikov，[视频](https://www.youtube.com/watch?v=ZUn993_OHAw)）；Mukul Sharma《This is the Busy Bar》约 **5.7K 次**（2026-10-15，[视频](https://www.youtube.com/watch?v=b51Sbh2n3KU)）。其余多为“值不值 $249”的泛生产力评测，关注实体按键、番茄钟与 DND，而非配额。
- 结论：视频/演示需要“3 秒看懂”的主屏与可切换状态（正常→收油→收尾→停火→离线/演示），不靠常驻动画；物理单键、触感与清晰的配对流程是天然演示点。

**③ GitHub / 工具：八个直接竞品与近邻（Stars/Forks 为 2026-12-21 GitHub API 抓取，易变）。**

| 项目 | Stars / Forks | 许可 / 语言 | 关键做法与教训 |
|---|---|---|---|
| [ccusage](https://github.com/ccusage/ccusage) | 19,995 / 986 | MIT · Rust | 本地 CLI，支持约 20 个 agent 数据源；`blocks` 看 Claude 5h 计费窗；文档明示“仅本地文件、费用为估算、可能不等于实际账单”。强在报告，弱在“当下是否该收手”的即时状态。 |
| [CodexBar](https://github.com/steipete/CodexBar) | 23,858 / 2,348 | MIT · Swift | macOS/Linux 菜单栏；按 provider 标来源（`oauth/web/cli/local` 等）；`On pace / X% in deficit / X% in reserve / Runs out in …` 节奏语义；窗口 <3% 不计算 pace；刷新失败图标变灰并可叠加事故标记。多 provider 密度高，不适合 480 方屏整页照搬。 |
| [Claude-Code-Usage-Monitor](https://github.com/Maciek-roboblog/Claude-Code-Usage-Monitor) | 8,835 / 465 | MIT · Python | 终端实时监控、预测与阈值告警，隐私优先；代表“提醒式”传统监控路线，信息密度高。 |
| [Clawdmeter（硬件）](https://github.com/HermannBjorgvin/Clawdmeter) | 2,437 / 435 | API 未返回 SPDX · C | ESP32-S3 + 2.16" 480×480 AMOLED；蓝牙配对（伪装键盘）；Clawd 像素动画随用量加速；中键轮换动画/用量/蓝牙页。验证了 480 方屏桌面配额硬件有需求（TechCrunch 报道），但角色动画与蓝牙 HID 配对是双刃剑。 |
| [Clawdmeter（桌面）](https://github.com/weltern/Clawdmeter) | 34 / 4 | MIT · Python | 托盘应用；Overage 时该窗口条清空并从左重填红色；默认 50% 琥珀、80% 红，Pace marker 可关；同类命名多（ClaudeMeter / Clawdmeter / claude-meter），品牌辨识度是教训。 |
| [ClawPal](https://github.com/Kaayoos/ClawPal) | 128 / 11 | GPL-3.0 · C | ESP32-S3 桌宠（800×480）；PC companion 经局域网 WebSocket 推快照；**10 秒无有效帧显示 PC 离线**；缓存读数显示真实年龄并存 30 分钟后过期；Live Claude limits 默认关闭、凭证只在 PC；帧大小上限 6144B。 |
| [AgentDeck（puritysb）](https://github.com/puritysb/AgentDeck) | 318 / 70 | MIT · TypeScript | 会话与配额分家；`DESIGN.md` 规定颜色永远按 **used** 计算、配额颜色稳态（耗尽也不脉冲红）；缺失/过期/陈旧统一灰色且优先于 inactive；`!` 临界、`?` 陈旧；未知不伪造。多表面（Mac/手机/Stream Deck/TRMNL/ESP32）说明“一个 hub + 多种显示”是趋势。 |
| [Busy Bar](https://github.com/busy-app/busybar-firmware) | 219 / 43 | NOASSERTION · C | Flipper 生态生产力像素条；官方 HTTP API + 设备内 JS Apps + Matter；2026 年开售，零售价 $249（[WIRED](https://www.wired.com/story/busy-bar-is-a-gadget-to-get-people-to-leave-you-alone)、[The Verge](https://www.theverge.com/tech/957784/flipper-devices-busy-bar-productivity-multitool-timer-led-display-presale)）。证明“物理状态显示 + 开放 API”有市场，但它没有配额模型，复杂 App 生态不是首版任务。 |
| [TRMNL](https://github.com/usetrmnl/trmnl-firmware) | 1,237 / 298 | GPL-3.0 · C | 7.5" 单色 e-ink；“Clarity, at a glance”、一次只显示一件事/插件轮播；BYOD 许可一次性 $50；内容按刷新周期更新，本身不实时。适合低频信息，实时余量与节奏预警恰是其短板。 |

- 结论：社区已验证“配额可见”是刚需；尚未被占据的是 **主机持凭证 + 设备只读快照 + 三通道状态 + 低压力文案 + 480 方屏仪表** 的组合。ccusage 负责历史账，CodexBar 负责菜单栏多 provider 密集信息，Token Dial 负责桌面上“安静、可信、能提前提醒收油”的那块表。

**④ 仪表与数据可视化：从“能画”到“可信”。**

- **Grafana Gauge**：阈值驱动颜色，但 `No value` 默认显示 `-`（空值/缺值不等于 0）；社区里把 no-value 设成 100 曾导致无数据误触发红色告警。→ Token Dial 缺失只显示 `—` 或等待快照，绝不显示 0%；取“最后有效值”时必须带观测时间（[Gauge 文档](https://grafana.com/docs/grafana/latest/panels-visualizations/visualizations/gauge/)、[阈值文档](https://grafana.com/docs/grafana/latest/panels-visualizations/configure-thresholds/)、[标准选项/No value](https://grafana.com/docs/grafana/latest/panels-visualizations/configure-standard-options/)）。
- **Carbon Design System**：状态不能只靠颜色，至少组合符号/形状/颜色/文字中的三类；非文本对比 ≥3:1。→ Token Dial 用“色 + 形状/纹理（斜线 hatch、双刻度、虚线、`◌`）+ 文字（chip/行文案）”三通道（[Status indicators](https://www.carbondesignsystem.com/building-blocks/core/patterns/status-indicators)、[Data viz palettes](https://carbondesignsystem.com/data-visualization/color-palettes)）。
- **Material 3 Progress**：区分 determinate（已知进度）与 indeterminate（未知等待）；进度指示要有说明“是什么进度”的可访问名称与足够对比。→ 首次快照前用不确定占位，不画假进度；数值只在 determinate 且新鲜时出现（[Accessibility](https://m3.material.io/components/progress-indicators/accessibility)）。
- **Apple HIG**：Complications / Widgets 只放“一眼需要”的关键动态信息；平衡密度，避免把 widget 当 App 首页；Always-On 场景注意隐私。→ L1 只留 剩余% / ETA / 重置 / 次窗口条；详情、费用、来源下放 L2/L3（[Complications](https://developer.apple.com/design/human-interface-guidelines/complications)、[Widgets](https://developer.apple.com/design/human-interface-guidelines/widgets)）。
- **NN/g**：更大的字、常规字宽、全大写更易扫读（glanceable reading）；仪表先服务前注意视觉（长度、二维位置、强对比）。→ 104px Rajdhani 巨数 + 16–24px 大写等宽标签；主弧用长度编码剩余，配文字标签，不靠颜色单独表意（[Glanceable fonts](https://www.nngroup.com/articles/glanceable-fonts)、[Dashboards](https://www.nngroup.com/articles/dashboards-preattentive/)、[Complex apps](https://www.nngroup.com/articles/complex-application-design)）。
- **WCAG**：颜色不能是唯一的信息载体；非文本对比 ≥3:1。→ 状态色永远配文字或纹理；本文 §3 末已复核关键前景/背景对比度（[Use of Color](https://www.w3.org/WAI/WCAG22/Understanding/use-of-color.html)）。

**⑤ Mosaico 平台与社区：有“配额仪表”先例，缺“可信的桌面仪表”。**

- 平台：ESP-Mosaico 于 **2026-10-20** 正式发布（[Espressif 新闻稿](https://www.espressif.com/en/news/ESP_Mosaico_Release)）；ESP32-S31、2.16" 480×480 AMOLED 触摸屏、65 mAh 电池、双扩展槽；官方入口包括 [mosaico.ai 指南](https://mosaico.ai/zh-hans/guide)、[社区讨论](https://mosaico.ai/en/community/discussions)、[ESP-Mosaico GitHub](https://github.com/esp-mosaico)、[ESP-Claw](https://github.com/espressif/esp-claw) 与 [ESP-Claw Skills Lab](https://skills-lab.esp-claw.com/)。
- 社区先例（本地研究存档，`.research/skills/`）：Skills Lab 已有 `Token Usage` skill（Cursor/Codex 活动、DeepSeek 余额、站立提醒、天气；依赖 PC 上 token usage HTTP server，设备跑异步 LVGL dashboard，安装器还会复制 persona、写记忆、整点发问候信）与 `Codex Usage` 应用（5h+周配额、约 60 秒刷新、LVGL 像素风页面；配套插件见 [2002-luzi/codex-plugins](https://github.com/2002-luzi/codex-plugins)）。二者证明了需求，但都没有定义统一的 **只读归一化快照 / 凭证隔离 / stale-offline 语义 / 480 方屏三层 IA**。
- 硬件/运行时事实（本地基线 `docs/mosaico-tech/design/hardware-and-runtime-facts.md`、`docs/mosaico-tech/skill/references/runtime-and-limits.md`，2026-10-23/24）：单 Lua 脚本 **<64KB**，大帧表/数据放 `/nand` 运行时加载；`display.open` 独占且成功返回 **userdata**（判 `ok and ~= nil`）；坐标必须整数；Lua 数字是 float32，计时用 `system.millis()`；先 `display.open` 再 `load_state()`；Lua 无 BLE / ESP-NOW / IMU binding；锁屏/充电时 display 由 Hub 持有；刷机需 USB 下载模式且与摄像头互斥。→ 设计上必须：GSP scene + Canvas dial 为主（Raylib Lite 回退，不同时跑两个 presenter）；整屏静态、仅过渡 ≤30fps、大部分时间不重绘；设备只显示归一化只读快照，不落凭证/prompt/项目名。
- 社区实测（第三方，[少数派](https://sspai.com/post/115437)、[The Embedded Rustacean](https://blog.theembeddedrustacean.com/unboxing-esp-mosaico-chatcoding-vibecoding)）：长文多聚焦“AI 写固件 / ChatCoding vs VibeCoding”；实测提到电池续航 **<30 分钟**、进下载模式与工具链坑、ChatCoding 硬件识别不稳。→ 更坚定“USB 常电桌面仪表”的定位，不依赖电池长续航。
- 机会：把 Token Dial 做成 **可安装 Idea / 原生桌面 App 的高质量样例**（zh-CN + en、离线可验证 `.irisfw`、`mosaico-ideas.json`、64×64 图标、OFL 字体）；本轮只交付设计与文案，不写固件。

**⑥ 信息架构竞品：从“看什么”到“何时打断”。**

| 产品 | 首屏主角 | 层级 / 导航 | 状态与可信度 | 对 Token Dial 的启示 |
|---|---|---|---|---|
| TRMNL | 一个插件 / 一条信息 | 手机配网 + 播放列表轮播 | 刷新周期长；旧内容可见但不实时 | 保持“一件事”；Token Dial 需要实时/近实时刷新与明确 stale |
| Busy Bar | 忙/闲状态 + 计时 | 实体按键 + App / HTTP API / JS Apps | 设备/通知状态，无配额语义 | 单键切换值得学；首版不做 App 平台 |
| CodexBar | 菜单栏图标 + 多 provider 下拉 | 菜单栏 / 概览 / Usage & Spend | 来源标签、失败变灰、事故标记、reset 倒计时、pace | 来源、节奏词、失败降级直接可用；主屏收敛为最多两个窗口 |
| Clawdmeter（硬件/桌面） | 像素角色/动画或托盘条 | 按钮轮换三屏；托盘多视图 | 用量来自本机 OAuth / 日志；桌面版有 overage 重置条 | 角色易招“焦虑/玩具”联想；overage 与 pace marker 可借鉴，不做角色 |
| ClawPal | 桌宠 + 5 个常驻应用 | Home / 应用自动打开；等待任务全屏提醒 | 10s 离线、30min 缓存过期；实时限额默认关 | 年龄/过期语义可学；首版专注配额，不做任务控制 |
| AgentDeck | “哪个会话需要我” | 会话优先，配额 gauge 辅助 | used 口径、灰=未知/陈旧、稳态不闪红 | 配额不是会话状态；稳态、灰优先、不脉冲 |
| ccusage / Claude-Code-Usage-Monitor | 报表 / 实时 TUI | CLI 报告，再进详情 | 本地数据、估算非账单；预测需样本 | 估算/账单分离；预测只在样本足够时出现 |

- 结论：Token Dial 的 IA 定稿为 **L1 余量罗盘（唯一主角）→ L2 PULSE（实时）/ LEDGER（账本）→ L3 Command Deck（亮度/语言/声音/触感/静音时段/演示/配对/关于）→ Pairing 六位码**；任何会话、项目名、prompt、token 明细或费用不得回到 L1。

### 1.2 证据口径与局限（随文引用）

- **不可横向比较**：YouTube 播放量、GitHub Stars/Forks、HN 分数/评论数、Product Hunt 票数、X 查看数分属不同平台、不同时间窗与不同人群，不可相加、不可给产品排名；本文只作“有无需求 / 何类叙事”的质性证据。
- **时点性**：Stars、播放量、HN/PH 票数、X 查看数抓取于 2026-12-21，都会变动；截图与页面 UI 可能更新。例如 Clawdmeter 在 2026-05-14 TechCrunch 报道时作者自报 800+ Stars，与 12-21 API 的 2,437 不矛盾，仅时点不同。
- **部分自报**：X 用户对 CodexBar 精度“约 98% 匹配”的体验、README 里的“隐私优先/不上传”、PH 页面产品描述均属作者或用户自报，未经独立审计；ccusage 文档也说明费用为估算、可能不反映实际账单。
- **截图未逐一目视**：本轮以公开文本（README/文档/搜索摘要/页面文本）与 API 数据为主，未逐帧看完所有 YouTube 视频或逐张目视每个产品/游戏截图；UI 细节仅用于提炼模式，不作像素级抄写依据。
- **X 无登录**：仅通过公开搜索/单帖页面核实少量单帖（TechCrunch、Om Patel、Nav Toor 等），无法查看完整时间线/回复，也不做样本统计；查看数/互动数为单次页面读数。
- **GitHub 限流**：GitHub REST API 未认证额度为 60 次/小时；本轮在额度内抓取，之后复现可能被限流，请带 `User-Agent` 并留出额度。
- **非官方/变动信息**：少数派、Embedded Rustacean 等为第三方实测/评测，硬件细节以 Espressif 官方文档 + 本地真机记录为准；官网 CSS 参考色来自 2026-12-21 抓取的公开样式表，可能随官网改版变化。

## 2. 三款参考游戏的设计转译表

> 抓取日期 2026-12-21；hex 来自官网公开 CSS/HTML（来源 URL 见下），**只作内部设计方向参考**。三款游戏及其名称、标志、角色、字体、素材、音乐均受各自权利人保护，**不得**在 Token Dial 的产品界面、品牌、素材或宣传中照搬或暗示联名。Token Dial 只用 `assets/fonts/` 的 OFL 字体：**Rajdhani**（显示数字/标签）、**JetBrains Mono**（微数据/时间）、**Noto Sans SC**（中文）；许可全文随字体分发。

| 参考 | 官网 CSS 参考色（实测） | 可取原则 | 避免元素 | Token Dial 的具体映射 |
|---|---|---|---|---|
| **Marathon**（Bungie）<br>[官网](https://marathonthegame.com/) · [CSS](https://marathonthegame.com/_next/static/chunks/0gtu6cc4cxdsl.css) | `#C0FE04` 荧光黄绿（信号）、`#F24723` 橙红（警戒）、`#1C1C1C` / `#717171` 深灰与灰（页面内联另有 `#F30041` 小面积点缀） | 纯黑底、巨大数据数字、硬网格、单一酸性信号色、斜线 hatch 警示、点阵微细节、受控的一次性 glitch | 标志/角色、专有字体（“fontslop”）、持续 CRT 扫描线或频闪、整屏荧光 | `void #000000` 黑底；`signal #C7FF3A` 只做实时点/CRUISE chip/焦点/8px 端帽；`over #FF2E4C` 为警戒红；45° / 全幅 **斜线 hatch** 表达 80%+ 与 over；over 进入时一次性 100ms 切片 glitch；硬网格 = 外圈刻度/分隔线；不抄字标、角色或字体 |
| **ARC Raiders**（Embark Studios）<br>[官网](https://arcraiders.com/) · [CSS](https://assets.arcraiders.com/_next/static/css/0ad19078b0606a42.css) | `#ECE2D0` 骨白/奶油、`#130918` 深墨紫黑、`#F1AA1C` 琥珀金；页面内联另有 `#FF5600` / `#C82451` 等点缀色（仅少量） | 骨白/奶油的温度、琥珀金暖意、模拟仪表感、阻尼过渡（无弹簧/回弹）、可选继电器/咔嗒声、纸条式次级数据条、冷数字 vs 暖材质对比 | 标志/角色/机器人美术、默认整屏亮底（纸色铺底）、重度拟物/噪点堆叠 | 主界面仍黑/碳底（`void/carbon/panel`）；`bone #F0EEE4` 为正文与正常弧、`ash #8A8F98` 次级标签；`paper #ECE2D0 / ink #130918 / gold #F1AA1C` 仅留给 phase-2 “FIELD SLIP” 可选主题；重置/周条用纸条感等宽行；过渡 160–360ms ease-out；声音默认关，开启后仅允许一次柔和单音/低闷声，不采样游戏音效 |
| **Cyberpunk 2077**（CD Projekt Red）<br>[官网](https://www.cyberpunk.net/us/en/) · [CSS](https://www.cyberpunk.net/build/home12-420d11ff33a0aebe6228.css) | `#FCEE0A` 黄（该 CSS 出现 **49 次**，主角级）、`#00F0FF` 青（**19 次**，次信号）、`#FE1038` 红（**1 次**，稀有警示）；另有 `#FF6000`（1 次）等 | 把黄/青/红限定为功能语义色、分段/胶带式读数、短暂技术括号（framing brackets）、事件级 glitch ≤100ms | Kiroshi / Relic / Braindance 等名称与术语、霓虹渐变、整屏黄黑海报皮、永久扫描线、洋红 wash | `caution #FFC400`（80% 黄）、`sync #4DE8FF`（桥接/配对/演示青，仅小面积）、`over #FF2E4C`（超限红）、`critical #FF6A00`（95% 橙）；分段条/刻度；恢复时一次性青色括号 160ms；over 一次性 100ms glitch；**无**渐变/霓虹/扫描线/洋红；每个状态同时带文字（CRUISE / EASE OFF / …） |

- **色值独立**：Token Dial 的色值以 `DESIGN_BRIEF` / `tokens.json` 为准，与参考官网 hex 独立，不是从官网取色（例如 `signal #C7FF3A` ≠ `#C0FE04`、`bone #F0EEE4` ≠ `#ECE2D0`、`sync #4DE8FF` ≠ `#00F0FF`、`caution #FFC400` ≠ `#FCEE0A`）；借鉴的是原则与节奏，不是具体 hex。
- **不可照搬清单**：不使用三款游戏的名称作产品名/主题名/状态名；不使用其 logo、字标、角色、截图、UI 图标、纹理、字体文件、音乐或音效；不做像素角色/桌面宠物（Clawd 等第三方角色同样不用）；不暗示任何合作、赞助或背书。状态命名只用 Token Dial 自己的 `CRUISE / EASE OFF / WRAP UP / HOLD / STALE / OFFLINE / DEMO`。
- **音乐/音效**：不提供背景音乐/循环音轨；如用户开启声音，只允许设计基线里的**可选单次**提示音（柔和单音、低频闷声、最多 3 短 1 长），全部由程序合成而非采样；默认静音。
- **字体替代**：游戏专有字体一律不用；Token Dial 用 OFL 1.1 的 Rajdhani Bold/SemiBold（数字/标签）、JetBrains Mono Medium（微数据/时间）、Noto Sans SC（中文）；英文微标签全大写、等宽、+0.06em 字距；关键中文正文不低于 18–22px。
- **动效边界**：只在状态变化/过渡时动画；一次状态自检 900ms 只播一次；glitch/切片 ≤100ms 只播一次；无循环频闪（≤1Hz），稳态除 live/status 点外不重绘；无弹簧/回弹。

## 3. 仪表与竞品启示（可执行规则 + 来源）

| 做法 / 教训 | 证据（来源标签） | Token Dial 的落地 |
|---|---|---|
| **来源标签与年龄** | CodexBar 按 provider 标注 `oauth / web / cli / local` 与刷新策略（[providers.md](https://github.com/steipete/CodexBar/blob/main/docs/providers.md)）；ccusage 声明“只读本地文件”；Token Dial 架构概要 | 每条快照带 `source`（`OFFICIAL` / `LOCAL EST.` / `BRIDGE`）与 `observed_at`（观测时间/年龄）；L2 固定 `SOURCE OFFICIAL · OBS 14:02:11`；L1 只显示 `● LIVE 14:02`，不上 token/费用 |
| **旧值变灰不清零** | ClawPal 缓存读数显示真实年龄、30 分钟后过期；CodexBar 刷新失败图标变灰/事故标记（[ui.md](https://github.com/steipete/CodexBar/blob/main/docs/ui.md)）；AgentDeck 灰=未知/陈旧优先 | stale/offline 保留上次读数：数字 55% 不透明度 + `~` 前缀；chip 明示快照过期/桥接离线 + 最近同步时间；硬过期改 `窗口已重置 · 等新读数`；绝不把旧值当实时 |
| **缺失 ≠ 0** | Grafana `No value` 默认 `-`；AgentDeck “Missing or unverified quota stays absent, never zero”；Material 区分 determinate/indeterminate | 缺失只显示 `—` / `等待首次快照`；0% 只在确认已触顶/窗口耗尽时出现；不用空数据触发告警或变色 |
| **告警去重、一次性** | AgentDeck 配额色稳态、耗尽也不脉冲红（[DESIGN.md](https://github.com/puritysb/AgentDeck/blob/master/DESIGN.md)）；Clawdmeter 配套插件首次越过阈值只通知一次；CodexBar 窗口 <3% 不算 pace | used 阈值 + 60s 滞回；同一窗口同一状态只触发一次；80% 一次 900ms 自检；95% 状态点 0.5Hz 最多 30s；over 100ms 一次 glitch；不重复响/震 |
| **默认静音、选择加入** | DESIGN_BRIEF（默认工作模式静音）；ClawPal Live limits 默认关闭；Clawdmeter hooks opt-in（[user guide](https://github.com/HermannBjorgvin/Clawdmeter/blob/main/docs/user-guide.md)） | 声音默认 OFF；仅用户开启后按状态给可选单次音；触感遵守 Vibe 设置、静音时段 22:00–08:00、face-down 不震；正常刷新/未配对/stale/offline/demo 一律不震不响 |
| **节奏预警（pace）** | CodexBar `On pace / deficit / reserve / Runs out in …`；Clawdmeter pace marker 可关；DESIGN_BRIEF 的 G > +5pp / ETA 早于重置 | 仅样本可靠时显示 `OUT ≈ 23m`（取整 5 分钟）；pace 预警 `▲ EASE OFF · 收油`，ETA 线用琥珀；不把 burn rate/成本放 L1；ETA 不可靠显示 `—` |
| **主窗口选择** | CodexBar 自动选最高用量/可配置；DESIGN_BRIEF 的“most constrained window + 60s hysteresis” | L1 主弧只画最受限窗口：超限 > 最早预计耗尽 > 剩余最低；顶栏始终写当前窗口（`CLAUDE CODE · 5H` / `WK`）；切换带 60s 滞回，避免 5H/WK 来回跳；次窗口用底部 10 段条 `WK 41% · 3d04h` |
| **报告与仪表分离** | ccusage 报告 + “非账单”声明（[ccusage guide](https://ccusage.com/guide/)）；Clawdmeter/CodexBar 的 Stats / Usage & Spend 另开视图；AgentDeck 会话优先、配额辅助 | L1 只余量；L2 PULSE 放 burn/ETA/来源/年龄；L2 LEDGER 汇总 token 与 `EST.` 费用；`EST. 非账单 / estimate, not a bill` 常驻；不显示 raw logs/项目名/prompt |
| **隐私与凭证边界** | CodexBar 本机读取/默认本机解析；ClawPal 凭证只在 PC、设备只收快照（[PROTOCOL.md](https://github.com/Kaayoos/ClawPal/blob/main/docs/PROTOCOL.md)）；Token Dial 架构概要 | Host Bridge 持 OAuth/凭据；设备只收只读 normalized snapshot；USB Iris RPC 主 / Wi-Fi TCP 备；配对 6 位码 120s；设备/日志/截图不得含 token、邮箱、项目名、prompt；不写真实缓存 |
| **不做角色/不制造焦虑** | X 单帖“i also don't need MORE claude usage anxiety”；Clawdmeter/ClawPal 角色化带来的“玩具/催促”联想；AgentDeck 稳态原则 | 不做吉祥物/宠物/内疚文案；不写“AI 太累 / 别让它难过 / 快没额度了！”；平静陈述事实 + 可选一次轻提示；中文优先、克制、无感叹号 |

**关键来源（官方 / 仓库 / 文档，均于 2026-12-21 打开）**

- GitHub API：`https://api.github.com/repos/<owner>/<repo>`（ccusage、CodexBar、Claude-Code-Usage-Monitor、HermannBjorgvin/Clawdmeter、weltern/Clawdmeter、ClawPal、AgentDeck、busy-app/busybar-firmware、usetrmnl/trmnl-firmware；字段 `stargazers_count/forks_count/license/created_at/pushed_at`）。
- 产品/工具：[CodexBar providers](https://github.com/steipete/CodexBar/blob/main/docs/providers.md) · [CodexBar UI](https://github.com/steipete/CodexBar/blob/main/docs/ui.md) · [ccusage guide](https://ccusage.com/guide/) · [ClawPal](https://github.com/Kaayoos/ClawPal) · [ClawPal PROTOCOL](https://github.com/Kaayoos/ClawPal/blob/main/docs/PROTOCOL.md) · [AgentDeck DESIGN](https://github.com/puritysb/AgentDeck/blob/master/DESIGN.md) · [Clawdmeter user guide](https://github.com/HermannBjorgvin/Clawdmeter/blob/main/docs/user-guide.md) · [Busy Bar HTTP API](https://docs.busy.app/bar/dev/http-api) · [Busy Bar JS apps](https://docs.busy.app/bar/dev/js-apps) · [TRMNL BYOD](https://docs.trmnl.com/go/diy/byod)。
- 设计系统/可视化：[Grafana Gauge](https://grafana.com/docs/grafana/latest/panels-visualizations/visualizations/gauge/) · [Grafana thresholds](https://grafana.com/docs/grafana/latest/panels-visualizations/configure-thresholds/) · [Grafana standard options](https://grafana.com/docs/grafana/latest/panels-visualizations/configure-standard-options/) · [Carbon status indicators](https://www.carbondesignsystem.com/building-blocks/core/patterns/status-indicators) · [Material progress accessibility](https://m3.material.io/components/progress-indicators/accessibility) · [Apple HIG complications](https://developer.apple.com/design/human-interface-guidelines/complications) · [NN/g glanceable fonts](https://www.nngroup.com/articles/glanceable-fonts) · [NN/g dashboards](https://www.nngroup.com/articles/dashboards-preattentive/)。
- 媒体/社区（仅作背景）：[TechCrunch Clawdmeter](https://techcrunch.com/2026/05/14/clawdmeter-turns-your-claude-code-usage-stats-into-a-tiny-desktop-dashboard/) · [WIRED Busy Bar](https://www.wired.com/story/busy-bar-is-a-gadget-to-get-people-to-leave-you-alone) · [The Verge Busy Bar](https://www.theverge.com/tech/957784/flipper-devices-busy-bar-productivity-multitool-timer-led-display-presale) · [少数派 ESP-Mosaico](https://sspai.com/post/115437) · [The Embedded Rustacean](https://blog.theembeddedrustacean.com/unboxing-esp-mosaico-chatcoding-vibecoding) · [Espressif 发布稿](https://www.espressif.com/en/news/ESP_Mosaico_Release)。

**色彩对比度复核**（WCAG 相对亮度，2026-12-21 按 `design/tokens.json` 计算）：`bone/void` 18.06:1、`ash/void` 6.46:1、`signal/void` 17.79:1、`caution/void` 13.15:1、`critical/void` 7.31:1、`over/void` 5.75:1、`sync/void` 14.30:1；`bone/carbon` 15.47:1、`ash/carbon` 5.54:1、`over/carbon` 4.92:1。`track/void` 1.54:1 仅作底槽、不承载文字；关键文字均 ≥4.5:1，非文本状态元素配形状/纹理或文字且 ≥3:1。

## 4. 文案原则与完整双语文案表

### 4.1 原则（copy review checklist）

1. **中文优先、克制**：默认中文为主；英文微标签用大写等宽（+0.06em 字距）；两者并列用 ` · ` 连接（如 `CRUISE · 巡航`）。简短句尾可省略标点，完整英文句子用句点。
2. **只陈述事实，不制造焦虑**：禁止感叹号；禁止“快没额度了！”“AI 太累了，让它休息”“别让 AI 白等”等拟人化内疚/催促；禁止“OK”填充；不预测“你还能浪费多少时间”。
3. **数字口径唯一**：L1 百分比一律是**剩余**（`100 − used`），整数；只有确认已触顶/窗口耗尽才显示 0%。ETA 取整 5 分钟且必须带 `≈`；样本不足/不可靠显示 `—`；重置 <1h 用 `Xm`、≥1h 用 `XhYYm`、≥1d 用 `XdHHh`，能放绝对本地时间就写 `HH:MM`（如 `22:40`）。
4. **缺失/过期诚实**：缺失一律 `—` 或“等待首次快照”，绝不显示 0%；stale/offline 保留旧值但加 `~`、55% 不透明度、带 `◌` chip 与年龄/最后同步时间；硬过期改 `窗口已重置 · 等新读数`。
5. **状态三通道**：文字必含状态词/符号（`▲ / ▲▲ / ✕ / ◌`）+ 数字/时间；色彩只作第三通道（`sync` 青仅小面积用于配对/桥接/演示）。
6. **费用永远是估算**：`EST. 非账单 / estimate, not a bill`；绝不把本地 token 估算写成账单或精确扣费。
7. **默认静音与隐私**：声音默认 OFF；正常刷新、未配对、stale、offline、demo 不震动/不响铃；隐私句固定为 `配额在这里，凭证留在主机。/ Quota here. Credentials stay home.`。
8. **用词口径**：L1 主标签沿用 `LEFT · 剩余`；80%/95% 状态行沿用 DESIGN_BRIEF 的“余量 X%”；隐私/quota 统一用“配额”；“触顶/回满/停火/收油/收尾”不改写为军事或惩罚语气。

### 4.2 状态文案（`states`；百分比均为剩余，括号内为触发 used 口径）

| 键 | EN | 中文 | 使用场景 |
|---|---|---|---|
| `normal.chip` | `CRUISE` | `巡航` | 常态 chip；合成 `CRUISE · 巡航` |
| `normal.main_line` | `64% left · resets in 2h 14m` | `剩余 64% · 2 小时 14 分后重置` | L1 状态行（used<80%，pace G ≤ +5pp） |
| `normal.sub_line` | `RESET 02:14:08 → 22:40` | `重置 02:14:08 → 22:40` | 主表盘下方重置行 |
| `pace.chip` | `▲ EASE OFF` | `▲ 收油` | 合成 `▲ EASE OFF · 收油`（G>+5pp 或 ETA 早于重置） |
| `pace.main_line` | `52% left · out in ≈40m` | `剩余 52% · 约 40 分钟后用尽` | L1 节奏预警主行 |
| `pace.sub_line` | `OUT ≈ 40m` | `≈ 40 分钟后用尽` | ETA 行（琥珀）；可靠时取整 5 分钟 |
| `warn80.chip` | `▲ EASE OFF` | `▲ 收油` | 合成 `▲ EASE OFF · 收油`（used ≥ 80%） |
| `warn80.main_line` | `20% left · resets 22:40` | `余量 20% · 22:40 重置` | L1 80% 档主行 |
| `warn80.sub_line` | `Wrap it up.` | `收个尾，留点余量。` | 80% 简短提示 |
| `crit95.chip` | `▲▲ WRAP UP` | `▲▲ 收尾` | 合成 `▲▲ WRAP UP · 收尾`（used ≥ 95%） |
| `crit95.main_line` | `5% left · resets in 18m` | `余量 5% · 18 分钟后重置` | L1 95% 档主行 |
| `crit95.sub_line` | `Save the big push for reset.` | `大任务留给重置后。` | 95% 简短提示 |
| `over.chip` | `✕ HOLD` | `✕ 停火` | 合成 `✕ HOLD · 停火`（used ≥ 100% / blocked） |
| `over.main_line` | `Limit reached · back at 22:40` | `已触顶 · 22:40 回满` | L1 超限主行 |
| `over.sub_line` | `0% left · resets 22:40` | `余量 0% · 22:40 重置` | 已确认触顶后的 0%（不是缺失） |
| `over.overage_line` | `+x% over limit` | `超出上限 +x%` | 超额已知时显示；未知不显示 |
| `stale.chip` | `◌ STALE` | `◌ 快照过期` | 合成 `◌ STALE · 快照过期 14:02` |
| `stale.main_line` | `Last known 58% · as of 14:02` | `上次读数 58% · 截至 14:02` | 保留旧值（加 `~`、55% 不透明度） |
| `stale.sub_line` | `Snapshot older than 30 min` | `快照已超过 30 分钟` | 过期原因行 |
| `stale.hard_expiry_line` | `Window already reset · waiting for new reading` | `窗口已重置 · 等新读数` | 硬过期 |
| `offline.chip` | `◌ OFFLINE` | `◌ 桥接离线` | 合成 `◌ OFFLINE · 桥接离线 14:05` |
| `offline.main_line` | `Bridge offline · last sync 14:05` | `桥接离线 · 14:05 最后同步` | 桥接失联主行；保留旧值 |
| `offline.sub_line` | `Last known 12% · as of 14:05` | `上次读数 12% · 截至 14:05` | 旧值上下文 |
| `unpaired.chip` | `UNPAIRED` | `未配对` | 合成 `未配对 · 打开 Token Dial Bridge` |
| `unpaired.main_line` | `Open Token Dial Bridge` | `打开 Token Dial Bridge` | 未配对主行 |
| `unpaired.sub_line` | `Enter code 482 197 · valid for 120s` | `输入配对码 482 197 · 120 秒内有效` | 六位码与有效期 |
| `demo.banner` | `DEMO · 64% · sample data · tap to exit` | `DEMO · 64% · sample data · 轻点退出` | 青色 DEMO chip；示例数据、不告警、不写真实缓存 |
| `demo.sub_line` | `Sample data. No alerts.` | `示例数据，不会告警。` | 演示模式说明 |
| `empty.title` | `No reading yet` | `尚无读数` | 首次快照前；不显示 0% |
| `empty.sub_line` | `Waiting for first snapshot` | `等待首次快照` | 首次快照前副行 |

### 4.3 屏幕 / 设置 / 配对 / 关于 / 错误文案（`screens` / `settings` / `pairing` / `about` / `errors`）

| 键 | EN | 中文 | 使用场景 |
|---|---|---|---|
| `main.top_left` | `TOKEN DIAL // 01` | `TOKEN DIAL // 01` | L1 顶栏左（等宽 16 ash） |
| `main.live` | `● LIVE 14:02` | `● 实时 14:02` | 顶栏右；正常/实时 |
| `main.stale/offline/demo` | `◌ STALE 14:02` / `◌ OFFLINE` / `DEMO` | `◌ 快照过期 14:02` / `◌ 桥接离线` / `演示` | 顶栏状态替换 |
| `main.provider_window` | `CLAUDE CODE · 5H` | `CLAUDE CODE · 5 小时` | 顶栏下方 provider + 当前窗口；周窗为 `CLAUDE CODE · WK` / `CLAUDE CODE · 周` |
| `main.window_now` | `5H WINDOW` | `5 小时窗口` | 表盘内顶部小标签 |
| `main.left_label` | `LEFT` | `剩余` | 表盘内主标签；合成 `LEFT · 剩余` |
| `main.eta` | `OUT ≈ 23m` | `≈ 23 分钟后用尽` | 表盘内 ETA 行；不可靠时 `OUT —` / `用尽 —` |
| `main.reset_line` | `RESET 02:14:08 → 22:40` | `重置 02:14:08 → 22:40` | 表盘下方重置行 |
| `main.weekly_strip` | `WK 41% · 3d04h` | `周 41% · 3d04h` | 底部次窗口条（`WK` + 10 段条 + 剩余/重置） |
| `main.stale_banner` | `◌ STALE · snapshot expired 14:02` | `◌ STALE · 快照过期 14:02` | 过期横幅（与 DESIGN_BRIEF 一致） |
| `main.offline_banner` | `◌ OFFLINE · bridge offline · last sync 14:05` | `◌ OFFLINE · 桥接离线 · 14:05 最后同步` | 离线横幅；并保留 `桥接离线 · 14:05 最后同步` 主行 |
| `main.unpaired_banner` | `UNPAIRED · Open Token Dial Bridge` | `未配对 · 打开 Token Dial Bridge` | 未配对横幅 |
| `main.hold_line` | `Limit reached · back at 22:40` | `已触顶 · 22:40 回满` | 超限主行（与状态表共用） |
| `pulse.header` | `PULSE // CLAUDE CODE` | `PULSE // CLAUDE CODE` | L2 详情页头 |
| `pulse.tabs` | `[PULSE]` / `[LEDGER]` | `[PULSE]` / `[LEDGER]` | L2 页签（等宽微标签，保持英文） |
| `pulse.rows` | `5H` / `WK`；`LEFT` / `RESET` | `5 小时` / `周`；`剩余` / `重置` | 两行窗口读数 |
| `pulse.burn_eta` | `BURN 14.2k/m · ETA ≈ 23m` | `消耗 14.2k/分 · 约 23 分钟后用尽` | 燃烧速度 + ETA（仅 L2） |
| `pulse.eta_unreliable` | `ETA — · sample too small` | `预计用尽 — · 样本不足` | 样本阈值未达 |
| `pulse.source_official` | `SOURCE OFFICIAL · OBS 14:02:11` | `来源 官方 · 观测 14:02:11` | 官方快照来源 + 观测时间 |
| `pulse.source_local` | `SOURCE LOCAL EST. · OBS 14:02:11` | `来源 本地估算 · 观测 14:02:11` | 本地估算来源（与官方分开） |
| `pulse.back_hint` | `Swipe down to go back` | `下滑返回` | 返回手势提示 |
| `ledger.header` | `LEDGER // LOCAL ESTIMATE` | `LEDGER // 本地估算` | L2 账本页头 |
| `ledger.ranges` | `TODAY` / `7 DAYS` | `今天` / `近 7 天` | 汇总周期切换 |
| `ledger.tokens` | `TOKENS` | `Token 用量` | token 汇总标签 |
| `ledger.cost` | `EST. COST` | `估算费用` | 费用标签 |
| `ledger.estimate_disclaimer` | `EST. Not a bill. / estimate, not a bill` | `EST. 非账单 / estimate, not a bill` | 费用常驻免责声明 |
| `ledger.source_note` | `Source: provider snapshot + local logs` | `来源：供应商快照 + 本地日志` | 来源说明 |
| `ledger.no_raw_logs` | `Totals only. No raw logs on device.` | `仅显示汇总。设备不保存原始日志。` | 隐私说明 |
| `ledger.no_cost` | `EST. — · cost unavailable` | `估算 — · 暂无费用` | 无费用数据（不显示 0） |
| `ledger.no_data` | `No usage yet` | `暂无用量` | 空状态 |
| `ledger.by_provider` | `BY PROVIDER` | `按供应商` | 分供应商汇总 |
| `deck.header` | `COMMAND DECK // 设置` | `COMMAND DECK // 设置` | L3 控制甲板页头 |
| `deck.brightness` | `BRIGHTNESS` | `亮度` | 亮度滑条 |
| `deck.language` | `LANGUAGE` / `中文 / EN` | `语言` / `中文 / EN` | 语言切换 |
| `deck.sound` | `SOUND` / `OFF` · `ON` / `Silent by default` | `声音` / `关` · `开` / `默认静音` | 声音开关与说明 |
| `deck.haptics` | `HAPTICS` / `Follows Vibe setting and quiet hours` | `触感` / `遵循 Vibe 设置与静音时段` | 触感开关与说明 |
| `deck.quiet_hours` | `QUIET HOURS` / `22:00–08:00` / `No sound or haptics` | `静音时段` / `22:00–08:00` / `不发声、不振动` | 静音时段 |
| `deck.demo` | `DEMO MODE` / `Sample data. No alerts.` | `演示模式` / `示例数据，不会告警。` | 演示入口与说明 |
| `deck.pair` | `PAIR` / `Open Token Dial Bridge on host` | `配对` / `在主机上打开 Token Dial Bridge` | 配对入口与说明 |
| `deck.about` | `ABOUT` | `关于` | 关于入口 |
| `deck.close_hint` | `Swipe down to close` | `下滑收起` | 返回 L1 手势提示 |
| `pairing.header` | `PAIR // 配对` | `PAIR // 配对` | 配对页头 |
| `pairing.title` | `Pair with Token Dial Bridge` | `连接 Token Dial Bridge` | 配对页标题 |
| `pairing.step_1–3` | `1. Open Token Dial Bridge on your computer.` / `2. Keep this device on USB or the same Wi-Fi.` / `3. Enter the 6-digit code below.` | `1. 在电脑上打开 Token Dial Bridge。` / `2. 保持设备通过 USB 连接，或处于同一 Wi-Fi。` / `3. 输入下方 6 位配对码。` | 三步操作说明 |
| `pairing.code` | `PAIRING CODE` / `482 197` / `Valid for 120s` | `配对码` / `482 197` / `120 秒内有效` | 六位码、示例、有效期 120s |
| `pairing.expired/actions` | `Code expired` / `Regenerate` / `Back` | `配对码已过期` / `重新生成` / `返回` | 过期与操作 |
| `pairing.success` | `Paired. Waiting for first snapshot.` | `已配对，等待首次快照。` | 配对成功（不显示 0%） |
| `pairing.failed` | `Pairing failed. Check the code and try again.` | `配对失败，请检查配对码后重试。` | 配对失败 |
| `pairing.privacy` | `Quota here. Credentials stay home.` | `配额在这里，凭证留在主机。` | 常驻隐私句；合成 `配额在这里，凭证留在主机。/ Quota here. Credentials stay home.` |
| `about.name/tagline` | `Token Dial` / `Know your runway.` | `配额罗盘` / `还剩多少，一眼知道。` | 关于页与品牌语 |
| `about.data_path` | `Read-only snapshot over USB Iris RPC (primary) or Wi-Fi TCP (backup).` | `只读快照，经 USB Iris RPC（主通道）或 Wi-Fi TCP（备用）传输。` | 数据通路说明 |
| `about.on_device` | `No prompts, project names, or credentials on this device.` | `本机不保存提示词、项目名或凭证。` | 设备数据边界 |
| `about.estimate/read_only` | `Estimated cost is not a bill.` / `Read-only display. No controls are sent to the host.` | `费用为估算值，非账单。` / `只读显示，不向主机发送控制指令。` | 估算与只读声明 |
| `about.fonts/license/version` | `Rajdhani · JetBrains Mono · Noto Sans SC (OFL)` / `SIL Open Font License 1.1` / `Version 0.1.0` | 同左（OFL 用中文括号）/ `SIL Open Font License 1.1` / `版本 0.1.0` | 字体许可与版本 |
| `errors.host_unreachable` | `Host not reachable` / `Check USB or put both devices on the same Wi-Fi.` | `连不上主机` / `检查 USB，或让两台设备连接同一 Wi-Fi。` | 桥接失联（配对/刷新场景） |
| `errors.invalid_code` | `That code did not work` / `Check the 6 digits and try again.` | `配对码不正确` / `请检查 6 位数字后重试。` | 错误配对码 |
| `errors.version_mismatch` | `Host version mismatch` / `Update Token Dial Bridge on the host.` | `主机版本不匹配` / `请在主机上更新 Token Dial Bridge。` | 快照协议不兼容 |
| `errors.clock_unsynced` | `Clock not synced` / `Countdowns may be off. Check host time.` | `时间未同步` / `倒计时可能不准，请检查主机时间。` | 主机时间未同步 |
| `errors.first_snapshot` | `No reading yet` / `Waiting for first snapshot.` | `尚无读数` / `等待首次快照。` | 首次快照前空状态 |

> 机读版（含 `bilingual` 合成串、`templates`、`forbidden_phrases`、数值规则）见 `docs/copy-matrix.json`；本表与 JSON 任一冲突时，以 `docs/DESIGN_BRIEF.md` 的 canonical 状态表为准，并同步修两份文件。

## 5. 来源、文件日期与待核实事项

### 5.1 文件与快照日期

- `docs/DESIGN_BRIEF.md`（v0.1.0）与 `design/tokens.json`（0.1.0）：本工作区 2026-12-21 19:36 更新；本文件只做转译与补充，不改基线。
- `design/tokens.css`（2026-12-21 19:36）：与 `tokens.json` 同步的 CSS 变量；对比度按其中色值离线计算（2026-12-21）。
- 参考游戏官网：2026-12-21 抓取，Marathon CSS、ARC Raiders CSS、Cyberpunk 2077 CSS 均 HTTP 200；hex 均在对应公开样式表中可见。
- GitHub API：2026-12-21 抓取（未认证 REST，额度内）；Stars/Forks/许可/创建时间见 §1.1 表。
- HN Algolia：2026-12-21 查询（`https://hn.algolia.com/api/v1/search?...`）；分值/评论为抓取时读数。
- YouTube：2026-12-21 页面/搜索读数；播放量为近似值，部分评测含赞助/推广链接。
- Product Hunt / X：2026-12-21 单页/单帖公开读数（PH 面板值可能变化；X 未登录仅公开单帖可见）。
- Mosaico：官方发布稿 2026-10-20（`https://www.espressif.com/en/news/ESP_Mosaico_Release`）；本地 `docs/mosaico-tech/` 文档抓取/实测记录 2026-10-23/24；Skills Lab `https://skills-lab.esp-claw.com/`（2026-12-21 打开）；本地 `.research/skills/token_usage.md`、`.research/skills/codex_usage_dashboard.md` 为 2026-10-05/06 存档（可能落后于线上）。

### 5.2 需要进一步核实 / 后续动作

1. **固件与打包前提**：`.irisfw` 版本下限（文档 0.2 vs 0.3.0 漂移）、GSP scene + Canvas dial 与 Raylib Lite 回退的二选一 presenter、`mosaico-ideas.json` 字段与离线校验器、图标 64×64 RGBA PNG ≤64KiB、Ideas 总包 ≤100MiB / `.irisfw` ≤32MiB——需按目标固件/工具链版本在真机或模拟器验证（本轮不写固件）。
2. **数据契约**：Host Bridge 对 Claude statusline `rate_limits.five_hour/seven_day`（官方快照可用时；字段可能缺失/过期）与 Codex rollout `token_count.rate_limits`（`primary/secondary`、`window_minutes`、`used_percent` 可 >100、`resets_at`）的解析、缺失表现、`used_percent` 与剩余换算需实测；本地 JSONL 估算与官方快照分开且永不转成剩余%；USB Iris RPC / Wi-Fi TCP 19772/19773 的超时、心跳、3 次丢失、快照 >30 分钟过期与硬过期规则需与 Bridge 对齐。
3. **Skill 先例**：Skills Lab 上的 `Token Usage`（PC HTTP server + LVGL dashboard）与 `Codex Usage`（60s 轮询）在目标固件上的兼容性、许可（仓库/GPL/第三方代码）与凭证路径；如复用代码需单独审计，不默认兼容。
4. **商标/素材复核**：三款参考游戏的品牌红线（名称、角色、字体、音乐）需在对外发布前再做法务/用户确认；本文件不授权任何对外使用；OFL 字体许可文本须随二进制分发。
5. **数据复现**：Stars、播放量、HN/PH 票数、X 查看数为时点值，发布前重抓并更新；X 互动数需登录或第三方工具复核；PH 页面可能需登录。
6. **文案本地化**：英文句子的大小写/标点与中文“余量/剩余/配额”口径需母语/产品最后过一遍；`demo` 的“轻点退出”与 6 位码在真机确认字号与点击热区。`桥接离线 · 14:05 最后同步`、`已触顶 · 22:40 回满`、`配额在这里，凭证留在主机。/ Quota here. Credentials stay home.` 为锁定文案，改动须同步改 DESIGN_BRIEF、本文件与 `copy-matrix.json`。
