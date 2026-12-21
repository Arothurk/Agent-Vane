# Token Dial · 硬件融合设计（Wave 0 研究）

> 日期：2026-12-21。范围：设计/原型/技术方案可直接引用的硬件能力事实、取舍与验证清单；**不写固件、不改代码、不刷设备**。
> 基线：`docs/DESIGN_BRIEF.md`、`docs/DECISIONS.md`、`docs/technical-spec.md`、`design/tokens.json`。
> 证据分级：**【证】** 官方公开文档、官方源码/BSP 头文件或本仓库真机记录明确；**【测】** 设计已定但必须真机量测/校准；**【缺】** 官方未提供、当前不可得或仍未知。
> 阶段口径：**v1** = 首个可发布固件（即现有文档的 v0.2 范围）；**v1.1** = 首个增量；**P2** = 研究/后续；**不用** = 明确排除。文中 `v1 / v1.1 / P2 / 不用` 与 JSON 的 `core / optional / deferred / rejected` 对应。
> 主角不是“硬件秀”：所有融合必须服务“余量一眼知道”，且能用 `ACTIVE / DIM / AOD / SLEEP+DND / MUTE` 与 Wave 0 证据说清。

## 1. 结论摘要（先看这 11 条）

1. **形态是 USB 桌面仪器，不是手表。** 65 mAh / 3.7 V 电池只作短时兜底；v1 以 USB-Iris 常电、桌面静置为前提，不显示剩余续航分钟数，不做电池续航承诺（S18）。
2. **屏幕是主资产也是最大风险。** 480×480 RGB565 AMOLED（R60 圆角）、CO5300 QSPI；面板 60 Hz，但产品只用静态稳态与一次性过渡（≤30 fps），稳态 ≤1 Hz、常驻动画为零；40 MHz 为基线，不把 80 MHz 超规格当默认（S8、S10、S17、S18）。
3. **电源状态定 4 个显示态 + 1 个正交静音层。** `ACTIVE → DIM(约30%) → SLEEP+DND` 是 v1 必有；`AOD` 是 v1.1 条件能力（仅 `timeout=0` 且验证通过时启用，面板 0x39 序列 + 20% + 极简内容）；`MUTE` 是覆盖在显示态上的声音/振动抑制，不单独占一个亮度态。
4. **Vibe 的 AOD/DFS/light sleep 不是可继承的 API。** Vibe Mode 是独立维护固件；普通 Token Dial 应用必须自己拥有 display 与电源策略。Vibe 文档中的“空闲 15 s → 停动画、AOD 20%、每秒轮询”属于特定 Vibe 固件实现参考，其他应用不自动继承（S5、S2）。
5. **Vibe 偏好只读，且要分清“偏好”与“应用本地覆盖”。** `sysmeta/vibe_prefs` 的 `brightness(20–100, 回退80)`、`lang(1/2)`、`timeout(0–600s, 0=不自动休眠)`、`rotate`、`haptics` 只读校验、绝不写回/擦除；L3 的亮度滑条只写 Token Dial 本地 `brightness_cap`（默认 60，且不超过 `B_vibe`），语言切换只写本地覆盖，声音/安静时段/环境音量适配只进 `token_dial` 命名空间（S2）。
6. **输入只用三件套：单指触摸、AI 键、IMU 翻面。** 翻面 0.8 s 连续确认进入 `SLEEP+DND`（屏熄 + 静音 + 停提醒），**不是 AOD**；触屏/AI 唤醒。AI 键：单击/双击（窗口 280 ms）/长按 1.2 s；从 DIM/AOD 首次触摸按 Vibe 规则可操作、首次 AI 只恢复当前页；从 SLEEP+DND 首次触摸或 AI 只唤醒、不执行动作。不支持多指/组合手势（S5、S10、S12）。
7. **AI 键兼作开机进 Vibe Mode 的物理入口。** 上电时按住 AI 会由 bootloader 选 `vibe_mode`，此时 Token Dial 根本不运行；应用启动后仍须忽略“开机时已按住”的 AI 状态，等释放后重新按下才计数。BOOT（GPIO61）只用于 ROM 下载，POWER 归 SAM8108 开关机，二者都不是应用输入（S3、S10、S17）。
8. **电量只能“诚实读”，不能装作有插电检测。** BQ27220(0x55) 可由 BSP 读电压/电流/平均电流/SOC/SOH/容量等；无公开 VBUS 检测 API。旧 claw 的充电判定是 5 s 采样、DSG/电流 8 mA 连续 3 拍（约 15 s）锁存，不是即插即知。BSP 默认 CEDV profile 注释写“80 mAh 电芯标定”，整机电池却是 65 mAh，SOC 精度必须实测（S10、S11、S13、S15）。
9. **电量 glyph 默认隐藏，只在离电/低电时出现。** 正常 USB 供电/已确认充电时顶栏维持 D1（右侧仅连接状态）；确认放电或 SOC≤15% 时在顶栏最右出现 18×10 px 静态 glyph，不进入配额环、不做动画；低电滞回退出 >20%；电池不可用显示“—”，绝不显示 0%。USB 插拔不自动导航/唤醒/改锁屏（S14、S18）。
10. **声音默认关、振动按语法给。** 提示音只做 ≤1 s 的合成短音，低音量、软起落、仅播放时开 PA；Raylib 音频契约固定 24 kHz 单声道 S16，GSP 主方案经 BSP codec 输出同格式 PCM。马达只支持强度 0–100、无硬件定时，脉冲全由软件定时器结束；语法为 ACK 20 ms/30%、轻提示 60 ms、95% 2×60 ms、OVER 1×260 ms；面朝下/安静时段/haptics=0/静音态一律不震不响（S16、S10、S18）。
11. **麦克风、磁力计、摄像头、BLE 都要克制。** 自适应提示音量是 v1.1 可选项（仅提示音前约 150 ms 采样环境噪底，只留标量、不录音不上传、安静时间永不采样）；常开麦克风/唤醒词不用。双 BMM150 的磁吸底座/翻盖/罗盘只列 P2 研究（无官方磁吸配件、标定随结构漂移、喇叭磁钢与共总线干扰）。摄像头（左槽模块）与 BLE 传输不用/后置；扩展排针 v1 不占用（S9、S17）。

## 2. 硬件能力 × 设计映射表

> 事实来源编号见 §8.1；同一行内先列【证】，再列【测】/【缺】。

