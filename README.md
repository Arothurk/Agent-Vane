<p align="center">
  <img src="release/media/00_cover_16x9.png" alt="Token Dial · 配额罗盘：ESP-Mosaico 桌面 AI 配额仪表" width="100%">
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
  ESP-Mosaico（ESP32-S31，480×480 AMOLED）桌面 AI 编程配额仪表<br>
  <em>Agent Vane 项目 · 数据通过 USB 从电脑发送 · API 密钥只留在电脑上</em>
</p>

<p align="center">
  <a href="#token-dial-是什么">它是什么</a> ·
  <a href="#截图">截图</a> ·
  <a href="#主要功能">主要功能</a> ·
  <a href="#安装与运行">安装与运行</a> ·
  <a href="#隐私与安全">隐私</a> ·
  <a href="#已知限制">已知限制</a> ·
  <a href="#开发与验证">开发与验证</a> ·
  <a href="#english-summary">English</a>
</p>

## Token Dial 是什么

Token Dial 是一块放在桌边的 480×480 触控小屏幕，用来显示 Claude Code、Codex、OpenCode 的剩余额度。

屏幕中央是一个 300° 的圆弧罗盘：大号数字显示当前窗口还剩多少，下面显示多久后重置，底部用 10 格分段条显示每周还剩多少。写代码时不用反复切到网页后台，用余光就能看到还能用多久。

屏幕有 5 小时、周和 30 天三个窗口，具体能显示哪些取决于工具返回的数据：OpenCode Go 提供三种，Claude Code 提供 5 小时和 7 天，缺失的窗口显示 `—`。哪个窗口最紧，主屏就自动先显示哪个，也可以左右滑动手动切换。数据由电脑上的本地工具 Host Bridge 读取，再通过 USB 发给仪表；设备本身不联网。

| 常见情况或疑问 | Token Dial 的处理方式 |
| --- | --- |
| 额度网页开在后台标签里，要切过去才能看 | 独立小屏幕放在桌边，显示剩余比例、重置倒计时和额度窗口 |
| 主机关机或推送停止后，界面会不会还显示“实时”？ | 超过 15 秒没有新数据就显示 `STALE`，保留最后一次真实读数并标出已经多久没更新 |
| 需要连云端或保存登录信息吗？ | 不需要。设备只接收额度数字，API 密钥留在电脑上 |
| 断网重启后会不会只剩演示数据？ | 最后一份真实读数保存在设备里，电脑离线重启后仍显示 `STALE`；只有从未收到过真实数据时才显示 `DEMO` |
| 想看设置或待机时钟？ | 主屏下滑打开指令舱；60 秒无操作进入 NIGHT DIAL 待机时钟（没有可用数据时直接进入 SLEEP） |

## 截图

> 以下 8 张均为 v2.7.0 在 ESP-Mosaico 真机上的 480×480 截图（2027-01-01）。页面顶部的 16:9 封面由这些真机截图排版而成。截图中的数字来自当时设备的 OpenCode 真实额度，会随时间和账号变化。

