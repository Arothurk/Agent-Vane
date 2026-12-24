# Token Dial v2.2 · Swipe Page Cache（真机 + Host 证据，2026-12-25）

设备 `4553502d49524953010030eda0f4609e` · app `2.2.0` · boot `9657428496868599492` · `firmware_mode=normal` · `crash_count=0`

## 1. 交付物

| 项 | 值 |
| --- | --- |
| 固件 bundle | `build/token_dial-system-update.irisfw` · 1,553,231 B · SHA-256 `CC8FFBD168FB99ECDFC1EF0C4BD292343166E06422EBC52BA1E7EC627FB9941A` |
| 构建日志 | `build/iris-build-v2.2-final.log`（exit 0，warnings 1，firmware 2.51 MiB）；版本/配置重配日志 `build/iris-build-v2.2-reconfigure.log` |
| 安装操作 | 官方 `mosaico.py iris system-update --bundle ... --device-id ... --json` · op `4e334c1d-0c6b-4b05-a9ba-df3aefb5b6fe` · `healthy=true` |
| 安装产物 | `ota_0.bin` 2,634,224 B · SHA-256 `d93525a256f86e5164e54e93aff49c6f8527bde9a5214f7b9a865bc4d44c3246`；ELF SHA-256 `5D3499CE54BDBEDFE33F1FC77DB7969D7F56426458F85F3CD3587AE7303AC6F5` |
| 安装后 boot | `4866340030771286367`（前 `17919118348133130696`）；重启 QA 后 `9657428496868599492` |
| 日志 | `device/system-update-v2.2.log`、`device/cache_logs.txt`、`final/qa_v20-console.log`、`final/qa_v21-console.log` |
| 源码快照 | `firmware/token_dial/`（`version.txt=2.2.0`） |

> `build/iris-build-v2.2.log` 为版本号修复前首次构建记录；最终代码以 `iris-build-v2.2-final.log` 和 `token_dial-system-update.irisfw`（CC8FFB…）为准。

## 2. 真机 QA

### `tools/qa_v20.py` — 20/20 PASS（`final/qa_v20.json`、`final/summary.md`、19 张 480×480 截图）

- 时间：2026-12-24T23:58:15+0800 → 2026-12-25T00:01:01+0800；WebUI 2.2 / app 2.2.0 boot `4866340030771286367`。
- MAIN LIVE 99% ring 100.7；左滑 WK 22.0 → 30D 51.0；右滑 WK 21.7 → 5H 101.0；PULSE/AGENTS 区域探针全过。
- STALE 保留 99% 读数（caution 88 / green 0）→ 恢复 LIVE 101.0。
- 语音 +24 dB：`bytes=35072, chunks=18, nonzero=0.8426, peak=6386 (-14.2 dBFS), rms=514.2, clipped=0`；SENT 叠加层差异 19817 px → 9.5s 后 0 px。
- 最终服务 running、`voice_flags=0`、`action_seq=0`。

### `tools/qa_v21.py` — 8/8 PASS（`final/qa_v21.json`）

- 时间：2026-12-25T00:01:09+0800 → 00:02:03+0800；官方 `iris restart` 成功。
- boot `4866340030771286367 → 9657428496868599492`；app 2.2.0，crash 0。
- 重启后主机未恢复：NVS 恢复最后读数显示 STALE（caution 88）；恢复 push 服务后 LIVE 101.0。

### 设备侧页缓存日志（`device/cache_logs.txt`）

官方 `mosaico.py iris logs --snapshot --grep av_perf --project projects/token_dial --device-id ...`：

```
I (1157) av_perf: swipe_cache=ready bytes=1382400
I (64153) av_perf: swipe_cache=blit stride=480
```

→ 设备成功分配 3×480×480 RGB565 = 1,382,400 B PSRAM 缓存，左右滑动手势实际走缓存 blit 路径。

## 3. 性能（Host 相对测量）

`build/swipe_cache_host_measure.log`：

- 正常帧 0.48 ms；**触摸按下 0.015 ms**（缓存贴图）。
- 拖动 10 帧：**0.015–0.021 ms/帧，primitive_pixels=0，clear_pixels=0**（v2.1 同类拖动帧 1.27–1.82 ms / 63,531 primitive writes）。
- 松手缓动缓存段：0.015–0.018 ms/帧；落位后恢复实时矢量帧 0.44–0.48 ms。
- 说明：Host 数字仅作同渲染器相对测量；设备绝对 FPS 未用仪表直接测量，设备日志已确认缓存分配与 blit 路径启用。

## 4. 其他验证

- `build/bridge-tests.log`：`python -m unittest discover -s tests` → **311 tests OK**。
- `build/verify/`：`verify_firmware.py` **9/9 PASS**（model_test 338；host_sim 120 帧 exit 0；gesture replays tap=`8ac157a36ae1` / swipe_right=`2ac0ea9be3ac` / swipe_left=`e9e29665ec0e`；build_artifact 指向历史 `evidence/firmware/build/*.irisfw`）。
- `build/ui_assets/` + `verify_ui_assets.log`：exit 0，errors=0，warnings=6（既有提示）。
- `build/contracts/` + `verify_v06_contracts.log`：`--strict --skip-ui-assets` PASS 22/22 checks，ok=true。
- `qa_v20.py --self-test` 24/24；`qa_v21.py --self-test` 10/10（qa_v21 已更新为 2.2 版本门禁）。
- `/api/health`=2.2；`/api/device`=online 2.2.0 boot `9657428496868599492` crash 0；`/api/service` running；`/api/voice` 可读（保留实际 18:16 语音记录 S1 · “Mosaico ASCII小游戏创意方案” · SENT；本轮 QA 清除自己产生的 clip，不向主会话发送 prompt）。

## 5. 说明

- v2.2 仅新增整页缓存与快路径，不改变 UI 美学/协议/手势阈值/热区；缓存分配失败自动回退 v2.1 矢量路径。
- 设备 PSRAM 占用 +1.32 MiB（16 MB 总量）。
- 其余限制同 v2.1（物理 AI 键人工确认、真实声学 ASR 人工环境、Windows 注销登录自启、BURN/ETA 推导估算）。