| 模块 | 可核实事实（等级/来源） | 阶段与角色 | v1 具体体验/行为 | 失败/降级 | Wave 0 |
|---|---|---|---|---|---|
| 屏幕/显示 | 【证】480×480 RGB565 CO5300 QSPI AMOLED，面板 60 Hz，物理 R60 圆角；BSP 亮度 0–100 走 0x51（面板百分比，不是 RGB 增益），off=0x28+0x10，deep standby 需复位重初始化；TE_SYNC 整帧 460,800 B，40 MHz 实测约 24.3 ms；TE 下无部分刷新（S8,S10,S11,S17）。【缺】BSP 无公开 AOD API；亮度-电流曲线、8 h 烧屏未实测。 | v1 核心；AOD 为 v1.1 条件项 | 纯黑底、少量亮像素；稳态零/≤1 Hz，过渡 ≤30 fps；2 px/10 min 平移；默认有效亮度约 60% 上限 | 花屏/超时→回 40 MHz/TE 路径；AOD 不通过→仅 DIM/熄屏；字体失败→Raylib 预烘字模 | H1–H5 |
| 触摸 | 【证】BSP 用 `esp_lcd_touch_cst9220` 驱动，0x5A，INT=GPIO6；BSP README/手册写 CST9217/CST9220 系列，存在命名漂移；Raylib Action Mapper 实现容量 2 触点（非硬件上限）；单指目标 ≥64 px（S9,S10,S16,S17）。【缺】硬件实际同时触点数、触摸休眠/低功耗唤醒命令未确认；边角/手势阈值未标定（S6,S16）。 | v1 核心 | 单指 tap/水平滑/下滑/滑条；环→PULSE、下滑→Deck；DIM/AOD 首次触摸可执行、SLEEP 首次触摸只唤醒 | 触摸失效→AI 键可覆盖页面导航；滑动误触→加阈值/只留 tap | H6 |
| AI 键 | 【证】Function/AI 键 GPIO7 低有效；BSP `bsp_iot_button_create` 提供 down/up/single/double/long/repeat 事件；BOOT=GPIO61 仅下载模式（非 RTC IO），POWER 由 SAM8108 管；上电按住 AI 进 Vibe Mode（S3,S9,S10,S12,S17）。【测】1.2 s 长按、280 ms 双击窗、2×3 s 重置确认均需真机时序标定；BSP 默认 long 阈值不等于产品阈值。 | v1 核心 | 动作矩阵见 §4.2；启动忽略已按住状态，释放后重新按下才生效 | 误触发→加宽窗口/去抖；重置流程失败→保留 Host 侧解绑入口 | H7 |
| IMU | 【证】BMI270(0x69)；BSP 默认 accel/gyro 100 Hz、±4 g/±2000 dps；提供 init/start/get_accel/get_gyro/stop/deinit；官方 `imu_gesture` 示例用 az≤−0.70 g 判 flip、40 ms 轮询、600 ms 冷却（S9,S10,S11,S12）。【测】屏幕法向轴映射（旧 claw 记录需 90° 旋转）、0.8 s 窗口与唤醒再武装阈值；【缺】拿起/敲击无官方 API。 | v1 核心（只做翻面）；拿起/敲击/摇动 P2/不用 | 面朝下连续 0.8 s→SLEEP+DND（熄屏+静音）；触屏/AI 唤醒；唤醒后重新武装 | 传感器缺失/I²C 错→禁用翻面功能并记日志，不阻止显示；误触发→加严门槛/禁用 | H8 |
| 双磁力计 | 【证】2×BMM150 @0x11/0x12；BSP init/read；官方磁交互示例有拓扑/校准，但 README 明示校准 profile 只对应当前机械结构，换磁体/外壳/装配即需重标；旧记录提示喇叭磁钢/电池邻近与共享 I²C 干扰（S9,S10,S11,S17）。【缺】无官方磁吸底座/翻盖配件；桌面误触发率与单机标定成本未知。 | P2 研究（deferred）；v1 不用 | v1 不初始化、不读取；仅当未来有明确磁吸配件与可重复标定流程时再评估“磁吸底座/合盖” | 任何漂移/误触发即回退到触摸/AI 键；不做电子罗盘/磁力玩具 | —（H8 顺带记录环境磁场） |
| 麦克风 | 【证】ES8311 ADC（0x19）接板载麦克风；BSP mic/speaker 默认 48 kHz/16-bit/stereo，loopback 示例设 mic gain 30 dB；Lua/固件层另有 audio 模块但非本设计依赖（S9,S10,S11,S12）。【测】环境噪底分档、codec 开闭时延/功耗、与喇叭全双工时的回声/削波；【缺】Vibe 0.2 应用侧音频服务绑定细节。 | v1.1 可选（默认关）；v1 不使用 | 仅当声音开启且用户再明确开启“环境音量适配”时：提示音前约 150 ms 采样环境 RMS，分安静/正常/嘈杂三档决定降低/常规/仅视觉+触觉 | 采样失败/超时/安静时段/面朝下/SLEEP→跳过采样并静音或仅视觉；不用常开麦克风 | H10 |
| 喇叭 | 【证】ES8311 DAC + NS4150B 3 W 单声道 D 类功放，PA_CTRL=GPIO45；BSP `esp_codec_dev` 有 speaker/mic；Raylib Lite 音频后端固定 24 kHz 单声道 S16，支持短写/超时/可重试 stop，允许 NULL 后端；音效打包 ≥1 s 用 IMA-ADPCM、<1 s 默认 PCM16（S9,S10,S11,S16）。【测】最大不削波音量、pop 音、与麦克风/马达 PWM 的声学耦合。 | v1 核心（提示音可选，默认静音） | 仅状态跃迁可选单次短音（≤1 s），合成 24 kHz 单声道 S16；默认低音量、软起落；仅播放时开 PA | 开音失败/爆音→关闭提示音仅视觉/触觉；不播放背景音乐、不对导航发声 | H10、H17 |
| 振动马达 | 【证】GPIO8 高电平开启，BSP 用 LEDC 5 kHz/10-bit PWM；`bsp_motor_set_strength(0–100)`，>100 拒绝；BSP 无时长参数，`set(true/false)` 只开关；官方示例用任务延时/软件计时产生 80 ms 脉冲（S10,S11,S12）。【测】实际脉冲宽度误差、强度档位、电流跌落与声噪。 | v1 核心 | 按 §4.4 语法输出一次性脉冲；软件定时器兜底关断；触发预算见技术方案 §5.5 | 马达不可用→静默降级为视觉；时长误差>20 ms 或误震→降低强度/只用视觉 | H9 |
| 电量计 | 【证】BQ27220 @0x55；BSP 可读电压、瞬时/平均电流、平均功率、SOC、SOH、剩余/满充/设计容量、循环、预计放空/充满、状态字；旧 claw 每 5 s 采样、充电三拍锁存、<10%/<2% 提示、<2% 三拍请求关机（S9,S10,S11,S13,S15）。【缺】BSP 默认 CEDV 是“80 mAh 电芯、25°C”临时 profile，而整机电池为 65 mAh；低 SOC/负载/温度精度、满电浮充时 DSG/电流方向未验证。 | v1 核心（只读展示/低电 glyph，不主动关机） | 5 s 采样、类型/范围校验、充电三拍确认；L2/L3 显示 SOC/充电态，L1 仅按 §3.5 glyph；不显示预计放空分钟 | 读失败/异常→L1 隐藏 glyph，L2/L3 显示“电池 —”，不显示 0%/不触发假告警 | H11 |
| 充电/USB-C 供电 | 【证】USB-C 5 V 供电、3.7 V/65 mAh 电池、TP4057 额定充电电流 65 mA、HUSB320 负责 CC/供电方向、SAM8108 开关机；VCC_3V3=GPIO60 低有效（BSP 50 ms 软启动斜坡），POWER_SWITCH=GPIO57 开漏；充电 LED 硬件指示（S9,S10,S11,S17）。【缺】BSP 无 VBUS 插入/移除事件 API；HUSB320 不在公开 I2C0 器件表；无电池续航保证。 | v1 核心（仅供电与 USB 数据）；不用作即时插拔事件 | 以 USB 桌面常电为主；插拔不导航不唤醒不改锁屏；详见 §3.5 | 无法可靠区分满电浮充/拔电→glyph 规则退回“仅 SOC≤15% 或隐藏”；不提供电池寿命/续航分钟 | H11、H13 |
| USB-Iris | 【证】Vibe 0.2 正常应用默认将 HS USB 交给 ESP-Iris（CDC0 控制/CDC1 数据）；`iris system-update/app-update/list/logs/rpc/screenshot` 等通过 CLI/Gateway；TCP 配对需要先经 USB 数据接口；普通发布包不得含 bootloader/Vibe/sysmeta/凭证组件（S1,S4,S18,S19）。【测】Token Dial 自定义只读快照 RPC、p95 时延、断连/重连与 STALE/OFFLINE 行为必须真机验证。 | v1 核心（主通道） | 主机 Bridge 持凭证，经 USB-Iris 推归一化只读快照；5 s 心跳、3 次丢失 OFFLINE；设备不回写配额、不提供 shell | USB 不可用→切 Wi-Fi TCP 备通道；均不可用→OFFLINE 保留旧值并标年龄，不报警 | H13、H15 |
| Wi-Fi | 【证】2.4 GHz Wi-Fi 6；Vibe 只读约定 `shared/wifi_ssid`/`wifi_password`，但“保存的凭据不自动应用到其他应用”，应用须自建网络服务并校验空密码/长度/错误；TCP 19772 控制 + 19773 数据，挑战-HMAC 认证、仅认证不加密；`lang` 等共享约定不是稳定公共 API（S2,S4,S17,S18）。【测】Vibe 0.2 正常应用下的重连、功耗、mDNS 与长稳。 | v1 核心（备用通道，仅可信 LAN） | 仅在 USB 不可用时按需连接已配置 Wi-Fi；不打印/不记录 SSID 密码以外的凭据；mDNS `_esp-iris._tcp.local.` 可选 | 连接/认证失败→回 USB 或 OFFLINE；不因 Wi-Fi 失败阻塞本地显示；不得跨不可信网络 | H14 |
| BLE | 【证】芯片硬件支持 Bluetooth 5.4（LE+BR/EDR）；Vibe 0.2 传输基线是 USB-Iris/TCP，未提供 BLE 传输/只读快照 API；旧 claw 固件配置为 BR/EDR only（BLE 关闭），Lua 无 BLE binding（S17）。【缺】BLE 配网/配对/加密/共存方案与实测均无。 | P2 研究（deferred）；v1 不用 | v1 不启用 BLE 广播/连接；不使用 BLE 传额度或 proximity 解锁 | 不提供降级路径；传输只走 USB/TCP | —（不在 Wave 0 承诺） |
| NAND | 【证】128 MB SPI NAND，LittleFS 挂 `/nand`；`mosaico_nand_storage` 挂载失败不格式化、默认 128 KiB PSRAM 读缓存、格式化时预留 2% 坏块余量、QIO 40/80 MHz、写为同步；旧 claw 曾有 mount 失败自动格式化风险，Vibe 路线以新组件为准（S9,S12,S15）。【缺】P/E 寿命、写放大系数、掉电瞬间 rename/fsync 语义未实测。 | v1 核心（日志+偏好） | `/nand/token_dial/` 存 30 天 Runway Log；NVS `token_dial` 存小偏好；详见 §5 | 挂载/写失败→禁用日志并保留显示与预置默认值，不格式化 `/nand`；坏页→重建当日文件或降频 | H15、H16 |
| 扩展排针 | 【证】左右两组 2×10P 2.54 mm；引出 5V_IN/5V_OUT/3.3V（GPIO60 控制）、外部 I2C1（0x50/0x51 模块 EEPROM，左槽仅摄像头）、UART/USB Serial-JTAG；右侧 5 个引脚与 ES8311 I2S 复用；旧 claw 模块引脚未桥接到 Lua（S9,S10,S17）。【缺】无 Token Dial 所需外设，外接模块兼容性未验证。 | v1 不用（deferred） | v1 不声明/不占用扩展槽；保留未来物理静音键/桌面底座的研究位，不进入设计稿 | 若后续接入，必须独占声明并从音频/摄像头引脚冲突中退让 | — |
| 摄像头 | 【证】主板不带摄像头；仅左槽 H2 可插 OV3640/SC101IOT DVP 模块；摄像头占用 GPIO14 并暂停左槽 EEPROM；BSP/旧项目记录摄像头与 USB 刷机/Serial-JTAG 冲突（GPIO33=D−），刷机需拔除（S9,S15,S17）。【缺】与 Token Dial 核心价值无关，不投入验证。 | 不用（rejected） | 永不初始化、不申请电源/槽位、不采集图像；隐私句与代码边界均禁止摄像头 | 不适用；若固件误检测到模块也不启用 | H16（隐私扫描确认零调用） |

### 2.1 设计/原型/技术方案必须引用的 10 条事实纠偏

- **R60 是物理圆角，不是建议卡片圆角。** 480×480 画面四角有 60 px 圆角遮罩；重要文字/状态/触控目标必须在安全区内，不能只把整屏留 60 px 空白（S8）。
- **“TE 开”不等于可局部刷新。** TE_SYNC 下每次 present 推整帧 460,800 B；脏区只省 CPU/不省总线；40 MHz 基线整帧约 24.3 ms，50 MHz 是 CO5300 规格上限，80 MHz 属超规格实验不发布（S17）。
- **亮度是面板百分比不是 RGB 增益。** 软件压暗、面板亮度、AOD 是不同机制；临时 dim/AOD 必须还原用户有效亮度，且不写回 Vibe（S2、S6）。
- **触摸控制器命名有漂移。** BSP 驱动是 `cst9220`，README/旧手册称 CST9217，官方手册称 CST9220 系列；设计只能承诺单指，双指容量是 Raylib 实现约束，不是硬件规格（S9、S10、S16、S17）。
- **BMI270 地址旧资料有 0x68/0x69 分歧。** 最新官方 BSP 头/手册为 0x69，旧 claw YAML/生产测试记录出现 0x68；以 BSP 探测/实际板卡为准并记录，不在文档写死“第三方位移”（S10、S15）。
- **BQ27220 CEDV 资料不一致。** BSP 默认 profile 注释是 80 mAh 电芯临时 profile，旧 claw board yaml 的 `design_capacity=65`，官方整机电池是 65 mAh；任何 SOC 精度/低电阈值都要真机核对（S10、S11、S13、S15）。
- **旧 claw 的 Hub 会持有锁屏/AOD/display。** 当前仓库的旧固件里锁屏/充电页归 Hub，普通 Lua app 不能抢 display；Token Dial 不能以旧 claw Lua 子应用方式落地（S14、S15）。
- **Vibe Mode 不是运行时 SDK。** 它是保留在 `vibe_mode` 的恢复/维护固件；普通应用的 USB-Iris 由 Vibe 0.2 的应用服务/宿主配置接入，不通过修改 Vibe Mode 实现（S1、S3、S4）。
- **Raylib 存档只适合小偏好，不覆盖 Host 验证。** Save payload 单键 ≤256 B、后端用 NVS、Host 不覆盖 Scene/UI/save/audio；30 天日志必须走 `/nand` LittleFS，音频/触觉/存档必须真机验收（S16、S18）。
- **AOD 序列不是 BSP 公共 API。** 官方 `sleep-peripherals.md` 给的是 CO5300 模块命令级做法，BSP 只公开亮度/off/on；需自建薄适配并验证恢复，不可在文档中假称已有 `bsp_aod_enable()`（S6、S10）。

### 2.2 阶段归属清单（明确 v1 / v1.1 / P2 / 不用）