<table>
  <tr>
    <td align="center" width="50%">
      <img src="release/media/01_main_live_5h.png" width="360" alt="主屏 5H LIVE"><br>
      <sub><b>主屏 · 5 小时窗口</b><br>剩余 84%，显示重置倒计时、周分段条和 LIVE 状态</sub>
    </td>
    <td align="center" width="50%">
      <img src="release/media/02_detail_pulse.png" width="360" alt="DETAIL PULSE"><br>
      <sub><b>详情 · PULSE</b><br>消耗速度与预计耗尽；没有可靠估算时显示 <code>—</code>，不猜测。底部 <code>OFFICIAL</code> 表示官方来源，<code>OBS</code> 是最后观测时间。</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="33%">
      <img src="release/media/03_hub.png" width="240" alt="COMMAND DECK"><br>
      <sub><b>COMMAND DECK</b><br>六个设置入口：显示、声音、触觉、专注、系统、配对</sub>
    </td>
    <td align="center" width="33%">
      <img src="release/media/04_night_dial_full_day.png" width="240" alt="NIGHT DIAL FULL 日间"><br>
      <sub><b>NIGHT DIAL · FULL（日间）</b><br>显示本地时间、剩余额度、周/月窗口和重置时间</sub>
    </td>
    <td align="center" width="33%">
      <img src="release/media/05_night_dial_lite_night.png" width="240" alt="NIGHT DIAL LITE 夜间"><br>
      <sub><b>NIGHT DIAL · LITE（夜间）</b><br>只保留时间和剩余比例，夜间亮度 15%，显示免打扰图标</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="33%">
      <img src="release/media/06_stale_retention.png" width="240" alt="STALE 过期状态"><br>
      <sub><b>STALE · 数据已过期</b><br>超过 15 秒没有新数据：保留最后读数，在数字前加 <code>~</code> 并标出停更多久</sub>
    </td>
    <td align="center" width="33%">
      <img src="release/media/07_about.png" width="240" alt="ABOUT 页面"><br>
      <sub><b>关于与手势指南</b><br>隐私说明和触控手势速查，版本 v2.7.0</sub>
    </td>
    <td align="center" width="33%">
      <img src="release/media/09_week.png" width="240" alt="WEEK 实时本周视图"><br>
      <sub><b>WEEK · 实时本周视图</b><br>当前快照：本周剩余 92%、10 格分段条、重置倒计时；下方同时显示 5H 与 30D 当前剩余</sub>
    </td>
  </tr>
</table>

## 主要功能

### 三种额度窗口，一眼读完

- 主屏提供 5 小时、周和 30 天三个窗口，左右滑动切换；实际能显示哪些取决于工具返回的数据。
- 大号百分比始终表示剩余额度，不会和“已经用了多少”混在一起。
- 显示距离下次重置的倒计时；周窗口下方的 10 格分段进度条表示每周剩余比例。
- 主屏默认显示哪个窗口，按以下顺序自动选择：已用完或已超过 100% 的窗口，其次是预计最早耗尽的窗口，最后是剩余比例最低的窗口；同一优先级按 5 小时、周、30 天排序。
- 没有可靠的重置时间或耗尽时间时显示 `—`，不会拿 0% 冒充未知值。

### 三种数据来源

| 来源 | 读取方式 | 验证情况 |
| --- | --- | --- |
| OpenCode | OpenCode Go 官方额度，或电脑上的 OpenCode 服务提供的额度 | 已用真实账号在真机上验证实时显示 |
| Claude Code | 读取状态栏（statusline）数据里的 5 小时和 7 天额度 | 已能读取本地文件；还没有用真实账号在设备上验证 |
| Codex | 读取本地会话记录（rollout 文件）里最近一次有效的额度记录 | 已能读取本地文件；还没有用真实账号在设备上验证 |

一次只显示一个来源，不会把不同工具的数据合并。电脑上 OpenCode 的统计结果只作为本地估算显示在 LEDGER（账本）页，不参与主屏圆环的剩余比例、耗尽时间或提醒。

### 数据状态说明

| 屏幕状态 | 触发条件 | 显示方式 |
| --- | --- | --- |
| `● LIVE` | 15 秒内收到过有效额度数据 | 实心圆弧、端帽和呼吸的 LIVE 圆点 |
| `● STALE` | 超过 15 秒没有收到新数据，例如电脑关机、推送停止或读取失败 | 保留最后一次真实读数，数字前加 `~` 并显示已经多久没更新，圆弧变成虚线珠状 |
| `● DEMO` | 设备从未收到过真实数据 | 显示内置演示样例，并明确标注 DEMO |

最后一份真实读数保存在设备本地。电脑关机或程序退出后重启设备，仍会显示 `STALE` 和旧读数；推送恢复后自动回到 `LIVE`。

### 开机动画与 NIGHT DIAL 待机

- 开机动画约 1 秒：圆弧和刻度依次亮起，然后进入主屏。动画不显示假数据、假时间或假进度，也不会发出提示音、振动或写入设置。
- 开机动画中触摸屏幕或按 AI 键会立即跳过，并吞掉这次输入；松手后再操作才会生效。
- 60 秒无操作进入 NIGHT DIAL FULL，显示本地时间、剩余额度、周/月窗口和重置时间。没有可用数据时直接进入 SLEEP。
- 再过 240 秒，如果开启了“息屏显示”就进入 LITE（只保留时间和剩余比例），否则进入 SLEEP 全黑状态。开启“面朝下免打扰”并把设备面朝下 0.8 秒，也可以直接进入 SLEEP。
- 亮度会自动压低到适合待机的水平：FULL 在日间最高 30%、夜间 20%；LITE 为 20% 和 15%；SLEEP 为 0%。唤醒后恢复用户原来的亮度，待机过程不写入设置。
- 待机时触摸或按 AI 键只用来唤醒，恢复待机前的页面，不会触发点击、滑动或录音，也没有提示音和振动。

