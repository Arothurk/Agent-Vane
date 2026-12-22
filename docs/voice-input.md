# Token Dial v1.0 语音输入链路（AI 键 + 板载麦克风 + 本机 Qwen3-ASR）

## 1. 硬件路径
- **AI 键**：ESP-Mosaico V1.2 AI/Function 键 = GPIO7（低有效）；固件 `av_voice.c` 上拉输入、30Hz 轮询、3 tick 去抖。
  - 按住 ≥350ms 开始录音；录音中松开或达到 5s 自动结束；短按（<350ms 释放）= 打开/切换 AGENTS 任务屏；长按松开不额外触发短按。
  - `clip_ready` 期间忽略新的 AI 键按下，直到主机通过 RPC method 8 的 state 0/1 清除片段；`VOICE_CMD` (method 9) 的 cmd 4 可注入等价短按（用于自动化/WebUI 测试）。
- **麦克风**：板载 LMA2718B331 → ES8311 ADC（I2C 0x19，8-bit 地址 0x32）→ I2S0（MCLK GPIO54 / BCLK GPIO37 / WS GPIO49 / DOUT GPIO52 / DIN GPIO40）。固件按 16kHz/16bit/stereo 读 I2S RX，取左声道写 16kHz mono S16LE；最长 5s = 160000B，PSRAM heap 首次录音时分配。
- 音频失败只记 warning 并进入 error，不影响界面/按键/AI 键短按/其它功能。

## 2. 固件 RPC（service 0x2001）
| method | 名称 | 请求 | 响应 |
| --- | --- | --- | --- |
| 7 | VOICE_CHUNK | 空或 4B offset u32 LE | 8B `AUD1` 头（ver/status/len u16 LE）+ PCM ≤3500B；status 0 ok / 1 未就绪或越界 / 2 error |
| 8 | VOICE_STATUS | `AVS1`：magic/ver/state(0 idle/clear,1 transcribing/clear,2 sending,3 sent,4 error)/flags(bit0 strip)/reserved + strip_w/h u16 + 1bpp strip | 1B 0x00/0x01 |
| 9 | VOICE_CMD | 2B `[cmd,0]`：1 start /2 stop /3 cancel /4 inject short tap | 1B 0x00/0x01 |

设备叠加层（`av_voice_draw_ui`）在任意屏幕底部安全区显示 `LISTENING...`/`CLIP READY`/`TRANSCRIBING...`/`SENDING...`/`SENT`（带转写条）/`ERROR`。

## 3. 主机零费用转写（默认）
`bridge/av_bridge/opencode_agents.py` 的 `OpenCodeSessions.transcribe(wav_bytes, language="zh")` 默认链路 **不发起任何云端请求**：

1. **Hex + Qwen3-ASR 0.6B（首选，离线）**
   - 模型已在本机：`C:\Users\16super\AppData\Local\hex\models\Qwen3-ASR-0.6B-Q8_0.gguf`，Hex 中 `qwen3_asr06_b`（已安装/选中）。
   - 自动查找 Hex CLI：`TOKEN_DIAL_HEX_BIN` → PATH 中 `hex` → `%APPDATA%/hex/versions/<最高版本>/hex.exe` → `%LOCALAPPDATA%/Programs/Hex/hex.exe`。
   - 调用 `hex transcribe <temp.wav> --language zh --json`（参数列表，无 shell；30s 超时；WAV 写系统临时目录并在 finally 删除），读取 JSON `text`。转写不修改 Hex 的设置/模型、不写入 Hex 历史。
   - 实测：3 秒中文测试 WAV 返回 `你好，测试语音输入。`（热启动 ~0.4s，冷启动约 8s；不产生 API 费用）。
2. **Windows 离线 SAPI zh-CN（回退）**：Hex 不可用/失败/空文本时，用 PowerShell `System.Speech.Recognition.SpeechRecognitionEngine` + `DictationGrammar` + `SetInputToWaveFile`（UTF-8 结果文件，临时文件清理；30s 超时）。
3. **OpenCode 云端转写（默认关闭，仅显式 opt-in）**：只有用户主动设置 `TOKEN_DIAL_ASR_MODEL=<providerID>/<modelID>` 时才会调用 `POST /api/experimental/generate/transcription`（例：`model:{id,providerID}`、`audio:{data,mime:"audio/wav",name}`、`language`、`prompt`，读取 `data.text`）。**默认不调用 `gemini-4-argon`、`gpt-audio` 或任何付费模型**。不要在不了解计费的情况下设置该变量。