- **v1 必须有（core）：** 屏幕静态布局/过渡与 R60 安全区；单指触摸与 64 px 热区；AI 键单/双/1.2 s 长按及开机防抖；IMU 仅翻面 0.8 s→SLEEP+DND；喇叭可选 ≤1 s 提示音（默认关）；马达四档触觉语法；BQ27220 5 s 采样/充电三拍/低电 glyph；USB 桌面供电；USB-Iris 主通道；Wi-Fi 备通道；NAND 30 天 Runway Log + `token_dial` NVS 偏好。
- **v1.1 可选/条件：** AOD 仅在 `timeout=0` 且 H3/H4/H5 通过后启用（否则保持 DIM/熄屏）；麦克风自适应提示音量默认关、仅提示音前 150 ms 采样；Wi-Fi 重连/低电 glyph 细节优化。
- **P2 研究（不进发布承诺）：** BLE 传输/配网/接近；双 BMM150 磁吸底座/翻盖/罗盘（需配件+重标定）；BMI270 拿起/敲击/摇动唤醒；硬件 light/deep sleep 与 USB 唤醒协同；扩展槽旋钮/静音键/外接光感。
- **明确不用（rejected）：** 左槽摄像头；常开麦克风/唤醒词/连续环境分贝/录音/云 ASR；全屏常亮 60 fps/常驻动画/亮色主题；电池续航跑分与剩余分钟承诺；多指/组合手势（触屏+IMU+AI）与摇动/敲击切页；设备端消费配额/远程审批/shell/Agent 控制。

## 3. 电源与模式融合

### 3.1 状态定义（4 个显示/电源态 + 1 个正交静音层）

`BOOST` 是触摸后的 10 s 临时提亮，不是独立状态；`MUTE` 是覆盖层，不改变亮度与刷新。

| 状态 | 进入/触发 | 退出/恢复 | 亮度 | 刷新/绘制 | 声音/振动 | 内容边界 | 阶段与目标 |
|---|---|---|---|---|---|---|---|
| **ACTIVE** | 触摸/AI 操作、启动完成、状态跃迁需展示；任意态被唤醒后进入 | 空闲计时到 60 s→DIM；面部朝下 0.8 s / timeout 到→SLEEP+DND | 稳态 `min(B_vibe, brightness_cap)`，默认上限 60%；触摸后 10 s boost 到 `B_vibe`，随后回落 | 事件驱动；过渡 ≤30 fps；稳态零帧或仅 ≤1 Hz 状态点；分钟边界只重绘必要文本 | 默认全静音；用户开启声音后仅跃迁可选短音；振动按 §4.4 预算 | L1/L2/L3 完整页面；DEMO 始终带青色标记；不显示凭证/项目名/prompt | v1；功耗基线实测，不承诺电池时长 |
| **DIM** | 无触摸/AI 达 60 s，且未满足直接休眠条件（`timeout=0` 或 `timeout>60 s`）；或 AOD 不可用/未开 | 触摸→执行操作并回 ACTIVE；首次 AI→仅唤醒当前页并回 ACTIVE；面部朝下→SLEEP | 约 30%（若 `B_vibe<60` 取更低但 ≥10%）；不 boost | 仅数据/分钟变化重绘，≤1 Hz；无过渡动画；2 px/10 min 平移 | 可选提示音/振动仍按规则；无导航声音；MUTE 条件命中则全部抑制 | 保持当前页/环内容但静态；不因常规快照刷新回 ACTIVE | v1；目标以实测记录，不套用历史值 |
| **AOD** | **仅 v1.1 条件能力**：`timeout=0`、DIM 后总空闲 ≥240 s、AOD 已验证启用、非面朝下；无配对/无读数时显示极简 `—` | 触摸→ACTIVE 执行；首次 AI→仅回 ACTIVE；面部朝下→SLEEP；timeout 被改为 >0→按新值休眠 | 面板 20%（官方模块序列 `FE 00→51 0x33→39`）；恢复 `FE 00→38` 后还原有效亮度 | ≤1 Hz；只画极简 300° 细弧/段+整数剩余%+极小状态点；不画大数字/秒倒计时/周条；2 px/10 min 平移 | 不发声不振动；除 95%/OVER 向上沿可按预算短唤醒到 ACTIVE 外不因刷新唤醒 | 仅余量与极小状态；未配对不显示配对码；DEMO 带标记；低电才显示低电 glyph | v1.1 条件项；目标 AOD 平均 ≤15 mA（官方历史约 10 mA 待复核，非承诺） |
| **SLEEP+DND** | 面部朝下连续 0.8 s；`timeout>0` 且空闲达到 timeout（timeout≤60 s 时可不经 DIM 直达）；AOD 回退的熄屏策略 | 触摸或 AI 只唤醒到 ACTIVE（当前页）；不自动因数据刷新/声音/振动唤醒 | 熄屏（CO5300 `28→10`/BSP display_off；不用需复位的 deep standby 作日常休眠） | 零重绘；停动画/停触摸扫描之外的轮询；显示保持关闭 | 全部静音/不振动；新告警也不在息屏中响/震，等待唤醒再显示 | 无画面；后台心跳可继续（USB-Iris 不断链）；不进入 MCU deep sleep | v1；目标熄屏电流实测，不声称电池续航 |
| **MUTE**（覆盖层） | 默认声音关、L3 声音关；安静时段 22:00–08:00（本机时间有效时）；`haptics=0` 或本地触觉关；面朝下/SLEEP；STALE/OFFLINE/UNPAIRED/DEMO；时间未同步的保守静音 | 条件解除后恢复；不影响显示状态机 | 不改变 | 不改变 | 可选声音=0、振动=0；导航/正常刷新永不发声或振动 | 不改变画面；L3 可提示当前静音原因 | v1；100% 静音规则由 H9/H10 验证 |

### 3.2 时间线、空闲计时与边界规则

- **空闲计时只认用户输入：** `last_input` 由有效触摸或 AI 交互重置；**常规快照刷新/心跳不重置**，否则 5 s 心跳/分钟更新会让屏永不降亮。
- **`timeout>0`：** 空闲到 `timeout` 秒进入 `SLEEP+DND`；若 `timeout>60`，60 s 先进 DIM（例如 timeout=300：60 s DIM，300 s SLEEP）；若 `timeout≤60`，不经过 DIM（或仅瞬时）直接 SLEEP。
- **`timeout=0`（Vibe 默认“不自动休眠”）：** 60 s 进 DIM；v1.1 且 AOD 通过验证时，总空闲 240 s 进 AOD；未启用/失败则保持 DIM 静态，不自动熄屏，不做假 AOD。
- **面朝下优先：** 任意态（含 ACTIVE/DIM/AOD）确认面朝下 0.8 s 立即进 `SLEEP+DND`，取消 BOOST、未开始的提示音/振动与触摸事件；SLEEP 只由触摸/AI 唤醒。
- **首次输入语义：** DIM/AOD 首次触摸可执行当前动作、首次 AI 只唤醒当前页并消费；SLEEP+DND 首次触摸/AI 只唤醒，不点击不导航、300 ms 内忽略幽灵点击。此规则与 Vibe 在线空闲/首页 AI 的语义一致（S5）。
- **重读偏好：** `B_vibe`/`timeout` 启动时读；应用返回前台/从 Vibe 设置返回时重读并校验范围；临时亮度（boost/DIM/AOD）不落盘，退出/恢复/唤醒还原。
- **95%/OVER 向上沿：** 在 DIM 可直接显示状态并更新环；在 AOD 可短唤醒到 ACTIVE 10 s（视觉可唤醒；声音/振动仍受静音、安静时段与预算约束）；在 SLEEP+DND 不唤醒，等触摸/AI。PACE/80% 在 AOD 只更新极简 glyph，不拉起全屏。
- **无快照/未配对：** 未配对不显示数值与刻度，ACTIVE 显示 6 位码；无快照显示“等待首次快照”，不显示 0%；STALE/OFFLINE 保留旧值并带 `~`/年龄；这些状态下声音/振动一律静音，AOD 只显示 `—`/状态点，不显示配对码或过期数值。

### 3.3 Vibe 平台边界与 AOD 可行性

- **Vibe Mode 是维护固件，不是 Token Dial 的运行时容器。** Vibe Mode 运行保留的 `vibe_mode` 分区固件（含 ESP-Iris），负责安装/更新/Wi-Fi/Ideas；Token Dial 作为普通应用运行在 `main_app/ota_0` 时，display/power 策略归 Token Dial 自己。**在 Vibe Mode 或旧 claw Hub 锁屏内不能自定义 AOD**：锁屏/AOD 由该固件持有 display，旧 claw 的 Hub 甚至会阻止普通 Lua app 打开 display（S3、S5、S17）。
- **Vibe 的参考行为只做输入，不是继承。** 官方 `runtime-modes.md` 的 15 s 在线空闲→停动画→AOD 20%→每秒轮询、以及 light sleep/DFS/USB wakeup 取决于 Vibe 固件的 `CONFIG_VIBE_DFS_ENABLE`/`CONFIG_VIBE_LIGHT_SLEEP_ENABLE`/`CONFIG_VIBE_USB_WAKEUP` 等配置；文档明确“不表示其他 App 自动继承这些策略”（S5）。Token Dial 只采纳“20% + 1 Hz + 极简内容”的结果，自行实现并验证。
- **AOD 在面板层“可能可行”。** `sleep-peripherals.md` 给出 CO5300 模块级 AOD 命令序列 `FE 00→51 xx→39`（本模组 20% 用 `xx=0x33`），恢复 `FE 00→38` 再恢复用户亮度；并警告 AOD 不保证原渐变/灰度，需检查可读性；`28→10` 不能保留画面。BSP 当前只公开 `bsp_display_brightness_set(0–100)`、`bsp_display_off/on`，**没有公开 AOD 封装**，需薄板级适配并做真机验证（S6、S10）。
- **AOD 门槛与降级：** v1.1 进入前必须通过 H3/H4/H5：序列可逆、唤醒恢复原亮度、AOD 平均 ≤15 mA、8 h 无可见烧屏/残影；任一项失败则 AOD 关闭，退回 v1 的 DIM 静态（或按用户 `timeout` 熄屏）。不把 AOD 作为 v1 发布硬依赖。
- **Light sleep / deep sleep 不进 v1。** Vibe 文档的 light sleep 路径要求睡前排空外设、停 Wi-Fi、配置触摸/AI/USB 唤醒，且 USB 唤醒需主机真实总线挂起/TinyUSB 协同；deep sleep 会重启、丢失 RAM 与当前会话（S5、S6）。USB-Iris 主通道要求常连心跳，v1 用“屏熄 + MCU 运行”的软件休眠，硬件 light sleep 仅列 P2 研究。
- **只读偏好的落地口径：** `brightness` u32(20–100, 回退80)、`lang`(1 EN/2 zh)、`timeout`(0–600s, 回退0)、`rotate`、`haptics`、`shared/wifi_ssid/wifi_password` 均为 NVS 既有约定而非稳定公共 API；升级 Vibe 时要对照对应固件源码核对范围（S2）。Token Dial 不写 `sysmeta`、不擦除/格式化它，不把全局偏好改写成自己的值。
- **应用本地覆盖不是写回：** 亮度 cap、语言覆盖、声音/安静时段/环境适配全部进 `token_dial` NVS；`B_vibe` 仍是硬上限，`haptics=0` 仍可一票否决；Vibe 设置改变后启动/恢复重读。