### 触控界面与设置

- 轻点主屏进入 DETAIL 详情，包含三个标签页：
  - PULSE：当前消耗速度、预计耗尽时间、数据来源和最后更新时间。底部 `OFFICIAL` 表示官方来源，`OBS` 表示最后观测时间；没有可靠估算时显示 `—`。
  - LEDGER：用量账本和 5 小时 / 周 / 30 天窗口摘要。
  - WEEK：实时本周视图。用当前快照显示本周剩余比例、10 格分段条、重置倒计时和重置时间；下方同时显示 5H 与 30D 的当前剩余和重置时间。所有数字都来自当前快照，页面不保存历史曲线。
- 主屏下滑打开 COMMAND DECK 指令舱，六个设置入口为显示、声音、触觉、专注、系统、配对。
- 支持中文和英文、5 套强调色、大字模式、减弱动效、亮度 20 到 100、触觉轻/标准、合成提示音、免打扰时段和面朝下免打扰。16 项设置保存在设备私有存储中。
- v2.7 改进了动画和触控：切页后主屏不再持续重绘，LIVE 圆点和圆弧亮点恢复平缓的明暗变化，滑动和点击不容易误触，滑到头回弹和页面切换也更自然。技术细节见 `docs/polish-v2.7.md`。

### 电脑端 Host Bridge 与 Web 控制台

- `host_supervisor` 后台程序常驻管理本地 Web 控制台（默认 `127.0.0.1:8791`）和推送服务（默认 4 秒发送一次，子进程退出后自动重启），也可以注册为登录后自动启动。
- 离线单页控制台提供实时预览、设备真实截图、三窗口数据、远程切页和切换窗口、16 项设置表单与预设、OpenCode 会话列表、推送服务启停与日志，以及 `/design` 设计页面。
- 控制台不读取、不展示、不记录任何 API 密钥、cookie 或 token。页面资源全部内置，不加载外部脚本、外部字体或外链。

### 可选的语音输入

电脑上运行 OpenCode 时，可以从最多 4 个顶层会话中选择一个，按住 AI 键经麦克风录音，由电脑端转写后发送到所选会话。转写默认使用电脑本地方式（Hex Qwen3-ASR 命令行或 Windows 自带语音识别 SAPI）；只有显式设置 `TOKEN_DIAL_ASR_MODEL` 才会启用云端转写。实体 AI 按键的手感和长按录音还没有在实物上测试。

## 安装与运行

### 1. 安装固件

需要 ESP-Mosaico（ESP32-S31，480×480 AMOLED 触控屏），Vibe Mode 0.2 及以上（本项目实测版本为 0.5.1）。

- 社区安装：在 Mosaico 社区软件详情页下载 IDEA，按页面提示安装。
- 本地安装：使用官方 ESP-Iris 命令行工具安装 `.irisfw` 文件：

```powershell
python mosaico.py iris system-update --bundle token_dial-system-update.irisfw --device-id <id>
```

安装会替换设备上的系统应用分区。建议先备份设备存储（`/nand`）里的个人文件和规则，安装期间不要断开 USB。

### 2. 启动电脑端 Host Bridge

需要 Windows（当前实测环境）、Python 3.12（只用标准库，无需 `pip install`），以及包含 `mosaico.py` 的 ESP-Mosaico 工作区、官方 USB 连接服务（ESP-Iris Gateway）和通过 USB 连接的设备。

```powershell
cd bridge
python -m av_bridge.host_supervisor
```

启动后，本地 Web 控制台监听 `127.0.0.1:8791`，推送服务默认使用 OpenCode 数据源、每 4 秒发送一次。几秒后设备会显示 `● LIVE`。如果希望登录 Windows 后自动启动，可以运行 `powershell -ExecutionPolicy Bypass -File scripts\register_startup.ps1`。

