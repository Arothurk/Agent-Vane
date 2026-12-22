# Token Dial v1.0 真机补充证据（2026-12-23）

设备 `4553502d49524953010030eda0f4609e`，app `1.0.0`，boot `15957335065013823957`，crash 0，Vibe Mode `0.5.1`。

## 文件

| 文件 | 说明 |
| --- | --- |
| `system-update-v1.0-retry3.log` | 官方 `mosaico.py iris system-update` 成功记录（op `6739feef-f50a-4ea1-9a5d-091c0beeaa31`，ota_0 2,623,744 B） |
| `agents_live_real.png` | 驻留 `push_service` + AgentWorker 通过 AGC1 分块推送真实 OpenCode 会话后的 AGENTS 屏（4 行、STOP、LIVE） |
| `agents_voice_temp_selected.png` | 专用临时会话 `Token Dial Voice E2E 2348` 在 AGENTS 第 2 行并点选（AGP1 selected=1，像素选中=1） |
| `stop_interrupt_test.json` / `.log` | 专用临时会话 running 第 0 行 → 设备 STOP → AGP1 action_seq=1/code=1/index=0 → OpenCode 临时会话被真正 interrupt；主会话未被触碰 |
| `voice_pipeline_host_test.json` / `.log` | 真实 `AgentWorker` + 真实本机 Hex Qwen3-ASR 0.6B + 真实 OpenCode `/api/session/{id}/prompt`（注入 16 kHz TTS clip；43 AUD1 块、AVS1 1→2→3、strip 161×20、临时会话收到消息并回复） |
| `voice_overlay_avs1_sent.png` | 设备真实渲染的 AVS1 state=3 + transcript strip（`SENT` overlay） |
| `voice_mic_manual_capture.log` | 手动设备麦克风采集（3.29s/105,344 B；第二次 112,000 B）与 Hex `no-speech` 记录；用于说明本机无可闻扬声器回放路径 |
| `live_now.png` | 最终驻留服务运行时的设备实时截图（LIVE MAIN，WebUI `/api/screenshot` 200，20,045 B） |
| `main_demo_en.png` | 安装后初始主屏截图（早期安装记录） |
| `system-update-v1.0.log` / `retry2.log` | 前两次安装记录（保留历史；最终以 retry3 为准） |

## 说明

- 真实 OpenCode 主会话 `ses_d68057519ffdslOcSiIDsi6Qel` 仅被读取；未向它发送 prompt 或 interrupt。
- 临时会话 `ses_d618f9671ffepHfAIbd1Q82fYo` 已通过 `DELETE /api/session/{id}`（204）删除；OpenCode 会话表恢复 5 条。
- 声学限制：本机 Windows 音频输出不可被设备麦克风拾取（SAPI Speak 报音频设备错误 0x2；WinMM 设备 0 播放时设备录音只含环境噪声，Hex 返回 `no-speech`）。设备麦克风真实采集由 `qa_v10`（107,264 B，73.17% 非零，peak 62 / rms 14.05）及本目录手动采集证实；语音→转写→OpenCode→STOP 打断闭环由注入 clip 的真实 AgentWorker/Hex/OpenCode 测试与真机 STOP 测试证实。物理 AI 键 GPIO7 的按压动作仍需人工确认。