**只读偏好字段读取清单（官方约定，不是稳定公共 API）：**

| 来源/键 | 类型与范围 | 校验/回退 | Token Dial 用法 |
|---|---|---|---|
| `vibe_prefs/brightness` | u32，20–100 | 缺失/非法回退 80；读失败回退 80 | 作为 `B_vibe` 上限；ACTIVE 有效值 `min(B_vibe, brightness_cap)`；boost 可达 `B_vibe` |
| `vibe_prefs/lang` | u32，1=EN / 2=zh-CN | 缺失/非法回退 1（或按文档默认） | 本地语言覆盖为 0 时跟随；L3 仅改 `token_dial` 覆盖 |
| `vibe_prefs/timeout` | u32 秒，0–600；0=不自动休眠 | 缺失/非法回退 0 | 只决定 `SLEEP+DND` 自动阈值；不决定 AOD（AOD 还要 `timeout=0`+验证通过） |
| `vibe_prefs/rotate` | u32 布尔 | 回退关 | v1 按竖屏 R60 固定布局，不自动改旋转；读到开启需 H12 评估（避免画面/触摸错位） |
| `vibe_prefs/haptics` | u32 布尔 | 回退开 | `0` 时全局禁止振动；本地开关只能再关不能覆盖为开 |
| `shared/wifi_ssid`, `wifi_password` | NVS 字符串 | 校验长度/配对；空密码仅对开放网络有效；错误/超长不当作开放网络 | 仅 Wi-Fi 备通道适配层按需读取，不写日志、不缓存明文 |

### 3.4 亮度与刷新约束

- **亮度优先级：** `B_vibe` 是上限；`ACTIVE = min(B_vibe, brightness_cap)`（默认 cap=60%）；`BOOST = B_vibe` 持续 10 s；`DIM = 约30%`（不低于 10%）；`AOD = 20%`；`SLEEP = 屏熄`。恢复/退出时回到有效 ACTIVE 亮度；临时亮度不持久化（S2、S18）。
- **刷新：** 只有状态变化/页面转场/一次性自检播过渡帧，上限 30 fps；稳态只允许 ≤1 Hz 状态点或零帧。TE_SYNC 下每次 present 仍推整帧 460,800 B，40 MHz 约 24.3 ms，因此“少提交”比“优化脏区”更省电（S17）。
- **烧屏：** 纯黑背景、避免大面积白/黄/青亮块；亮度上限默认 60%、AOD 才 20%；全屏静态内容每 10 min 整数平移 ±2 px；AOD 只保留细弧/小数字。
- **历史电流只做对照：** 320 MHz、60% 亮度、静止画面整板黑≈78 mA/白≈160 mA（非所有条件，不可当验收）；AOD 历史约 10 mA 待复核；light sleep 保留显示 12.3 mA/拔屏 2.98 mA（条件不全，勿跨表拆算；S7）。
- **像素偏移实现：** 只在空闲/非过渡时以整数像素移动整个 L1 内容层，命中区域随偏移同步；不在 AOD 唤醒瞬间跳变；时钟/安全区边界做 clamp 验证。
- **拒绝的“省电”：** 不用软件 RGB 压暗冒充低亮度面板；不关闭 TE 省总线（撕裂风险）；不把帧率降到影响可读性；不在 AOD 显示秒级倒计时导致每秒全屏刷新。

### 3.5 电量、充电与 USB 插拔的 UI 策略

- **数据源与去抖：** 经 BSP 或对应 Vibe 0.2 板级适配读 BQ27220，5 s 周期；校验电压合理范围与 SOC≤100；充电/放电方向采用 DSG + 电流符号的 3 拍（约 15 s）锁存，避免瞬时负电流清掉充电态（旧 claw 实现可作参考，S13）。
- **没有专用 VBUS 检测：** 不得宣称“插线即时识别”；`充电=true` 与“USB 已供电”不等价，满电浮充可能表现为未充电（需 H11 验证）；HUSB320 不在公开 BSP I2C 列表，不直接碰。
- **数据不可用：** 样本非法/读失败/超时均按“不可用”，绝不把缺失渲染成 0%，也不触发低电告警；L2/L3 诊断保留最近有效值时必须带年龄。
- **低电阈值参考：** 旧 claw 在 <10%/<2% 给提示、<2% 连续三拍请求关机；Token Dial v1 不主动关机（避免越过平台/恢复流程），只按 glyph 与 L2/L3 提示，是否关机由平台决定。

**主屏 glyph 最小化规则（对 D1 的受控例外）：** 默认 USB 常电/已确认充电时槽位为空，顶栏右侧仍只有连接状态；glyph 仅 18×10 px、单色、静态、位于顶栏最右独立槽位，不进入配额环、不改环几何、不参与动画。

| 条件 | L1 glyph | L2/L3 | 说明 |
|---|---|---|---|
| 启动/ACTIVE 正常，已确认充电 | 隐藏 | `BATTERY xx% · CHARGING` | 默认桌面形态，不打扰 D1 |
| 确认放电（锁存，约 15 s）且 SOC>15 | 显示（ash/bone，小号静态） | `BATTERY xx% · ON BATTERY` | 无声音/振动/唤醒；不显示续航分钟 |
| SOC≤15（进入），SOC>20 才退出低电态 | 显示 caution 色小 glyph | 同上 + 低电标识 | 滞回 5 pp，防抖；不主动关机、不抢配额环颜色 |
| 电池不可用/读数非法/未初始化 | 隐藏 | `电池 —` | 绝不显示 0% 或假电量；不触发告警 |
| AOD | 仅低电（≤15）显示 | — | 其他情况隐藏，减少亮像素 |
| SLEEP+DND | 隐藏（屏熄） | — | 插电/拔电均不唤醒 |

- **插电/拔电：** 不自动跳转、不唤醒、不改锁屏/页面；充电确认后 glyph 在 15 s 内淡出到隐藏；拔电后 glyph 在 15 s 锁存窗口后出现（AOD 在下一次 1 Hz tick 更新）。
- **L2/L3 展示：** 可显示 SOC、充电态/在电池、电压/电流诊断（默认放在 About/诊断，不占 L1）；`time_to_empty_min` 只作诊断原始值，不换算宣传续航；不显示“还能用 xx 分钟”。
- **低电策略：** ≤15% 仅 glyph + L2/L3 提示；≤10% 可停止可选提示音/麦克风采样（若已启用）；≤5% 保持核心显示与只读同步，提示接 USB，不主动调用 `bsp_power_set_shutdown`。
- **USB 插拔与睡眠：** SLEEP 下插电不点亮屏；AOD 下只在下一次 tick 更新低电 glyph；ACTIVE 下最多顶部 glyph 出现/消失，不弹模态、不切换页面。
- **满电浮充回退：** 若 H11 证明满电+USB 被 BQ27220 报为放电，则 v1 采用“仅 SOC≤15% 显示 glyph”的保守规则（隐藏高处放电 glyph），避免正常插电桌面误报。

### 3.6 状态迁移与守卫表

| 当前态 | 事件与守卫 | 下一态 | 立即动作 |
|---|---|---|---|
| ACTIVE | 无触摸/AI 达 60 s，且 `timeout=0` 或 `timeout>60` | DIM | 有效亮度降至约 30%；取消动画/BOOST；继续数据刷新 |
| ACTIVE / DIM | `timeout>0` 且空闲达 `timeout` 秒 | SLEEP+DND | 屏熄（off+Sleep In）；停动画；强制静音/停马达；保留心跳 |
| DIM | `timeout=0` 且总空闲 ≥240 s，且 AOD 已验证启用 | AOD | 进入极简画面；面板 20%；`FE00→51 0x33→39`；≤1 Hz；否则保持 DIM 静态 |
| 任意态 | 连续面朝下 ≥0.8 s；触摸拖动中则等释放后重新计时 | SLEEP+DND | 同 SLEEP 动作；不展示 AOD；唤醒后再武装 |
| SLEEP+DND | 触摸按下 | ACTIVE（仅唤醒） | 恢复有效亮度/画面；消费该次事件；抑制 300 ms 幽灵点击 |
| SLEEP+DND | AI 任意手势/长按 | ACTIVE（仅唤醒） | 仅恢复当前页并消费，释放后再按；不进入 Deck |
| DIM / AOD | 触摸按下/抬起（符合目标） | ACTIVE | 恢复亮度/完整内容；按当前页执行正常 tap/滑动手势 |
| DIM / AOD | AI 按下（任意时长） | ACTIVE（仅唤醒） | 恢复当前页并消费事件；释放后再按才执行单击/双击/长按 |
| 任意态 | 触摸（非 SLEEP 唤醒） | ACTIVE + BOOST 10 s | 临时提亮到 `B_vibe`；10 s 无新触摸后回落有效 ACTIVE 亮度 |
| 任意态 | 静音条件命中/解除 | MUTE 开/关 | 只改变允许声音/振动；不改变亮度/内容/当前显示态；退出时强制 stop 全部输出 |

## 4. 传感器 / 按键 / 声学融合

### 4.1 BMI270 翻面与唤醒去抖

- **只做翻面（face-down）：** 使用 `bsp_imu_init() → bsp_imu_start(BSP_IMU_CONFIG_DEFAULT()) → bsp_imu_get_accel()`，默认 100 Hz accel/gyro、±4 g；应用可按 40 ms 轮询/抽取。
- **判据：** 屏幕法向轴分量低于阈值（官方示例 `az <= -0.70 g` 作参考，具体轴需 H8 标定）且持续 **0.8 s**；加 0.3–0.5 s 低通/去抖，避免放下瞬间晃动误判。
- **动作：** 连续 0.8 s 翻面 → `SLEEP+DND`（熄屏 + 静音 + 停提醒），不进 AOD；记录一次状态迁移；取消尚未开始的提示音/振动。
- **唤醒再武装：** 触摸/AI 唤醒后，必须先返回非翻面且稳定（例如 0.5 s），再等约 1.2 s 才重新允许翻面检测，防止手拿/翻转过程立刻再次熄屏；按住 AI 不应在唤醒后触发 Deck。
- **失败降级：** 传感器不可用/I²C 错/初始化 5 s 重试仍失败 → 关闭翻面功能，仅保留 DIM/timeout 休眠；不能因 IMU 错误卡住启动。
- **SLEEP 中停 IMU：** 可 `bsp_imu_stop()`/`deinit` 或降低 ODR（需验证 `BSP_IMU_CONFIG_DEFAULT` 之外的配置支持），唤醒后再启动；v1 先按“SLEEP 停 IMU”设计并 H8 量收益。
- **轴映射：** 旧 claw 的 `mosaic_imu_platform.c` 明确 BMI270 相对屏幕旋转 90°，并做了 `screen pitch = sensor roll / screen roll = -sensor pitch` 变换；Token Dial 若直接用 BSP accel 值必须重新标定屏幕法向轴，不能照抄旧代码（S15）。
- **不做：** 摇动/敲击/拿起唤醒、陀螺仪手势、翻转亮屏 AOD、和触摸组合的体感手势；官方 `imu_gesture` 的 shake/tilt 只证明可分类，不代表桌面误触发率可接受（S12）。
- **边界：** 翻面只控制本应用睡眠态，不强制系统关机；抬起/翻转回正面不自动唤醒，仍需触摸或 AI（避免误亮与“翻页触发”）。