也可以单独启动 Web 控制台：

```powershell
python -m av_bridge.webui --project projects/token_dial --workspace <ESP-Mosaico 工作区路径>
```

默认端口是 `127.0.0.1:8765`，可以加 `--port 8791`。停止推送超过 15 秒后，设备进入 `● STALE` 并保留最后读数；从未收到过真实数据的设备才显示 `● DEMO`。

### 3. 数据来源设置

- OpenCode：电脑上已登录 OpenCode 并具备 OpenCode Go 额度。默认读取 `%USERPROFILE%\.local\share\opencode\auth.json` 中的 `opencode-go` 条目，或使用环境变量 `OPENCODE_API_KEY`。Host Bridge 会先尝试本机 OpenCode 服务，失败后再请求 OpenCode Go 官方额度接口。未登录、没有订阅或接口返回错误时，不会伪造 0%，也不会改用其他来源的数据。
- Claude Code：把电脑上的状态栏数据保存为 `claude_statusline.json` 并放到输入目录，使用 `--source claude --input-dir <目录>` 生成并推送。Host Bridge 不读取也不保存 Claude Code 的登录凭证。
- Codex：把最近的本地会话记录保存为 `codex_rollout.jsonl`，使用 `--source codex` 推送。文件缺失或损坏时不会编造数据，会保留上一份有效读数。
- 三个来源一次只启用一个。真机实时验证的来源是 OpenCode Go；Claude Code 和 Codex 只完成了本地文件读取测试。

### 4. 操作方式

| 操作 | 效果 |
| --- | --- |
| 轻点主屏表盘 | 打开 DETAIL 详情（PULSE / LEDGER / WEEK） |
| 主屏左右滑动 | 切换窗口：5H / WK / 30D |
| 主屏下滑 | 打开 COMMAND DECK 指令舱 |
| 指令舱轻点磁贴 | 进入对应设置页；设置页点左上角返回 |
| 设置页点选一行，再点右侧 `+ / -` 或左右滑动 | 调整数值 |
| 轻点 AI 键 | 打开 AGENT DECK；已经在其中时切换选中的会话 |
| 按住 AI 键说话 | 录音并发送到当前选中的 OpenCode 会话（需要电脑端服务运行） |
| 无操作 60 秒 | 进入 NIGHT DIAL FULL（没有可用数据时直接进入 SLEEP） |
| 再无操作 240 秒 | 开启“息屏显示”则进入 LITE，否则进入 SLEEP |
| 设备面朝下 0.8 秒 | 进入 SLEEP（需开启“面朝下免打扰”） |
| 待机中触摸或按 AI 键 | 只唤醒并恢复待机前的页面，本次输入不触发其他操作 |
| 开机动画中触摸或按 AI 键 | 立即跳过开机动画，本次输入不会触发其他操作 |

手动预览待机画面：打开 `COMMAND DECK → 系统 → 电源模式`，点 `+ / -` 或左右滑动切换常亮、微光、息屏显示和睡眠。手动切换不会自动进入下一档；没有真实数据时会按规则显示 DEMO 或示例。

## 隐私与安全

- API 密钥只留在电脑上。OpenCode 的登录信息只在 Host Bridge 请求额度时使用，不打印、不写日志、不放进发送给设备的数据。不要把 `auth.json` 或 `OPENCODE_API_KEY` 发到截图、issue 或聊天记录里。
- 设备不保存你输入给 AI 的内容、对话记录、项目名、邮箱、会话标题或原始接口响应，只保存 16 项设置和最近一次真实额度读数（用于重启后显示过期状态）。WEEK 页只使用当前快照和重置信息，不保存历史用量曲线。ABOUT 页面上的说明是：`额度在这里，凭证留在主机。` 这里的“主机”指运行 Host Bridge 的电脑。
- 发往设备的数据只包含协议中列出的额度字段，不转发原始响应或未知字段。
- Host Bridge 只在启用 OpenCode 数据源时访问本机 OpenCode 服务或 OpenCode Go 官方额度接口，不上传日志、截图或对话内容。
- 本地 Web 控制台默认只监听 `127.0.0.1`，只提供离线资源，不加载外部脚本、字体或链接。使用 `--allow-remote` 对外开放时没有登录验证，不要暴露到不可信的网络。
- 固件离线运行，不发起网络请求，不加载外部素材、字体或脚本。字体 Rajdhani、JetBrains Mono 和 Noto Sans SC 使用 SIL OFL 1.1 许可，随固件一起编译。

