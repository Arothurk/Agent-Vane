# Token Dial v2.0 — Live Console 设计（2026-12-23）

## 背景与问题（真机证据）

2026-12-23 11:54 主机重启后，驻留的 `push_service` 与 WebUI 没有自启动；设备在 15 s
后从 LIVE 回退成 `DEMO / CLAUDE CODE 64%`（真机截图与日志）。12:04 重启服务后设备回到
LIVE，但立即暴露出：

1. **数据真实性**：一次 LIVE 之后，只要主机断联就回退成 DEMO 假数据；刚开机也会先闪
   DEMO。产品应该保留最后一份真实读数并明确标记 `STALE`。
2. **滑动交互**：当前手势只在手指抬起且位移 ≥48 px 时触发一次离散切换；没有跟手预览，
   斜向滑动容易失效，MAIN 的“右滑下一档”与自然轮播方向相反。
3. **内容显示**：主屏固定写 `TOKEN DIAL // 01`，`OUT —` 无信息量，AI 胶囊只有一个 `AI`
   字样；看不到正在运行的 Agent 数、连接状态和真实新鲜度。
4. **语音**：ES8311 麦克风默认 0 dB 输入增益，实测 clip（37,632 B）peak=48 / -56.7 dBFS，
   基本只有底噪；主机重启后 `AgentWorker` 把设备保留的 pending clip 当成旧事件跳过，
   屏幕永久停在 `CLIP READY / UPLOADING...`；`SENT`/`ERROR` 叠加层也不会自动收起。

## 目标 / 非目标

- 目标：主机或设备重启后无需人工启动 WebUI/推送服务；断联时显示最后真实数据 + STALE，
  不再伪造 DEMO 数值；滑动跟手并有自然方向；主屏/AI 区域显示真实运行内容；语音增益和
  待上传 clip 恢复可靠；交互期间 30 Hz 输出，空闲时降低重绘频率。
- 非目标：不改 homing/desk_clock/esp-mosaico-claw；不重写整个视觉规范；不引入云端转写
  （默认仍为本机 Hex Qwen3-ASR 0.6B）；不自动化用户的主 OpenCode 会话 prompt。

## 方案选择

- **主机可靠性**：选“常驻 supervisor + 当前用户登录自启动”。它同时拉起 WebUI 与
  push_service 并在子进程退出时重启；替代只有手工脚本、也不依赖管理员权限的计划任务。
- **断联显示**：选“保留最后 LIVE 数据，phase 置 STALE”。不选回退 DEMO（会被误认为仍
  在演示/数据失真），也不选直接清屏（丢失最后有用读数）。
- **滑动**：选“手指拖动时直接平移当前页/相邻页，松手按 44 px 阈值切换；左滑=下一档、
  右滑=上一档；对 MAIN lens 与 DETAIL tabs 生效”。不选仅加长释放后动画（仍然不跟手）。
- **内容**：保留黑色仪表盘主体与 PULSE 卡片结构；顶栏品牌改为
  `TOKEN DIAL // {provider}`，状态支持 `LIVE/STALE/DEMO`；MAIN 无 ETA 时显示真实
  `USED n%`，AI 胶囊显示 Agent 会话数 + 运行状态点；DETAIL 源行支持 STALE。
- **语音**：ES8311 输入增益设为 +30 dB（`esp_codec_dev_set_in_gain`，失败只告警）；
  录制/上传叠加层显示时长与状态；`SENT` 8 s、`ERROR` 5 s 后自动隐藏；主机首次轮询时
  若设备仍有待上传 clip（`voice_flags&2 && voice_len>0`）则处理（不再当作旧事件跳过），
  仅跳过旧的 action/interrupt。
- **性能**：新增帧预算：触摸拖动、转场淡入、环形动画、语音状态激活时每 tick（30 Hz）
  渲染；纯静止空闲时每 3 tick（10 Hz）渲染；仍保持输入/状态机 30 Hz。性能证据以真机
  交互/截图 QA、host sim 与源码帧预算为准（不额外修改 AGP1 reserved 字段）。

## 接口/兼容性

- 协议 `AVL1`、`AGS1/AGC1/AGP1/AVS1/AUD1` 保持兼容；仅 AGP1 reserved[4..7]（原
  reserved0..3，偏移 28..31）扩展为 `render_ms_x10 u16 + redraw_count?`（保持 32 B），
  旧主机忽略即可。host helper 负责解析。
- `av_live_get_view()` 旧语义不变；新增 `av_live_get_last_view()` 供 STALE 留存。
- `av_ui_state_t` 追加 transient 字段（stale/agent_count/agent_running），不写入 NVS。

## 测试与验收

- Host C：模型测试 + 新增 stale retention / 拖拽预渲染（host sim 抓帧）检查。
- Bridge：286+ tests，新增 pending clip 启动处理、supervisor 逻辑测试。
- 真机：构建并官方安装 v2.0；验证顶栏 provider、STALE 留存（停推 >16.5 s 仍显示最后
  数值且状态 STALE）、左/右滑方向与拖拽预览（截图/时序）、AI 胶囊真实计数、
  语音增益（QA 采集 peak/rms 显著上升）、pending clip 恢复、SENT 自动隐藏、运行
  AGENTS/OpenCode/打断不回退。证据保存到 `evidence/firmware/v2.0/` 并更新 release JSON。