### 4.2 AI 键时序与全状态矩阵

- **去抖与单击：** 按下/释放去抖 30 ms；短按定义为首按按住 ≤300 ms 并释放；释放后不立刻触发，而是等待 280 ms 双击窗结束（延迟 ≤280 ms，换来无误单/双冲突），窗内无第二次按下才触发单击。
- **双击：** 首按释放后 280 ms 内第二次按下并释放（每次短按 ≤300 ms）→ 立即触发双击并取消待发单击；不在首按释放时立刻发单击。
- **长按：** 从按下起 1.2 s 连续保持 → 长按 1.2 s；触发后置 `long_fired`，释放不产生单击；长按期间不重复触发（无 repeat 导航）。
- **重置配对：** Pair/About 内需 **2×3 s、两次间隔 ≤10 s** 的确认长按；1.2 s 长按不能清除，单击/超时取消；此流程在 H7 标定。
- **启动防抖：** 开机后 1500 ms 内或 AI 仍处按下状态时忽略；释放后重新按下才生效；开机按住 AI 进 Vibe Mode时 Token Dial 不运行，不存在应用冲突。
- **触摸与 AI 并发：** 触摸优先；AI 事件丢弃到释放。双指/多指只用于识别并拒绝，不承载任何必要流程。

| 当前场景 | 单击 | 双击 | 长按 1.2 s | 说明 |
|---|---|---|---|---|
| ACTIVE · L1 主盘 | 打开 PULSE | 切换 Agent / 主窗口（按现规） | 打开 Command Deck | 与 DESIGN_BRIEF 交互表一致；不触发告警音 |
| ACTIVE · L2 PULSE/LEDGER | 下一个页签 | 切换页签 | 返回上一级/主盘 | 保持上下文；不改变快照 |
| ACTIVE · L3 Deck | 确认/选择当前行 | 无动作（防误触） | 退出 Deck 回主盘 | Pair/About 重置用 2×3 s 特殊流程 |
| Pairing / 重置确认 | 重新生成/确认（按当前提示） | 无动作 | 返回（不直接清除） | 清除需明确二次 3 s 长按，不因 1.2 s 误清除 |
| DIM / AOD | **仅唤醒到 ACTIVE 当前页并消费**（不执行原单击） | 忽略 | 忽略（按住不进入 Deck；释放后再按） | 采用 Vibe“首次 AI 只恢复当前页”的语义（S5） |
| SLEEP+DND / 面朝下 | 仅唤醒；不执行动作 | 忽略 | 忽略 | 首次触摸同样只唤醒、抑制 300 ms 幽灵点击 |

- **开机 Vibe Mode 冲突边界：** AI 低电平在开机瞬间由 bootloader 采样，按住即进入 Vibe Mode；Token Dial 不运行。应用只处理启动初始按住/长按误判，不尝试拦截或模拟 bootloader（S3）。
- **不可用输入：** BOOT（GPIO61）只用于 ROM 下载，POWER 键归 SAM8108 开关机；二者不得注册为应用输入或隐藏快捷键。
- **组合手势：** 不支持触屏+IMU+AI 组合、双指缩放、三指滑动、摇动切页；2 触点仅用于识别并拒绝第二指/防误触。
- **失败降级：** 若 AI 键时序误识别率过高，先加宽双击窗口/长按阈值并加确认页；极端情况降级为“单击/长按”两手势，但在切换前保留触摸全部功能。

### 4.3 麦克风“自适应提示音量”（v1.1 可选，默认关）

- **触发条件：** 用户显式开启声音，且再开启“环境音量适配”；非安静时段、非面朝下/SLEEP、非 STALE/OFFLINE/UNPAIRED/DEMO、即将播放可选提示音前。
- **其他时刻不开麦：** 不初始化、不采样、不做环境分贝计、不做唤醒词监听；默认声音关闭时麦克风完全不参与（S18 隐私口径）。
- **流程：** 保持 PA 静音 → 打开 ES8311 ADC/麦克风 → 采约 150 ms（标定上限 ≤200 ms）→ 计算 RMS（dBFS）→ 关闭麦克风/释放 codec → 选档。
- **分档初值【测】：** 安静（如 <-50 dBFS）降低提示音 6–9 dB；正常（-50..-30）按额定低音量；嘈杂（>-30）**不提高音量**，改仅视觉 +（若允许）触觉；阈值与时长全部由 H10 标定。
- **最小化与安静时间：** 只存在 RAM 中的瞬时标量（档位），不保存波形/录音、不写入 NAND/NVS、不经 USB/TCP 上传、不进日志；22:00–08:00 永不采样、永不发声；时间未同步也按静音；L3 单独开关并写明“仅提示音前短暂采样，不录音不上传”。
- **失败降级：** 采样超时/失败/被占用 → 跳过自适应，按固定低音量或仅视觉/触觉，不重试到影响主流程。
- **其它用途评估：** 常开环境噪底/分贝计、语音唤醒词、拍手唤起、录音备忘录、云端 ASR 均不在 Token Dial 范围；它们要么需常开麦克风/模型分区，要么破坏“只读、克制、低功耗”的定位，明确不用。

### 4.4 3 W 喇叭约束与触觉语法

- **硬件路径：** ES8311 + NS4150B 驱动 3 W 喇叭，PA_CTRL=GPIO45；仅在提示音播放期间拉高 PA，播完关闭；禁止与麦克风采样同时开 PA（防回声/啸叫）。
- **统一音频格式：** 输出统一为 **24 kHz 单声道 S16**（GSP 路径经 BSP `esp_codec_dev` 以该格式输出；Raylib 回退用其音频后端契约，短写要重试、stop 失败要重试；Host 不验证设备音频，必须真机听测，S16）。
- **提示音边界：** 全部程序合成、≤1 s、低音量、5–10 ms 淡入淡出/限幅；无背景音乐、无导航音、无采样游戏音效；同一状态只提示一次，默认静音，开启后才生效。
- **软起落/保护：** 开启 PA 前先输出静音帧，结束先静音再关 PA；软件限幅避免削波；用麦克风/录音验证无 pop、无破音；失败则关闭提示音只用视觉/触觉。

| Cue | 触发（每次状态跃迁一次） | 声音形态（合成，总计 ≤1 s） |
|---|---|---|
| `CUE_SOFT` | PACE / 80% 进入（可选） | 单次柔和短音，约 180–300 ms，低音量 |
| `CUE_WARN80` | 80% 进入（可选；与 PACE 不叠加） | 2 短音，总长 ≤600 ms |
| `CUE_CRIT95` | 95% 进入（可选） | 3 短 + 1 长，总长 ≤1 s |
| `CUE_OVER` | OVER 进入（可选） | 单次低频闷声 ≤500 ms |
| 静音条件 | 默认关、安静时段、面朝下、SLEEP、STALE/OFFLINE/UNPAIRED/DEMO、导航/刷新 | 0 输出，不开 PA |

**触觉语法（强度 0–100，时长软件计时，无硬件定时）：**

| Token | 模式 | 用途/预算 |
|---|---|---|
| `ACK` | 20 ms @ 30% | 可选按键/确认反馈；非必要不给 |
| `LIGHT` | 60 ms @ 约50% | PACE/80% 进入时一次 |
| `CRIT95` | 2×60 ms，间隔 80 ms（≥60 ms） | 95% 进入时一次 |
| `OVER` | 1×260 ms @ 约80% | 触顶进入时一次 |
| 停止/兜底 | 任意状态退出/翻面/SLEEP/静音/超时立即 `stop` | 脉冲按真实经过时间结束，误差目标 ≤20 ms；不使用连续振动/强度斜坡 |

- **静音与预算：** `haptics=0`（Vibe 只读）或本地触觉关、安静时段、面朝下、STALE/OFFLINE/UNPAIRED/DEMO 全部不震；正常数据刷新、未配对、过期、离线、DEMO、导航不震不响；同级提醒最小间隔 60 s、每 15 min ≤6 次、每小时 ≤12 次；同一周期/同一级只触发一次（滞回 +2 pp 或新周期才重新武装，S18）。
- **窗口与回差：** 只有向上跃迁边沿触发；回差解除后再次进入才算新事件；不因日志写入、重连 banner、数据 age 更新触发；翻面/静音/休眠进入时立即取消未播放音与未震动完的脉冲。
- **硬件失败：** 马达不可用/强度设置失败→停止尝试并静默降级到视觉（不报错弹窗）；提示音失败→静默降级到视觉/触觉；两者都失败仍保留视觉三通道。

### 4.5 输入冲突与优先级裁决

1. **熄屏唤醒优先：** `SLEEP+DND` 中触摸/AI 只负责唤醒；不派发页面动作，300 ms 内幽灵释放丢弃；DIM/AOD 首次触摸可执行、首次 AI 只恢复当前页并消费（按住 >1.2 s 也不进 Deck）。
2. **翻面优先于界面：** 确认面朝下 0.8 s 即进入 `SLEEP+DND`；若手指正在拖动，不在半途打断，等释放后重新计满 0.8 s 再休眠。
3. **触摸优先于 AI：** 同一帧同时出现触摸与 AI，触摸事件照常处理，AI 丢弃直到释放（防误开 Deck）；单指优先，第二指出现即拒绝，无缩放/组合手势。
4. **启动优先于长按：** 启动 1500 ms 内或 AI 初始仍按下，全部忽略；释放并再次按下才进入手势判定。
5. **MUTE 不阻塞输入：** 静音层只影响声音/振动，不影响触摸、AI、唤醒或日志写入；BOOT/POWER、左槽摄像头、扩展排针、双磁力计原始数据均不进入输入仲裁。

## 5. 存储、隐私与生命周期

### 5.1 本地 30 天 Runway Log（`/nand/token_dial/`）