## 工作原理

```mermaid
flowchart LR
    subgraph HOST["电脑（API 密钥只留在这里）"]
        direction TB
        SRC["OpenCode / Claude Code / Codex 数据"] --> ADAPT["Host Bridge<br>整理成额度快照"]
        ADAPT --> PUSH["push_service<br>每 4 秒通过 USB 发送"]
        ADAPT --> WEB["本地 Web 控制台<br>127.0.0.1:8791"]
        ADAPT --> AGENT["可选语音转写<br>发送到 OpenCode 会话"]
    end

    subgraph DEVICE["ESP-Mosaico · ESP32-S31 · 480×480 AMOLED"]
        direction TB
        RPC["接收额度数据<br>校验并判断是否过期"] --> UI["主屏 / 详情 / 设置 / AGENTS<br>开机动画与 NIGHT DIAL 待机"]
        UI --> NVS["设备本地存储（NVS）<br>16 项设置 + 最近一次真实读数"]
    end

    PUSH -->|"USB 高速连接"| RPC
    UI -. "显示当前读数或过期读数" .-> USER["桌边查看"]
```

Host Bridge 把数据整理成只包含显示所需额度字段的快照，通过官方 ESP-Iris 通道（RPC 服务 `0x2001`、方法 1）每 4 秒发送一次 64 字节的额度数据包（`AVL1`）。设备负责校验、15 秒过期判断、状态显示和本地保存，不直接访问网络。

## 已知限制

- 需要电脑配合：设备不联网，实时显示依赖电脑通过 USB 连接并运行 Host Bridge；电脑休眠或断开后，屏幕会保留上次读数并标明已经停更多久。
- 待机是软件方案：屏幕显示黑色画面并压低亮度，没有使用 CO5300 屏幕面板的硬件常亮显示（AOD，`0x39`）、局部刷新、硬件熄屏命令（`0x28 + 0x10`）或芯片睡眠（MCU sleep）。亮度通过屏幕调光命令（`0x51`）调到 0，不能证明硬件已经断电或达到最低功耗，因此不宣传续航、电流或防烧屏时长。
- 部分自动待机流程只在电脑端模拟测试中覆盖，还没有在真机上完整等待 5 分钟或做翻面动作实测。真机已验证启动动画、手动 FULL/LITE/SLEEP 和日夜亮度、停止推送 18 秒后确认进入过期状态（超过 15 秒即判定过期）、AI 键唤醒、60 秒自动进入 FULL 和触摸唤醒。屏幕每 10 分钟移动 2 像素，是原有的屏幕保护规则，用来减少同一画面长时间停留。
- WEEK 页不保存历史曲线：只根据当前快照显示本周剩余、10 格分段条和重置时间，5H / 30D 小卡也来自同一份快照；7 天历史曲线留待后续版本增加存储功能后再做。
- 实体 AI 按键的手感、去抖和长按录音还没有在实物上测试；真实语音识别（本机 Hex 命令行、Windows 自带语音识别 SAPI 或可选的云端转写）也没有完整测试。
- BQ27220 电量计和充电状态没有接入固件。设置里的“演示电量”只会改变演示数值，不代表真实电池电量。
- 配对页目前显示固定演示码 `123 456` 和等待状态，还没有接入 mosaico.ai 的真实账号配对与绑定流程。
- Claude Code 和 Codex 只完成了本地文件读取测试，没有用真实账号在设备上验证。真机实时验证的数据来源是 OpenCode Go。
- “自适应提示”设置会被保存和读取，但提示音还没有实现自适应算法，目前只有固定的 RELAY 和 SOFT 两种合成音。
- 性能：v2.7.0 修复了主屏圆弧动画中途切页后持续重绘的问题。主屏圆弧扫过时仍会整屏重绘，预加载相邻页面偶尔会出现约 70 ms 的峰值，重置倒计时每秒刷新整页。这些留到 v2.8 继续优化。