失败全部抛 `TranscriptionError("transcription_failed")`，AgentWorker 通过 method 8 state=4 在设备显示 ERROR，不泄露音频/文本/凭据到日志。

## 4. 主机 AgentWorker 语音流程
1. 轮询设备 method 6 `AGP1`；检测 `voice_seq` 增长且 `voice_len>0`。
2. 按 `AUD1` 分块（offset 0, 3500, ...）取回 PCM，拼 16k mono S16LE WAV。
3. 调 method 8 state=1（清设备 clip，显示 TRANSCRIBING）。
4. `OpenCodeSessions.transcribe` → 文本；state=2（SENDING）。
5. 对 `poll.selected_index` 对应的顶层 OpenCode 会话调用 `POST /api/session/{id}/prompt`（`{id: "msg_"+uuid, text}`，`steer`）；成功 → method 8 state=3 + 1bpp 文本条；失败/空映射 → state=4。
6. 默认发送目标是设备 `AGENTS` 屏当前选中的会话（默认索引 0 = 最新活跃/最近顶层会话）；选择可通过 `AGENTS` 屏点选或 AI 键短按循环。不会自动切换用户 OpenCode 会话所用的模型。

## 5. 验证与边界

- **Host 单元/闭环验证**：`bridge/tests/test_opencode_agents.py` 覆盖 Hex/SAPI/opt-in 云转写、RPC 分块/状态/命令、AgentWorker 时钟/动作/语音状态机；`voice_pipeline_host_test.json` 以真实 `AgentWorker` 代码 + 本机 Hex Qwen3-ASR 0.6B（`qwen3_asr06_b`，1.62s 转写）+ 真实 OpenCode `/api/session/{id}/prompt`（专用临时会话）验证完整链路：43 个 AUD1 块 → AVS1 `[1,2,3]`（state3 带 161×20 transcript strip 432 B）→ 真实临时会话收到消息并回复“你好！我这边能正常收到你的消息，语音转文字的测试看起来是成功的！有什么需要我帮忙的吗？”；`ok=true`。
- **真机 QA 麦克风采集**：`qa_v10.py --device --tag final --require-voice` 的 `voice_capture_probe` 通过：设备真实录音 107,264 B（53 个 AUD1 块），非零字节 78,486（73.17%），peak=62，rms=14.05，`VOICE_STATUS state=1` 清 clip、`state=0` idle，`voice_cancel_probe`（start→cancel→poll）通过；说明 GPIO7/RPC 9 触发的 ES8311/I2S0 真实采集、AUD1 分块下载与状态清理链路有效。
- **真机叠加层**：`voice_overlay_avs1_sent.png` 为设备真实渲染的 AVS1 `state=3` + transcript strip（141×20 strip 绘制 / `SENT`），随后 state=0 隐藏。
- **声学回放限制（本机环境）**：本机没有可被设备麦克风拾取的音频输出路径（SAPI 默认输出错误 0x2；WinMM 设备 0 播放 2.9s 时设备录音仅 3.3s 环境噪声，Hex 返回 `no-speech`，见 `voice_mic_manual_capture.log`；失败/超时状态仍会下发 AVS1 state=4 并在设备显示 ERROR）。因此“对麦克风说一句可识别的话”的物理声学闭环需由用户在有可用扬声器或手持设备旁人工复核；软件/协议/转写/OpenCode prompt 闭环已由注入 16 kHz TTS clip 的真实 AgentWorker 测试和真机麦克风采集测试分别验证。
- **物理 AI 键**：GPIO7 实际按键需人工操作（短按 TAP/切换 AGENTS、长按开始录音、松手/5s 冻结、clip 期间重复按下忽略、清除后可再次录音）；`VOICE_CMD` 1/2/3/4 在固件内走同一状态机，已由 host 单元测试与 QA RPC 覆盖。
- **资源与版本**：录音上限 5s / 16kHz mono S16LE ≤160,000 B（PSRAM heap 首次录音延迟分配）；本地 ASR 默认零云端 API 调用，`TOKEN_DIAL_ASR_MODEL` 显式 opt-in 才启用 OpenCode 云端转写；不记录音频/转写文本/凭据。