- **目的与边界：** 为 L2/L3 提供本地最近 30 天余量/重置/状态跃迁轨迹（只做汇总参考，不冒充账单/官方历史）；只存**归一化数值**，不存原始 JSONL、提示词、项目名、邮箱、token、cookie、会话 ID 或截图。
- **文件布局：** 目录 `/nand/token_dial/`；日志子目录/文件按日 `runway-YYYYMMDD.bin`，最多 30 个；另有一个小 `meta` 双槽（schema/seq/CRC/日索引）用于恢复；不碰 `/router_rules`、`desk_clock`、`/nand/apps/*` 或 Vibe 目录。
- **记录格式（初定）：** 32 B 对齐定长记录：`schema/ver(1)`、`provider(1)`、`window(1)`、`state(1)`、`used_pct(1, 0–200)`、`source/flags(1)`、保留、`utc_offset_min(2)`、`observed_at(4)`、`resets_at(4)`、`seq(2)`、`crc32(4)`（实际打包 24–32 B，H15 校验）。
- **时间口径：** 只写 Host 快照带来的 UTC `observed_at` 与有效范围；设备墙钟不作排序/过期权威；无有效 Host 时间/快照时不写；本地展示时用记录的 `utc_offset_min` 还原本地时刻。
- **写入时机：** ① 状态向上/向下跃迁（80/95/OVER/PACE/STALE/OFFLINE）去重后；② 每个 provider/window 最多每 15 min 一条周期样本；③ 日切文件轮转；**不按 5 s 心跳/每次快照写**。
- **去重：** 同 `(provider, window, resets_at, observed_at)` 幂等；同一 reset 周期同状态重复样本只保留首条/周期条；告警逻辑与日志写入解耦，写日志失败不触发告警或声音。
- **批量：** RAM 累积 dirty 记录，周期/守时 flush（至少 15 min 或关键状态边沿）；最多丢失最近一批（≤15 min），不因掉电写半条被信任记录。
- **原子提交：** 追加带 CRC 的完整记录并批量 `fsync`；日切先写完旧文件并同步，再创建新文件；活跃头/尾或双槽元数据带 `seq+crc`；启动时从尾部回扫到最后一条 CRC 有效记录；**绝不原地截断活跃文件**；掉电恢复语义以 H15 为准。
- **写放大控制：** 批量写入 + 日轮转 + 去重，设计目标 ≤16 KB/日（30 天 ≤480 KB，远小于 128 MB NAND）；不记录费用/Token 明细到 NAND；若实测日写入放大超过设计值 5 倍或擦除异常，则降频/合并/关闭日志。
- **保留与轮转：** 启动/日切时删除 >30 天文件；单日文件上限（如 ≤64 KB）防止异常刷写；保留最近 30 天，不把旧文件移出设备；无云同步。
- **损坏恢复：** 尾部损坏→回退到上一条有效 CRC；文件损坏→当日重建并记录事件（不写敏感内容）；挂载失败/只读→不格式化、禁用写入并提示本地日志不可用，显示功能继续。
- **组件的边界：** LittleFS/NAND 挂载由板级组件负责（`mosaico_nand_storage` 不自动格式化、同步写、2% 坏块预留）；不通过 Raylib save（≤256 B）存日志；`storage.get_free_space()` 在旧 Lua 上不可靠，容量以 LittleFS/板级 API 为准（S12、S16、S17）。

### 5.2 偏好、配对密钥与清除/恢复

- **应用私有偏好（NVS `token_dial`）：** 声音开关（默认关）、本地触觉开关（只能进一步关，不能越过 Vibe `haptics=0`）、安静时段（默认 22:00–08:00）、环境音量适配（默认关）、`brightness_cap`（默认 60，实际生效 `min(B_vibe, cap)`）、语言覆盖（0=跟随 Vibe/1 EN/2 zh）、日志开关（默认开，可关可清）。小型键值，不经 Raylib save 256 B 限制。
- **凭证与密钥：** Host Bridge 保留全部 OAuth/云 token/cookie/prompt/项目路径；设备端不存任何宿主凭证。ESP-Iris 的 TCP 配对密钥留在官方 `esp_iris` NVS，不复制、不打印、不写第二份；6 位配对码由 Host 生成/校验、120 s 有效、单次使用（非云认证，S18）。
- **快照缓存：** 设备只接收白名单只读快照（数值/枚举/UTC 时间/offset）；快照 schema `additionalProperties:false`；STALE/OFFLINE 保留最后数值与观察时间，超过硬过期丢弃窗口；缓存不得包含凭证/原始日志/项目名/邮箱。
- **日志不写敏感内容：** 不记录完整快照 JSON/Hex dump/SSID/密码/配对码/密钥/上游 URL/body；错误码只记枚举与时间；调试输出默认关闭并脱敏；Host 侧日志同样只记 `provider/state/observed_at/age/error_code`。
- **清除本地轨迹：** L3 About 提供“清除本地记录”，二次确认后删 `/nand/token_dial/runway-*.bin` 并停写；不擦除其他应用或 `/nand`；清理后 L2/L3 显示“无本地记录”而非空图。
- **恢复默认设置：** 只清 `token_dial` NVS 并回到默认（声音关、cap60、跟随 Vibe 语言、日志开/可再关），不影响 Vibe `sysmeta`、ESP-Iris 配对密钥、Host 配对。
- **解除 Host 配对：** Pair/About → 2×3 s 确认 → 通知 Host 丢弃绑定并回 UNPAIRED；设备端不擦除 `esp_iris` 密钥；如需撤销 TCP 凭证，由 Host 调官方 `iris forget-pairing` 与产品授权流程。
- **整机恢复：** 不提供一键格式化 `/nand` 或 `sysmeta`；整机恢复只走官方 Vibe Recovery/`mosaico.py` 流程，且不触碰现役 homing/Desk 设备（S4、S19）。
- **AOD/日志隐私：** AOD 只暴露余量/极简状态，不含 Agent 名称/会话/费用；面朝下即熄屏；日志仅百分比/时间/状态枚举，仍是本地隐私信息（可清/可关）；L3 固定说明“仅显示汇总，设备不保存原始日志”。
- **隐私验收：** 对 NAND、NVS、日志、USB/TCP 抓包、发布包与 `evidence/` 做敏感模式扫描（token/secret/cookie/Bearer/sk-/prompt/项目名/邮箱/配对码/密码），目标 0 命中；确认无 camera 调用、无 shell/远程审批、无配额回写（H16，S18）。

### 5.3 Runway Log 记录字段与校验

| 字段 | 字节 | 取值/约束 | 隐私与用途 |
|---|---|---|---|
| `ver/schema` | 1 | 当前 1；未知版本拒读该文件 | 迁移与损坏隔离 |
| `provider` | 1 | 1=Claude Code，2=Codex；其他保留 | 双 provider 汇总，不存账号/项目名 |
| `window` | 1 | 1=5H，2=WK；其他保留 | 只做窗口维度 |
| `state` | 1 | normal/pace/warn80/crit95/over/stale/offline（枚举） | 状态轨迹，不存原始文案 |
| `used_pct` | 1 | 0–200 的整数百分比 | 核心数值；缺失不写 0，整条不写 |
| `source_flags` | 1 | bit0 official/estimated、bit1 pace reliable、bit2 stale 等 | 来源/质量标记，不冒充官方 |
| `pad/offset` | 1+2 | 对齐 + `utc_offset_min`（-720..840） | 本地展示时间，不含地区/时区名 |
| `observed_at` | 4 | UTC epoch 秒，来自 Host 快照 | 排序与年龄，设备墙钟不当权威 |
| `resets_at` | 4 | UTC epoch 秒，来自 Host 快照 | 周期边界/硬过期判断 |
| `seq` | 2 | 递增模 65536，CRC 覆盖 | 去重与恢复 |
| `crc32` | 4 | IEEE CRC32 覆盖本记录 | 拒绝半条/损坏记录 |

- **不写入字段：** `snapshot_id` 原文、原始 JSON、项目路径、账号、邮箱、prompt、回复、token、cookie、费用明细、原始日志行、配对码。估算费用/Token 汇总若要展示，只来自 RAM/当前快照，不落 30 天 NAND 轨迹。
- **容量上限：** 每窗口每 15 min 至多 1 条 + 去重边沿，按 4 个 provider/window 组合估算约 ≤400 条/日、≤13 KB/日；日文件上限 64 KB，30 天目录上限约 1 MiB；超出即轮转/限频而非丢弃旧历史前无限增长。

### 5.4 生命周期动作与边界

- **清除本地轨迹：** L3 → About → 清除本地记录（二次确认）→ 删除 `runway-*.bin` 与日志 meta；保留偏好与 Host 配对；不删 `/nand` 其他目录、不格式化。
- **恢复默认设置：** L3 → About → 恢复默认（二次确认）→ 只清 `token_dial` NVS 偏好；保留日志、Host 配对、Vibe `sysmeta`、`esp_iris` 与 `/router_rules`。
- **解除 Host 配对：** Pair/About → 2×3 s 确认 → 通知 Host 丢弃绑定、设备回 UNPAIRED；不擦除 ESP-Iris 密钥；撤销 TCP 凭证由 Host 调官方 `iris forget-pairing` 与授权流程。
- **关闭本地日志：** 停写并保留既有文件（可另清），显示/告警/配对继续；恢复出厂/整机只走官方 Recovery/CLI，Token Dial 不提供一键格式化，也不得未经批准刷写现役 homing/Desk 设备。

## 6. 明确排除或降级的“伪硬件融合”

| # | 看似酷但弊大于利的功能 | 裁定与理由 | 替代/边界 |
|---|---|---|---|
| 1 | 常开麦克风、唤醒词、拍手/敲击声控 | **不用**：持续采集破坏隐私与信任、常开 ADC/模型分区占资源与功耗，65 mAh 不支撑；无官方 Vibe 0.2 语音模型集成承诺 | 仅 v1.1 可选“提示音前 150 ms 环境噪底”；默认关，安静时间永不开麦 |
| 2 | 双 BMM150 磁吸底座/翻盖检测/电子罗盘/磁力玩具 | **P2 研究，v1 不用**：没有官方磁吸配件与装配基准；需逐台硬软铁标定，喇叭磁钢/电池/桌面金属会漂移；共享 I²C 与触摸/音频/IMU/电量计争用，且与“余量仪表”核心价值无关 | 用触摸/AI/IMU 翻面实现可靠休眠；未来有磁吸配件再单独立项并做 H8 式误触发测试 |
| 3 | 左槽摄像头/拍照识图/安防/扫码 | **不用**：主板不带摄像头；左槽模块占 GPIO14/暂停 EEPROM，且与 USB 刷机/Serial-JTAG 冲突；隐私敏感度和功耗都与只读配额仪表不匹配 | 保持槽位空置、零初始化；隐私扫描确认无 camera 调用 |
| 4 | BLE 传额度、BLE 配网/接近解锁/HID | **P2，后置**：Vibe 0.2 传输基线是 USB-Iris/TCP，BLE API/安全/共存均未验证；旧固件 BLE 被关且 BR/EDR 与 A2DP/音频竞争；不要为“少根线”新增配对/加密面 | USB 主、Wi-Fi 备；BLE 只做未来研究项，不进 v1 包与宣传 |
| 5 | 电池续航跑分、剩余分钟承诺、“拔电还能用 X 小时” | **不用**：65 mAh 且负载/亮度/网络影响巨大；BSP CEDV profile 80 mAh 与 65 mAh 电芯不一致，低 SOC/温度精度未知；无 VBUS 检测；历史/第三方数据不一致 | 明示 USB 桌面常电；只显示 SOC/充电态（不可用显示 —）；AOD/功耗目标只作实测验收指标 |
| 6 | 全屏常亮 60 fps、常驻动画、满屏亮色主题 | **不用**：AMOLED 烧屏与 78–160 mA 级显示功耗；40 MHz QSPI 整帧 24.3 ms 喂不满 60 Hz，TE 下又无部分刷新；静态仪表不需要 | 纯黑底、静态稳态、过渡 ≤30 fps、2 px/10 min 平移；AOD 仅 20% 极简内容 |
| 7 | 摇动/敲击/拿起唤醒、触屏+IMU+AI 组合手势、多指手势 | **不用/P2**：桌面敲击与拿起误触发高，无官方 tap/pickup API；组合手势不可发现、与翻面休眠和开机 AI 冲突；2 触点实现容量不是多指 UI 的理由 | 单指 + AI 三手势 + 翻面；所有状态切换可预测 |
| 8 | 用电池跑 AOD/常亮、硬件 light/deep sleep 同时保 USB-Iris 心跳 | **不用（v1）；P2 研究**：light sleep 要主机 USB 挂起/TinyUSB 协同、停 Wi-Fi/排空外设，Vibe 文档也说明未接自动空闲释放；deep sleep 重启丢会话；不能把“省电”当已实现 | v1 屏熄 + MCU 运行保心跳；功耗目标用 H4 实测，不宣传未验证续航 |