## 开发与验证

### v2.7.0 验证结果

| 检查层 | 项目 | 结果 |
| --- | --- | --- |
| 真机 | 启动与待机专项（启动、待机三档、日夜亮度、SLEEP、唤醒、设置恢复） | 24/24 通过 |
| 真机 | `qa_v20`（主屏 5H/WK/30D、详情、AGENTS、STALE 恢复、语音叠层） | 20/20 通过 |
| 真机 | `qa_v21`（重启后显示 STALE，恢复推送后回到 LIVE） | 8/8 通过 |
| 真机 | 硬件反馈（触觉、提示音、亮度） | 21/21 通过 |
| 真机 | 免打扰与声音 | 10/10 通过 |
| 真机 | 亮度压力（120 次快速切换，无卡死并恢复原设置） | 120/120 通过 |
| 真机 | 普通启动 30 帧耗时 | 平均 25.7 ms，最大 29.1 ms（帧预算 33.3 ms） |
| 真机 | 待机单帧耗时 | 约 4 到 14 ms |
| 电脑端 | `verify_v27`（动画、手势、退场、待机唤醒） | 17/17 通过 |
| 电脑端 | `verify_firmware` 与模型检查 | 9/9 通过，495 项检查 |
| 电脑端 | `verify_boot_standby` / `verify_standby_frames` | 20/20 / 15/15 通过 |
| 静态检查 | 契约检查与 UI 资源检查 | 22/22 通过；0 错误，5 项原有警告 |
| Bridge | 单元测试（Web 控制台、安全设置、静态资源） | 322 项通过 |

- 设备状态：应用版本 `2.7.0`，Web 控制台版本 `2.7`，`crash_count=0`。
- 固件文件：`token_dial-system-update.irisfw`，**1,548,356 B**，SHA-256 `26E24B67E6EE2A2370B9B027293F0F58A24E1CA5AE50FF5C4D54FD2A3AC2E419`。
- 验证记录与证据：`evidence/firmware/v2.7/README.md`；实现说明：`docs/polish-v2.7.md`；发布准备说明：`docs/release-v2.7.md`。

### 发布产物

- 官方发布包：`release/token-dial-v2.7.0-release.zip`（27 个文件，已通过 `mosaico.py project validate`，版本 2.7.0，校验结果见 `release/validation.json`）。
- 发布素材：`release/media/`，设备展示资源：`release/device/`。
- 发布配置：仓库根目录 `mosaico-ideas.json`。

### 构建与测试命令

```powershell
# 电脑端与静态验证（在仓库根目录运行）
python -X utf8 tools\verify_v27.py
python -X utf8 tools\verify_firmware.py
python -X utf8 tools\verify_boot_standby.py
python -X utf8 tools\verify_standby_frames.py
python -X utf8 tools\verify_v06_contracts.py --strict --skip-ui-assets
python -X utf8 tools\verify_ui_assets.py

# Bridge 单元测试（在 bridge 目录运行）
python -X utf8 -m unittest discover -s tests

# 构建固件（在包含 mosaico.py 的 ESP-Mosaico 工作区运行）
python mosaico.py game build --project projects/token_dial --target iris

# 生成官方发布包（需要包含 CMakeLists.txt 的 staging 工程与最终 .irisfw；完整步骤见 docs/release-v2.7.md）
python mosaico.py project package --project D:\Mosaico\agent_vane_ws\evidence\v27-release-authoring --bundle D:\Mosaico\token_dial\evidence\firmware\v2.7\build\token_dial-system-update.irisfw --output release\token-dial-v2.7.0-release.zip
python mosaico.py project validate release\token-dial-v2.7.0-release.zip --json
```

### 仓库结构

```text
token_dial/
├── README.md              # 项目说明
├── CHANGELOG.md           # 版本更新记录
├── LICENSE                # Apache License 2.0
├── firmware/token_dial/   # 固件源码快照（ESP-IDF ESP32-S31 / Raylib Lite）
├── bridge/                # 电脑端 Host Bridge、push_service、Web 控制台
├── tools/                 # 验证、QA、静态检查、字体与发布素材脚本
├── assets/                # 字体与 OFL 许可、品牌资源
├── design/                # 设计规格、品牌资产和各版本视觉记录
├── docs/                  # 设计、研究与发布说明
├── evidence/              # 真机与电脑端验证证据、截图、构建记录
├── release/               # 发布素材、设备展示资源和官方发布包
└── prototype/, mock/      # 早期交互原型与模拟数据
```

- 不修改 `homing/`、`desk_clock/`、`esp-mosaico-claw/`、`submodule/esp-mosaico-utils/`、设备设置存储（NVS）的布局与协议，也不改 Desk 的启动规则。
- 真机安装和测试只使用官方 `python mosaico.py iris ...` 命令与本地 Web 控制台，不直接调用 esptool 或串口工具。
- 许可证：Apache-2.0（`LICENSE`）；字体 Rajdhani、JetBrains Mono、Noto Sans SC 为 SIL OFL 1.1（`assets/fonts/*OFL.txt`）。
- 项目：Agent Vane · https://github.com/Arothurk/Agent-Vane

<a id="english-summary"></a>

## English Summary

**Token Dial · Quota Compass** is a desktop AI coding quota gauge for ESP-Mosaico (ESP32-S31, 480×480 AMOLED touch display). It shows remaining quota and reset time on a 300° open ring. The screen has 5-hour, weekly and 30-day windows; which windows can be shown depends on the tool: OpenCode Go provides all three, Claude Code provides 5-hour and 7-day data, and missing values show `—`. A small local Host Bridge (Python 3.12, standard library only) reads quota data on the PC and sends a 64-byte `AVL1` quota packet over USB using the official ESP-Iris channel (RPC service `0x2001`, method 1, 4-second heartbeat). The device does not access the network.

The screen shows `● LIVE` when fresh data arrives. After 15 seconds without a new packet it shows `● STALE`, keeps the last real reading with a `~` prefix and age, and draws a dotted ring. `● DEMO` appears only before the device has ever received real data. The last real snapshot is stored on the device, so a reboot with the host offline still shows `STALE`; live updates return to `LIVE` automatically. API keys and login credentials stay on the PC and are never written to the device, logs or snapshots. The DETAIL WEEK tab is a real-time weekly view computed from the current snapshot: weekly remaining percentage, a 10-segment bar, reset countdown and reset clock, plus 5H and 30D remaining context; it does not store historical daily curves.

v2.7.0 (verified on device on 2027-01-01) fixes a main-screen animation state leak, separates static page backgrounds from dynamic overlays, restores smooth LIVE-dot and arc-cap breathing, rewrites touch gesture handling, adds distance-aware slide settling and unified fade transitions, and wakes from SLEEP on touch press. Boot timing averages 25.7 ms per frame with a 29.1 ms maximum over 30 frames. Device checks passed: boot/standby 24/24, `qa_v20` 20/20, `qa_v21` 8/8, hardware feedback 21/21, DND/sound 10/10, brightness stress 120/120. Host checks passed: `verify_v27` 17/17, `verify_firmware` 9/9 (495 model checks), `verify_boot_standby` 20/20, `verify_standby_frames` 15/15, contracts 22/22, UI assets 0 errors with 5 existing warnings, Bridge 322 tests OK.

Known limits: NIGHT DIAL is software standby using the verified `0x51` brightness command. Panel-level CO5300 AOD (`0x39`), partial refresh, `0x28+0x10` display-off and MCU sleep are not enabled or verified; setting brightness to 0 does not prove hardware power-off or minimum current draw. Some automatic standby paths were tested in the host simulator but not with a full 5-minute wait or face-down motion on device. Physical AI-key presses, real end-to-end ASR, the BQ27220 battery gauge, the pairing flow and real-account Claude Code/Codex live data have not been verified on device. The OpenCode Go source is the one verified with live data on the real device. The firmware is offline, serves no external assets, and stores only 16 preferences and the last real quota snapshot.

**License**: Apache-2.0 (`LICENSE`). Bundled fonts: Rajdhani, JetBrains Mono and Noto Sans SC under SIL OFL 1.1 (`assets/fonts/*OFL.txt`).
**Creator / repo**: Agent Vane · https://github.com/Arothurk/Agent-Vane