## 7. Wave 0 硬件验证清单（H1–H17）

> 所有通过标准均需真机原始日志/截图/仪器读数；Host 模拟器只验证共享逻辑与布局，不替代触摸、音频、触觉、NAND 掉电、功耗真机验收（S16、S18）。

| ID | 目的 | 方法 | 通过标准 | 失败降级 |
|---|---|---|---|---|
| H1 | 显示/帧率/撕裂基线 | GSP Scene+Canvas 跑静态 L1 + 20 次转场；TE_SYNC 40 MHz；记录 render/present 与日志；对比 Raylib 回退 | 稳态零/≤1 present/s；过渡 p95 ≤33.3 ms（目标 ≤40 ms）；无花屏/撕裂；内存稳定 | 降过渡帧/减转场；切 Raylib 预烘字模变体（不同时混用 presenter） |
| H2 | 亮度阶梯/可读性/中文字符 | 30/50/60/80/100% 面板亮度拍 L1/L2/L3 双语；测最小字号/对角弧/安全区；对比度按 tokens | 关键中文 ≥18 px、全部文案无缺字/裁切；黑底不刺眼、亮度可区分；R60 圆角不遮内容 | 降低默认 cap/放大关键文本；GSP 字体失败→静态字模/Raylib |
| H3 | AOD 面板序列与恢复 | 用 CO5300 序列 `FE00→51 0x33→39` 进 AOD，`FE00→38`+恢复亮度；测触摸/AI 唤醒与 0/100 亮度恢复；低电量/高温重复 | 画面保留、极简内容可读；唤醒 100 次恢复原有效亮度；无挂死/需复位 | AOD 关闭；v1 仅 DIM 30% + 熄屏；不引用 0x39 序列 |
| H4 | 功耗与 AOD/熄屏电流 | USB 功率计 + BQ27220 1 min 采样；分别 ACTIVE/DIM/AOD/SLEEP 10 min；记录供电/亮度/温升/固件哈希 | 记录各态均值/范围；AOD 平均 ≤15 mA（目标，历史约10 mA 待复核）；SLEEP 稳定无异常；不据此宣称电池续航 | 降亮度/减 AOD 亮像素/缩短 timeout；AOD 降级或取消；优化后重测 |
| H5 | 8 h 烧屏/残影/偏移 | L1 静态 + DIM/AOD 连续 8 h；2 px/10 min 平移；前/中/后固定灰卡拍照与像素统计；同时观察崩溃/堆 | 无可辨烧屏/残影；无堆单调下降/看门狗；像素偏移可见且坐标正确 | 降低亮度/增加偏移频率或幅度/精简亮区；仍失败则缩短亮屏/取消 AOD |
| H6 | 触摸/边角/唤醒/触点数 | 100 次 tap/滑动（含 R60 角落/环边/滑条）；DIM/AOD 首触是否执行、SLEEP 首触是否只唤醒；双指记录触点数/追踪 ID | 单指识别 ≥99%；边角目标 64 px+ 可点；首触/首 AI 语义符合 §4.2；幽灵点击 0；实际触点数记录 | 加严滑动阈值/缩小手势集/放大热区；触摸失效时 AI 键覆盖导航 |
| H7 | AI 键时序/开机冲突 | 100 次单/双击/1.2 s 长按/2×3 s 重置；记录按下-释放时间与动作；上电按住 AI 进 Vibe Mode 后释放重按；BOOT 键验证无应用响应 | 单/双/长按识别 ≥99%，长按误差 ±100 ms 内；双击误单/单误双 0/100；启动按住不触发 Deck；BOOT 无动作 | 调整 280 ms/1.2 s 窗口或加长按确认提示；极端则降低为单击+长按 |
| H8 | BMI270 翻面/轴映射/误触发 | 标定屏幕法向轴；100 次翻面（含慢放/翻转/桌面轻碰/倾斜/扬声器振动）；测 0.8 s 判定、SLEEP、唤醒再武装；记录 I²C 错 | 翻面识别 ≥99%、误触发 0/100、动作落在 0.8–1.2 s 内；唤醒后不立即复睡；传感器缺失时降级可用 | 提高阈值/加长确认窗/禁用翻面；缺传感器时仅 DIM/timeout 休眠 |
| H9 | 振动脉冲/强度/静音 | 用加速度计/激光或录屏+电流探头测 20/60/2×60/260 ms 与强度；触发退出/翻面/SLEEP 看强制 stop；矩阵测 haptics=0/安静时段 | 时长误差 ≤20 ms；退出/静音/翻面/睡眠 100% 抑制；无持续震动/余振 | 降低强度/只用 ACK 或仅视觉；马达失效静默 |
| H10 | 提示音与自适应麦克风 | 安静/正常/嘈杂三档各 30 次：测提示音时长 ≤1 s、无 pop/削波；测 150 ms 采样窗口、分档切换、安静时间永不开麦、无文件/无上传 | 提示音 ≤1 s、PA 播后关闭、无爆音；三档动作符合阈值；安静时间 0 次采样；全程无音频落盘 | 关闭环境适配，固定低音量提示音或仅视觉/触觉；默认静音不动摇 |
| H11 | BQ27220 电量/充电/低电与 glyph | 5 s 采样；已知负载/充电/拔电/满电浮充；跑 15%/20% 滞回与 <10%/<2%；注入非法电压/SOC/读错；对比 BSP 与 claw 适配 | 无非法值被展示；低电 glyph 只在规则内出现；充电锁存 ≤15 s 且不因负瞬时电流误清；不可用显示 —；满电 USB 行为记录并定策略 | 若无法区分放电/满电浮充→glyph 退为仅≤15%；只保留 L2/L3 电量诊断 |
| H12 | Vibe 偏好只读与恢复 | 遍历 brightness 20/30/60/80/100/缺失/非法；lang 1/2/缺失；timeout 0/30/60/300/600/非法；rotate/haptics 0/1；每次读前后比对 sysmeta 哈希；测试 DIM/AOD/退出恢复 | 合法值正确生效、非法回退；`sysmeta` 哈希 0 变化；退出/恢复有效亮度还原；不写 Vibe 命名空间 | 使用文档回退值并在诊断提示；若读取异常则只用本地默认值，不改 sysmeta |
| H13 | USB-Iris 主桥接 | `iris` 设备识别/状态/日志/截图；Host 推只读快照 5 s 心跳；100 次插拔/重启/切会话；注入 3 次心跳丢失与 30 min 旧快照；测 p95 | 设备身份/Boot ID 正确；USB 端到端 p95 ≤500 ms；OFFLINE/STALE 判定正确；100 循环无卡死/句柄泄漏 | 放宽重连退避/降刷新；USB 失败仅走 TCP 备；显示层回退 Raylib 定位 |
| H14 | Wi-Fi TCP 备通道与凭据 | 只读 `shared` 凭据连接同 LAN，跑 19772/19773 认证+快照；测 p95/重连/断网；扫描日志/包确认无密码/Token 泄露；验证非加密通道仅可信 LAN | TCP 端到端 p95 ≤1 s；重连 ≤10 s；凭据不出现在日志/快照；拒绝不可信网络和错误密码 | 仅保留 USB 主通道；TCP 降为手动重连；不实现 BLE 替代 |
| H15 | NAND 日志写入/原子提交/掉电 | 正常 24 h 记录 + 加速 30 天轮转；写满/只读/坏页/挂载失败；在追加、fsync、日切、删旧文件时各注入共 100 次断电；读回最后有效记录 | 每次恢复到最后一条 CRC 有效记录，无半条被信任/启动挂死；30 天目录 ≤30 文件且 ≤约 1 MiB；记录实测日写入/擦除与放大 | 降频至 30 min/仅状态跃迁；改为单文件双槽；降级为日志关闭但显示正常 |
| H16 | 隐私/清除/恢复/出厂边界 | 对 NAND/NVS/日志/USB/TCP 抓包/发布包做敏感模式扫描；测试清日志、恢复默认、解除配对、重新配对；确认相机/扩展槽未初始化；确认不改 `/router_rules`/`desk_clock` | 敏感模式 0 命中；清除/解绑后旧数据不可读、新配对正常；无 camera/shell/配额执行路径；sysmeta/Desk 未变 | 移除泄露字段/关闭日志；配对/清除流程需二次确认并留人工恢复路径 |
| H17 | 并发/声学/热/长稳 | 30 min–2 h 混合：数据刷新+触摸+AI+IMU+可选音/振动+USB 保持+（若联网）Wi-Fi；观察温升/堆/看门狗；手机录马达 5 kHz 啸叫、麦克风-喇叭回声 | 无重启/看门狗/堆泄漏；温升可接受无器件过热；无可闻持续啸叫/明显破音；UI 交互不卡死 | 降亮度/限功能频率/关闭可选音或环境适配；马达降强度/改视觉；限制 Wi-Fi 占空 |

## 8. 来源链接与数据缺口

### 8.1 来源（访问日期 2026-12-21）

- **S1** 官方 Vibe README：https://github.com/esp-mosaico/esp-mosaico-vibe/blob/main/README.md
- **S2** 官方 Vibe 偏好复用：https://github.com/esp-mosaico/esp-mosaico-vibe/blob/main/docs/vibe-settings.md
- **S3** 官方 Vibe 设备模式：https://github.com/esp-mosaico/esp-mosaico-vibe/blob/main/docs/device-modes.md
- **S4** 官方 Vibe CLI：https://github.com/esp-mosaico/esp-mosaico-vibe/blob/main/docs/mosaico-cli.md
- **S5** 官方 Vibe 电源模式：https://github.com/esp-mosaico/esp-mosaico-vibe/blob/main/.agents/skills/mosaico-power/references/runtime-modes.md
- **S6** 官方 Vibe 外设睡眠：https://github.com/esp-mosaico/esp-mosaico-vibe/blob/main/.agents/skills/mosaico-power/references/sleep-peripherals.md
- **S7** 官方 Vibe 功耗测量：https://github.com/esp-mosaico/esp-mosaico-vibe/blob/main/.agents/skills/mosaico-power/references/measurements.md
- **S8** 官方 Vibe UI skill（R60/安全区/模拟器边界）：https://github.com/esp-mosaico/esp-mosaico-vibe/blob/main/.agents/skills/mosaico-ui/SKILL.md
- **S9** 官方 BSP README：https://github.com/esp-mosaico/esp-mosaico-bsp/blob/master/README.md
- **S10** 官方 BSP 头文件：https://github.com/esp-mosaico/esp-mosaico-bsp/tree/master/components/esp-mosaico-bsp/include/bsp（`display.h`、`audio.h`、`imu.h`、`button.h`、`motor.h`、`battery.h`、`power.h`、`esp_mosaico.h`、`magnetometer.h`、`nand_flash.h`）
- **S11** 官方 BSP 板级源码：https://github.com/esp-mosaico/esp-mosaico-bsp/tree/master/components/esp-mosaico-bsp/onboard（`display.c`、`battery.c`、`audio.c`、`sensors.c`、`esp_mosaico.c`）
- **S12** 官方 BSP NAND 存储与示例：https://github.com/esp-mosaico/esp-mosaico-bsp/blob/master/components/mosaico_nand_storage/README.md；`examples/{button_led_test,audio_loopback,imu_gesture,low_power_wakeup,hmi_demo}`
- **S13** 本仓库旧 claw 电量平台（只读参考）：`esp-mosaico-claw/main/platform/mosaic_battery_platform.c`、`esp-mosaico-claw/boards/esp_mosaico/setup_battery_monitor.c`、`third-party/esp-claw/components/lua_modules/lua_module_fuel_gauge/lib/lib_fuel_gauge.md`
- **S14** 本仓库旧 claw Hub/UI 电池显示（只读参考）：`esp-mosaico-claw/components/mosaic_ui/hub/mosaic_hub_app.c`、`components/mosaic_ui/mosaic_ui.c`
- **S15** 本仓库旧 claw 板级/内存与本地实测：`boards/esp_mosaico/board_devices.yaml`、`main/platform/mosaic_imu_platform.c`、`docs/notes/2026-10-22-device-capability-map.md`、`docs/mosaico-tech/design/hardware-and-runtime-facts.md`、`docs/mosaico-tech/software/native-app-and-flash.md`
- **S16** Raylib Lite Engine（pinned `040b84e`）：https://github.com/espressif2022/raylib-lite-engine/tree/040b84e75640c325bca45515a4135f4b1640fd82（`API.md`、`include/raylib_lite/{raylib_lite_action,raylib_lite_input,raylib_lite_audio,raylib_lite_save}.h`、`docs/{audio-design,reference-designs,game-development}.EN.md`、`examples/boards/esp-mosaico/README.md`）
- **S17** 官方 V1.2 手册与本地技术基线：https://docs.espressif.com/projects/esp-dev-kits/zh_CN/latest/esp32s31/esp-mosaico/user_guide.html；`docs/mosaico-tech/hardware/v1.2-user-guide.md`、`docs/notes/2026-10-21-display-levers.md`、`docs/mosaico-tech/design/hardware-and-runtime-facts.md`
- **S18** 项目基线：`token_dial/docs/DESIGN_BRIEF.md`、`docs/DECISIONS.md`、`docs/technical-spec.md`
- **S19** 官方 utils Recovery/产品契约：`mosaico-tools/include/mosaico_recovery_contract.h`（pinned `6dd9695`）与 `docs/ideas-file-release/README.md`、`docs/publishing.md`

### 8.2 数据缺口与待核实项（不得写成既成事实）

- **显示/AOD：** BSP 无公开 AOD 命令封装；CO5300 0x39 模式的实际刷写/恢复稳定性、AOD 平均电流（官方历史约 10 mA，条件不全）、20% 下文字可读性、8 h 烧屏/残影均【测】；默认 60% 的亮度-电流曲线与功耗未测。
- **触摸：** CST9217/CST9220 命名漂移；实际同时触点数、触摸休眠命令、低功耗唤醒行为【缺】；R60 角区点击命中与滑动手势阈值【测】。
- **IMU/磁力计：** BMI270 屏幕法向轴标定、0.8 s 翻面阈值/唤醒再武装窗口、SLEEP 时停 IMU 的功耗收益【测】；双 BMM150 无磁吸配件基准，标定/误触发【缺】。
- **音频/触觉：** ES8311 麦克风环境噪底分档、采样/关闭时延、全双工回声、喇叭最大不削波音量/PA pop、马达脉宽误差与声噪【测】。
- **电源/电量：** BQ27220 BSP 80 mAh CEDV 与 65 mAh 电池的 SOC 偏差、低 SOC/温度/负载精度、满电浮充时 DSG/电流方向、USB 插拔与充电锁存时延【测】；VBUS 专用检测 API【缺】；full-on-USB 的 glyph 策略需 H11 后定稿；不提供任何电池续航承诺。
- **存储：** NAND P/E 周期、写放大、LittleFS fsync/rename 掉电原子语义、坏块/挂载失败降级未实测【缺/测】；旧 claw 的自动格式化风险与 Vibe 路线新组件（不格式化）行为需在目标 Vibe 0.2 构建中确认。
- **连接/平台版本：** Vibe 0.2 下自定义只读快照 RPC 注册、USB/TCP 时延与断连、Wi-Fi 重连/功耗、mDNS 发现【测】；BLE 无传输实现【缺/后置】；TCP 仅认证不加密的威胁模型仅限可信本机 LAN。Vibe 偏好内部字段/范围并非稳定公共 API；`minimum_recovery_version`/`.irisfw` 组件上限等发布参数存在文档漂移，需按目标设备实际 Vibe/Recovery 版本核对（S18、S19）。
- **电源管理与续航：** V1.2 无 PMU/公开 VBUS 检测；`CONFIG_PM_ENABLE`、DFS/light sleep 是否在目标 Vibe 0.2 构建启用未核实；65 mAh 不代表可穿戴/常亮续航。

## 附录 A：可直接引用的设计取值

| 项目 | 取值（v1，另有标注除外） | 依据/备注 |
|---|---|---|
| 显示 | 480×480 RGB565、物理 R60 圆角、安全区按 tokens | S8、S17；坐标整数 |
| 刷新 | 过渡 ≤30 fps；稳态零帧或 ≤1 Hz；无循环动画 | S18 |
| 亮度 | ACTIVE `min(B_vibe, 60%)`；BOOST=`B_vibe` 10 s；DIM≈30%；AOD=20%；SLEEP=屏熄 | S2、S6、S18 |
| 空闲 | 60 s ACTIVE→DIM；`timeout>0` 到点→SLEEP+DND；`timeout=0`+AOD 通过时 240 s→AOD | 设计取值；H4/H5 验证 |
| 面朝下 | 连续 0.8 s→SLEEP+DND；唤醒后再武装需回正稳定 ≥0.5 s + 等待约 1.2 s | S12 示例只作阈值参考；H8 标定 |
| 触摸 | 单指主操作；目标 ≥64 px；首触按状态语义；300 ms 幽灵点击抑制 | S8、S18；H6 |
| AI 键 | 去抖 30 ms；双击窗 280 ms；长按 1.2 s；重置 2×3 s 间隔 ≤10 s；启动忽略 1500 ms/初始按住 | 初值；H7 标定 |
| 提示音 | 默认关；≤1 s；24 kHz 单声道 S16；软起落/限幅；仅播放时开 PA | S16；H10 标定音量 |
| 自适应麦克风 | v1.1 默认关；提示音前约 150 ms（≤200 ms）；只留 RMS 档位；安静时段 0 采样 | H10；不录音不上传 |
| 触觉 | ACK 20 ms/30%；LIGHT 60 ms；CRIT95 2×60 ms 间隔 80 ms；OVER 260 ms；停止兜底；误差 ≤20 ms | S18、DECISIONS D5；H9 |
| 电量 glyph | 18×10 px，顶栏最右独立槽；默认隐藏；放电确认或 SOC≤15 显示；≤15 进入、>20 退出；不可用显示 — 且 L1 隐藏 | H11；满电浮充未知时退回仅≤15 |
| 电量采样/充电 | 5 s 采样；充电锁存 3 拍（约 15 s，8 mA 阈值参考旧 claw）；低电建议 15/10/5 仅提示不关机 | S13；BSP 80/65 mAh 差异需 H11 |
| AOD 目标 | ≤1 Hz；极简 300° 细弧/整数%；面板 20%；平均 ≤15 mA（条件目标）；2 px/10 min 平移 | S5/S6/S7；v1.1 且 H3–H5 通过 |
| AOD 面板序列 | `FE 00→51 0x33→39`；恢复 `FE 00→38`+用户亮度；失败不改 BSP 公共契约 | S6；不得超出已验证范围 |
| 静音 | 安静时段默认 22:00–08:00；`haptics=0`/翻面/SLEEP/STALE/OFFLINE/UNPAIRED/DEMO 全静音；时间未同步保守静音 | S18；H9/H10/H12 |
| 提醒预算 | 同级最小间隔 60 s；每 15 min ≤6 次振动；每小时 ≤12 次；只向上边沿触发一次 | S18 |
| Runway Log | `/nand/token_dial/runway-YYYYMMDD.bin`；32 B 对齐记录；≤1 条/15 min/窗口 + 去重边沿；保留 30 天；≤16 KB/日目标 | H15；掉电丢 ≤15 min |
| NAND/偏好 | 偏好 `token_dial` NVS；绝不写 `sysmeta`/Vibe 命名空间；不格式化 `/nand` | S2、S12；H12/H15/H16 |

## 附录 B：Wave 0 后的发布门与证据归档

- **证据包：** 每项 H 保存 JSON + 原始日志/截屏/实拍/录屏/音频/功率计/BQ27220 采样；记录构建 SHA、Device ID/Boot ID、目标固件/Recovery 版本、供电、亮度与环境条件。
- **发布门：** v1 必须通过 H1/H2/H6/H7/H9/H11/H12/H13/H16，且 H4/H5 覆盖 ACTIVE/DIM/SLEEP；v1.1 AOD 另过 H3/H4/H5 与亮度恢复；v1.1 麦克风另过 H10 且无音频落盘；P2（BLE/磁力计/摇动/light sleep）各自另立研究，不进 v1 包。
- **回写与复现：** 真机通过后把【测】升为【证】并同步本文件/JSON/technical-spec；Host 结果不能写成真机通过；设备 HTTP 访问绕过 `HTTP_PROXY` 防假离线，运行态不占串口防 DTR/RTS 复位，证据需核对 Device ID/Boot ID/固件身份。
- **安全红线：** 未经用户明确批准，不刷现役 homing/Desk 设备、不改 `/router_rules`/Desk 脚本/`sysmeta`；不把设备变成远程审批/shell/配额执行器。
