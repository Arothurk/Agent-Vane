# Token Dial v2.7 真机界面与设计审计（v2.6.0 / WebUI 2.6）

- 日期：2027-01-01（真机采集 16:04–17:30 本地时间，UTC+8）
- 设备：`4553502d49524953010030eda0f4609e`，app **2.6.0** online，boot `14919280185361410216`，crash 0，firmware_mode normal
- 控制面：WebUI/控制台 `http://127.0.0.1:8791`；官方输入/截屏 `mosaico.py iris` + `qa_v20.QaContext`；push_service 持续发送（sent=ok）
- 语言/主题：`lang=1`（中文）、`accent_theme=0` SIGNAL、`dnd=true`、`face_dnd=true`、`brightness=100`、`sound_on=false`、`haptics_on=true`、`aod_enabled=false`、`reduce_motion=false`
- 采集原则：只读导航；未写任何偏好（`/api/prefs` 前后逐字段一致）；待机手动预览后通过触摸唤醒并 RPC `ACTION MAIN + SET_LENS 0` 回到 ACTIVE MAIN LIVE；push service 已释放并恢复 sent=ok（见文末“恢复验证”）
- 截图目录：`D:\Mosaico\agent_vane_ws\evidence\v27-agents\design-audit\shots\`（480×480 原始 PNG）；索引见 `design-audit-index.md`；2× 局部放大检查图见 `zoom/`

> 说明（如实标注待机图来源）：
> - `16_standby_lite_stale.png`、`17_standby_full_stale.png`、`18_standby_full_stale_1m.png` 是本次在真机上通过 `SYSTEM → 电源模式 + / 横滑` 进入手动预览后采集的真实 NIGHT DIAL 画面。因本次脚本注入 AVL1 的 sequence 未置于设备当前序列之上，注入包被设备拒绝（RPC 返回 `01`），所以这几张呈现的是 **STALE 待机态**（虚线点环、`~` 波浪、`STALE`），不是 LIVE/夜间带 DND 图标的版本。
> - `20_standby_full_day_auto.png` 是真实 AUTO 待机（DIM/FULL 日间 LIVE，17:12，90%）本次实拍。
> - `ref_v26_*` 5 张来自同版本 v2.6 官方真机验证证据 `token_dial/evidence/firmware/v2.6/device/`（由 `verify_boot_standby_device.py` 在同一台设备采得），用于审阅 **LIVE LITE 日/夜（23:00 + DND glyph）与 FULL 夜** 的视觉；文件已复制到 `shots/` 并加 `ref_v26_` 前缀，不与本次实拍混淆。

---

## 1. 结论摘要

v2.6 的真机观感已经明显高于一般“固件设置页”：**MAIN 跑道表盘、NIGHT DIAL、COMMAND DECK 三处形成了统一而克制的仪表语言**（纯黑底、骨白主墨、单一 SIGNAL 荧光绿作强调、细刻度、等宽小字 + 窄体展示字），480×480 圆形 AMOLED 下视觉重心稳定，信息密度对一块 2 英寸面板来说控制得不错。

主要问题不在“美观”，而在 **可发现性、诚实文案的一致性、底部/空白区的节奏、以及少量语义色与字号下限**：

1. MAIN 的 lens 指示器只有 y=133 的 2px 圆点（激活态 6–8px 小胶囊），在 480 面板上几乎不可见；横滑切 5H/WK/30D 的发现成本高。
2. MAIN 的 `预计 —` 与 PULSE 的 `ETA —` / BURN `ETA ≈ 1h18m` 语义关系不清，`—` 像坏掉的占位符；`巡航` 胶囊用了类似可点按钮的描边样式。
3. PULSE / LOG 页脚两层胶囊与返回键在 y=429/430 处几乎贴边，OBS 12px 灰字实测很吃力；多处 12px 小字低于 480 面板舒适阅读下限。
4. 只读页 PAIR / HAPTICS 下半屏约 110px 纯黑空洞，PAIR 底部仍提示“点击:调整 · 横滑:行”，与只读事实不符；配对码 123 456 无下一步引导。
5. AGENTS 的 STOP（破坏性操作）用了正向强调色 SIGNAL 绿；副文案 12px 点阵感强，`SESSION 2/3` 兜底标题与 `HOLD AI -> S1` 提示不够友好。
6. SYSTEM → 关于行显示 `TOKEN DIAL v1.0`，而 ABOUT 页是 `TOKEN DIAL v2.6.0`——版本号不诚实。
7. NIGHT DIAL 的 DND 图标只有约 14×12px，在 23:00 夜间画面上像一个小涂鸦；FULL/LITE 的层次本身很漂亮。
8. `05_detail_ledger.png`、`06_detail_log.png` 明确标注了 `演示账本 · NOT LIVE`、`SAMPLE · NOT LIVE`、`本地记录 · NOT LIVE`，诚实度很好；但发布页不能用这两屏当“真实数据”素材。

---

## 2. 采集清单与屏幕状态

| # | 文件 | 画面/状态 | 关键读数（采集时） |
|---|------|-----------|-------------------|
| 01 | `01_main_live_5h.png` | MAIN LIVE lens 5H | 98%，重置 04:55:15 → 21:01，周 99% · 2d15h；AI 胶囊带绿点 |
| 02 | `02_main_live_wk.png` | MAIN LIVE lens WK | 99%，重置 2d15h，ETA — |
| 03 | `03_main_live_30d.png` | MAIN LIVE lens 30D | 43%，重置 16d07h，环终点绿点移到左上；AI 胶囊灰点（当时无 running agent） |
| 04 | `04_detail_pulse.png` | DETAIL · PULSE | 5H 97% / WK 99% / BURN 75.0%/h ≈1h18m；OFFICIAL·官方·7s；OBS 16:06:36 |
| 05 | `05_detail_ledger.png` | DETAIL · LEDGER | 演示账本/SAMPLE·NOT LIVE，1.28M/$4.20，5H/WK/30D 卡（97/99/43） |
| 06 | `06_detail_log.png` | DETAIL · LOG | 7 天峰值柱状图（示例数据），95% 峰值琥珀描边+斜线；隐私说明条 |
| 07 | `07_agents.png` | AGENT DECK | 0 ACTIVE · 4 SESSIONS；4 卡；S1 选中；右下 STOP |
| 08 | `08_hub.png` | COMMAND DECK | 01 显示（选中）…06 配对设备；页码 01/06 |
| 09 | `09_sub_display.png` | 子页 显示 01/06 | 亮度 100%（选中）、大字模式关、减弱动效关、息屏显示关、强调色 SIGNAL、30D 窗口开 |
| 10 | `10_sub_sound.png` | 子页 声音 02/06 | 声音关（选中）、音量 35%、提示音 柔和、自适应提示关 |
| 11 | `11_sub_haptics.png` | 子页 触觉 03/06 | 触觉反馈开（选中）、强度 标准；2 行大卡 |
| 12 | `12_sub_focus.png` | 子页 专注 04/06 | 免打扰开（选中）、面朝下免打扰开、时段 22:00–08:00（只读） |
| 13 | `13_sub_system.png` | 子页 系统 05/06 | 语言 中文（选中）、演示电量 插电、电源模式 常亮、默认窗口 5H、关于 TOKEN DIAL v1.0 |
| 14 | `14_about.png` | 关于 ABOUT | 标语“额度在这里，凭证留在主机。”+ 手势速查卡 |
| 15 | `15_sub_pair.png` | 子页 配对设备 06/06 | 配对码 123 456（选中）、状态 等待配对 |
| 16 | `16_standby_lite_stale.png` | NIGHT DIAL LITE 手动预览 STALE | 17:17，~89%，OPENCODE·5H，○ STALE；仅环+时钟+百分比 |
| 17 | `17_standby_full_stale.png` | NIGHT DIAL FULL STALE | 多出 WK ~96% · 30D ~42%、RESET 21:01 |
| 18 | `18_standby_full_stale_1m.png` | NIGHT DIAL FULL STALE 1m | FULL + `STALE 1m` 年龄 |
| 19 | `19_standby_sleep.png` | NIGHT DIAL SLEEP | 全黑 749B |
| 20 | `20_standby_full_day_auto.png` | NIGHT DIAL FULL LIVE 日间 AUTO | 17:12，90%，WK 96% · 30D 42%，RESET 21:01 |
| 21 | `21_main_stale.png` | MAIN STALE | ~96%，虚线珠环，STALE·23s，AGE --，周条变灰 |
| 99 | `99_final_main.png` | 恢复后 ACTIVE MAIN 5H LIVE | 88%，重置 03:31:21 → 21:01，周 95% · 2d14h |
| ref | `ref_v26_standby_live_lite_day.png` | 官方 v2.6 真机 LIVE LITE 日间（20:25，96%） | 无 DND 图标 |
| ref | `ref_v26_standby_live_lite_night.png` | 官方 v2.6 真机 LIVE LITE 夜间（23:00，96%） | LIVE 左侧带 DND 图标（扬声器+斜线） |
| ref | `ref_v26_standby_live_full_night.png` | 官方 v2.6 真机 LIVE FULL 夜间 | 含 WK 10% · 30D 44%、RESET 18:19 |
| ref | `ref_v26_standby_live_full_day.png` | 官方 v2.6 真机 LIVE FULL 日间 | 20:25 |
| ref | `ref_v26_standby_auto_dim_stale.png` | 官方 v2.6 自动待机 STALE | 用于对照 |

注：屏幕截图是 framebuffer 像素，**不包含 AMOLED 背光亮度**；LITE/FULL 日/夜在 PNG 里颜色几乎一致，夜间只体现为 DND 图标（真实亮度目标是 LITE 日 20 / 夜 15，FULL 日 30 / 夜 20，见 v2.6 设备验证日志）。

---

## 3. 逐屏设计审计（基于实际 PNG 与 2× 放大检查）

### 3.1 MAIN LIVE（01/02/03）——强主视觉，弱导航提示

**做得好的**
- 300° 粗骨白弧（r≈150、stroke 20、起 120° 止 60°）+ 外圈 60 根细刻度 + 弧端 SIGNAL 发光圆点（半径约 6px 带 halo）构成了很有识别度的“余量跑道”；环在 100%→43% 时终点位置变化明显，视觉直接。
- 顶栏 16px mono `TOKEN DIAL // 01`（x=56）与右侧呼吸绿点 `LIVE` 右对齐到 440，干净；hero 数字（~104px）与 `%`（36px）基线关系稳，30D 的 `43%` 没有塌陷。
- 进 `~` 琥珀 + 虚线珠环 + 灰化周条（`21_main_stale.png`）识别度好：`STALE` 琥珀点取代绿点，中间 `STALE · 23s` 填充胶囊、`AGE --`，周条全部降为 DIM_BONE，一眼能看出“旧值不是实时值”。`~96%` 与大号 `%` 的左右关系也对。
- WK 镜头的底部不再显示倒计时箭头而是 `重置 2d15h`，信息更克制；30D 用 `16d07h`。

**不足（像素级）**
- **lens 指示器几乎不可见**：位置 y=133，三个点：激活段仅 7px 宽 × 5px 高（x≈229–235），未激活点半径 2px（直径 4px，x=240/248）。它夹在 `OPENCODE · 5H`（16px mono，y≈108）与 hero 顶部（y=146）之间，对比度低、尺寸小。用户不读文档很难知道可以横滑切换 5H/WK/30D——这是 MAIN 最重要的隐藏手势。
- **`预计 —` 是负向视觉**：金句/主数据是 98%，下面连续三行 `剩余`(16px ASH) / `预计 —`(约 20px，ASH，`—` 很宽) / `巡航`(36px 高描边胶囊)。`预计 —` 在 LIVE 状态长期显示破折号，看起来像数据出错；而在 `04_detail_pulse.png` 的 BURN 卡里同一时刻却出现了 `≈ 1h18m`，用户会质疑两处为何不一致（一个是“会不会在重置前用完”的 pace ETA，一个是 BURN 按当前燃烧率耗尽时间，但界面上没有任何词区分）。
- **`巡航` 胶囊像按钮**：36px 高、1px 浅描边圆角胶囊，和 `← 返回`、`STOP`、`+` 等可点击控件同语言；它其实是状态（pace status=cruise），点了没反应（除 25–76 之外区域单击会打开 DETAIL）。状态建议改成更矮的填充 chip（30px、surface 渐变、无亮描边）或加前缀标签 `状态`。
- **AI 胶囊太小且与版心不对齐**：`AI` 胶囊 36×22px，x=32..68、y=436..458，12px mono；左边缘 32 比全屏内容版心 56（`TOKEN DIAL`、`周`）还靠左 24px。有 running agent 时多一个绿点并改变边框亮度（01/02 有，03/99 无），但这种“有时亮有时不亮”的小点更像闪烁噪声。点击热区本身是 [26,92)×[430,468)，实际可用面积大于视觉。
- **周条与 lens 的关系弱**：底部 `周 [10 格] 99% · 2d15h` 与 WK lens 数据重复；`周` 字 16px ASH，条段 18×14、gap 4；99% 时 10 格全白，95% 时最后一格略短（99 图见 9 格满+1 格短），分段条思路好，但未标出“周额度/重置时间”与 WK lens 的对应，信息偶有 redundancy。
- 对比度：ASH #8A8F98 on #000 ≈ 6.5:1、on 卡片 #171B20 约 5.2:1，纸面合规；但 `剩余/预计/重置` 小字在真实 AMOLED 低亮度下偏灰，实际手臂距离读起来会弱。

### 3.2 DETAIL · PULSE（04）——信息最全，也最拥挤

- Tab 条 x=28..452、y=72..106（34px 高，3 等分，激活 TAB 渐变 #D6FF62→#B4EC2A），清晰；但 34px 触摸高度偏小（实际 hit pad 4px → 42px），对比度与对齐 OK。
- 5H 选中卡（2px SIGNAL 边+左条）、WK 未选卡（dark gradient + hairline）层次清楚；右上的 `97% LEFT` 与左侧 `5H MASTER` 平衡。WK 的 `ETA —` 又出现了空的破折号。
- BURN 卡：`75.0%/h` 大号 mono 左，`≈ 1h18m` 右，中间 8 个 spark 小柱+一个 26px 高柱，精致；但 `BURN · 燃烧率`、`ETA · 用尽` 的中英并置和 `RESET ... → 21:01`、`ETA ≈` 混排，在中文 `lang=1` 下既占宽度又割裂。
- **页脚过密**：`source_obs` 行 y=411..429 的 3 个元素（`● OFFICIAL · 官方 · 7s` 胶囊、`30D 43% · 16d07h` 胶囊、`OBS 16:06:36` 纯文本 12px）与下方返回胶囊 y=430..458 **只隔 1px**；2× 放大可见两排胶囊几乎相接，且 OBS 12px 灰字贴右边缘。这是全屏最明显的排版瑕疵。
- `STALE` 时该行变琥珀描边胶囊 `STALE · 数据过期 · 43s`（截图见 `_debug` 中 take1 的 PULSE STALE 画面），颜色语义正确；但琥珀胶囊与绿色激活 tab 同时高亮，画面重心偏左。
- 逐项文字：`MASTER` 小胶囊 12px、`LEFT` 12px、`RESET` 13px、`OFFICIAL` 14px；12px 在 480 屏上仅约 1.7mm 字高，实测读起来需要贴近。

### 3.3 DETAIL · LEDGER（05）——三卡清晰，12px 标签偏小

- 顶部 `账本` 32px CJK 与右侧 `演示账本 · NOT LIVE` 同级，诚实；但“演示账本”用骨白，`NOT LIVE` 用灰，重要的“非实时”视觉权重偏弱。
- 头卡 1.28M / $4.20 左右对齐漂亮；`来源 ● SAMPLE · NOT LIVE` 用 cyan 点，与 LIVE 绿点区分明确。
- 三张窗口卡（x=28..452，各约 132×166，y=254..420）排版紧凑：`5H` 荧光绿 + `窗口` 灰、`97%` 大 + `%` 小，细进度条 + 绿点，`已用 3%`，`重置 04:54:15`。问题：
  - 卡片内 **12–13px 小标签多达 5 处**（窗口/剩余/已用/重置/时间），在 3 列窄卡里显得细碎；`WK 周窗口` 与 `5H 窗口`/`30D 窗口` 命名不统一。
  - 卡片底边 y=420 与底部返回胶囊 y=430 仅 10px；返回胶囊正好垫在第一张卡左下，视觉上像卡片附属按钮。
  - 示例数字（1.28M/$4.20/97%/99%/43%）是演示数据，发布前必须替换或显著加水印，不能作为真实截图（虽然 UI 已标 NOT LIVE）。

### 3.4 DETAIL · LOG（06）——图表漂亮，页脚同样贴边

- 标题 `近 7 天使用峰值` 与右侧 `本地记录 · NOT LIVE`；7 根骨白柱 M/T/W/T/F/S/S，F 日峰值 95 用琥珀虚线上沿+斜线填充+小黄点，颜色只奖给“最高值”，克制且高级。柱顶数字 12px，底部日期 11–12px，在真实面板上偏小。
- 摘要行 `重置 4 · 最高 95% · 本地记录` 居中，主次清楚；`最高 95%` 琥珀强调得当。
- 隐私条（x=28..452，y=394..430，37px 高圆角填充+锁图标+`仅每日聚合 · 不存提示词`）本身是好组件；但它与返回胶囊（y=430..458）**上下零间隙**，2× 放大能明显看出“贴在一起”。页面底部 `↓ 下滑 · DECK` 与 `← 返回` 位于同一行 y≈444，对齐 OK。
- 因为 NOT LIVE 是示例数据，信息价值主要是“隐私承诺 + 峰值图形态”，不是审计依据。

### 3.5 AGENTS（07）——信息清晰，危险动作语义色错误

- 顶栏 `AGENT DECK // OPENCODE` + `LIVE`，副标题 `0 ACTIVE · 4 SESSIONS`（12px mono，过小且暗）。
- 4 张会话卡（y=88 起，高 76、gap 6）：选中 S1 卡 2px SIGNAL 描边 + 左侧 3px 荧光竖条 + 标题加粗；标题 `Mosaico ASCII小游戏创意方案` 18px CJK 刚好放下。`S2/S3` 的标题直接是 `SESSION 2`/`SESSION 3`，看起来像占位符而不是会话标题。右侧 `IDLE` 12px 灰。
- 副行 `S1 · OPENCODE · 5 SUB · UPD 08:05` 用 11–12px mono 宽字距，灰度较低；这是理解“会话状态/更新时间”的唯一来源，字号与对比度都偏弱。S4 的 `UPD 05:50` 与 S1 的 `08:05` 时间语义没有日期区分。
- **STOP 按钮**：右下 92×31 圆角胶囊，2px SIGNAL 荧光绿描边 + 绿色方块 + 白字 `STOP`。它是破坏性操作（会向 Agent 请求停止），却和全站选中/正向强调共用 SIGNAL 绿，语义危险。qa probe 的选区 (356,424)-(453,455) 只看亮度墨量（阈值 80），改 `AV_COL_OVER`(#FF2E4C)/`AV_COL_CRITICAL` 不会破坏 `stop_present`。
- 底部提示 `TAP: SELECT · HOLD AI -> S1` 全英文、12px、`HOLD AI -> S1` 对中文用户基本不可读。
- 选中的 S1 卡左上角引用了一个 session 标题，而列表里选中卡与 STOP 的距离较远（右上-右下 196px 空白）；单点 STOP 无二次确认，存在误触风险（物理上 STOP 与卡片区相邻，且它是右下最大高亮元素）。

### 3.6 HUB · COMMAND DECK（08）——全站最成熟的一屏

- 顶栏 + 标题 `指令舱 // 设置`（36/28px + 灰 `// 设置`）+ 右侧 `01 / 06`；2×3 磁贴 200×98、gap 8、圆角 12，x=28..436。
- 选中 01：2px SIGNAL 描边 + 柔和外发光 + 左竖条 + 荧光图标 + 荧光序号 `01`；未选中 02–06：深渐变卡片、hairline、暗序号/线性图标、骨白标题、ASH 摘要。图标（显示器/喇叭/振感条/月亮/滑杆/链环）是统一的 1.5px 线性风，放 34px 圆角方框内，识别度好。
- 摘要 `亮度 100%`、`关`、`标准`、`DND 22-08`、`中文`、`等待配对` 及时反映状态，是本产品“一眼掌控”的强项。轻微可挑：
  - 未选中磁贴的序号（02..06）灰度偏低，与选中 01 的荧光形成很大跳跃，但作为层级可接受；
  - 底部提示 `点击:打开 · 横滑:选择 · ←:返回` 13px 灰字较暗；`横滑:选择` 会改变 hub_row 高亮但用户需试错才知道。
  - 02/03/04/05/06 的标题字号 22px CJK 与 01 一致，但卡片标题在图标左下方，视觉重心略偏左；无对齐问题。

### 3.7 六个设置子页（09–13、15）

统一的版式：标题 28px CJK + 右上 `0N / 06`，卡片 28..452，行高随行数 48/54/70/84/98，选中行 2px SIGNAL 框 + 4px 左条 + 呼吸 halo；嵌套控件为：开关 44×24、滑块（−/＋ 26–30px 方形按钮 + 进度条）、枚举（‹ › + 中央胶囊）、只读值（ASH 右对齐）。整体一致性高，开关的“荧光 ON / 暗轨 OFF”非常清楚。

- **DISPLAY 09（6 行，行高 48/gap 6）**：最挤但排序合理（亮度→大字→减弱动效→息屏→强调色→30D）。亮度行 `100%` 与下方只有 ~96px 宽的进度条+刻度，−/＋ 按钮仅 26×24 视觉尺寸（命中区 x 250..300 / >300，高 48）；斜杠数字 `−/+` 在 2× 下有点细。行标签 22px CJK，值单行右对齐，无溢出。`SIGNAL` 胶囊 14px mono，`<` `>` 按钮 26×24，视觉上偏小。
- **SOUND 10（4 行，70/gap 10）**：行高舒展；音量行同样有 96px 进度条 + 35%；`提示音 柔和` 枚举居中。第一行标签“声音”与页面标题“声音”重复，略浪费层级。
- **HAPTICS 11（2 行，98/gap 18）**：两张大卡（169..267，285..383）占不到半屏，下方 110px 纯黑留白；`触觉反馈` 26–28px CJK + 44×24 开关，`强度 标准` 在同一高度带。控件与巨大卡片的比例失衡；缺少“实测反馈/强度说明/预览振动”这类能填充空白并提供价值的信息。底部提示与全站一致。
- **FOCUS 12（3 行，84/gap 14）**：`免打扰 开`（选中）、`面朝下免打扰 开`、`时段 22:00–08:00`（只读灰）。两行都是开，区别只靠标签；只读值 22:00–08:00 没有锁/只读图标，也没有说明它与系统 DND 时段的关系。下方 405..440 留白 35px，节奏尚可。
- **SYSTEM 13（5 行，54/gap 8）**：`语言 中文`（选中）、`演示电量 插电`、`电源模式 常亮`、`默认窗口 5H`、`关于 TOKEN DIAL v1.0`。两个问题：
  - **`关于` 行版本号 `v1.0` 与 ABOUT 页 `v2.6.0` 及设备固件 2.6.0 不一致**（很可能是 UI 契约版本），作为“关于”入口的副标题会误导。
  - `关于` 是唯一会打开新页面的行，却没有 `›` 或跳转暗示，右侧灰字看起来像只读值（与 PAIR 的“状态 等待配对”完全同构）。
- **PAIR 15（2 行，169..267 / 285..383）**：`配对码 123 456`（26px mono 大号）与 `状态 等待配对`（灰）。与 HAPTICS 同样的下半屏 110px 空洞；底部却仍写 `点击:调整 · 横滑:行 · ←:返回`，这两行都是只读，点击/横滑不会调整任何值——**提示文案与交互事实不符**。画面没有告诉用户“配对码在哪里输入、下一步做什么、码是否过期/可刷新”。发布前这是最需要产品化的一屏。

### 3.8 ABOUT（14）——品牌时刻，但字偏小、漏了 AGENTS

- 顶部 `关于` + 右上 `TOKEN DIAL v2.6.0`；第一张卡（y≈110..196）左竖条 + 两行标语 `额度在这里，`（骨白）`凭证留在主机。`（灰）——这是全产品最好的价值声明，适合做发布页引语。
- 第二张卡（y≈207..437）标题 `点击 · 滑动 · 长按` 22px，下面 4 行 `MAIN / DETAIL / HUB / SUBPAGE` 小胶囊 + 操作说明，行高约 48，分隔 hairline。问题：
  - 没有 **AGENTS** 一行——但 AGENTS 是 v2.x 核心卖点（AI 会话控制），手势说明漏掉 AI 胶囊入口，和 MAIN 上 AI 胶囊难发现是同一个问题。
  - 行内操作文字 14–16px，`下划: 指令舱 · 长按: 详情` 等灰字对比偏弱；12px 的英文 pill（MAIN/DETAIL/HUB/SUBPAGE）在中文界面里略突兀，但作为版式锚点可接受。
  - 底部居中 `← / 点击: 返回` 12px 灰字，y≈454，接近屏幕下缘和圆角安全区（480 屏圆角 60，中心区域安全但视觉上贴底）；页面整体密实，缺少 4–6px 的底部留白。

### 3.9 NIGHT DIAL 待机（16–20 + ref_v26_*）

**FULL LIVE（20）**：黑色底上约 200px 直径的细骨白环，中心 5H 小标签 + 60px 级时钟 `17:12` + 28px `90%`，环右下端点 3px 级 SIGNAL 绿点+深灰轨道；上方左右分列 `OPENCODE · 5H` 与 `● LIVE`；下方 `WK 96% · 30D 42%` 与 `RESET 21:01` 两行等宽字。这是非常好看的“桌面仪表待机”，留白、对齐、信息层级都成立。
- 小问题：顶行左右文字分别在 x≈104 与右缘≈382，并非 56/440 安全边距对齐，与 MAIN 版心不一致（但作为居中构图可接受）；`RESET 21:01` 全英文，与中文主界面的“重置”不统一；`WK/30D` 的 `%` 比数字略小，基线对齐良好。
- **DND 图标过小**：夜间 LIVE（`ref_v26_standby_live_lite_night.png` / `full_night`）在 `LIVE` 左侧 x≈306..320、y≈86..98 放了一个约 14×12px 的 ASH 色扬声器斜线图标；2× 放大才看清是“静音”。它没有文字，也不在中心视线区，夜间 15–20% 亮度下几乎不可辨。建议放大到 16×16、在 FULL 中补 `DND 22–08` 或 `静音` 文字，颜色至少 ASH（当前已是 ASH，可提升到 BONE）。注意 `verify_boot_standby_device.py` 的 `dnd_ink` 探针覆盖 (300..336, 80..108)，放大时应留在该盒内或同步探针。
- **LITE**（`16` STALE + `ref lite_day/night`）：只保留顶行、环、时钟、百分比，极度克制；顶部 provider 与 `● LIVE` 是对称的，留黑占 60% 画面，符合 AOD 省电与防烧屏理念。STALE LITE 的虚线圈 + `~89%` 也同样成立；但 LITE STALE 时 `STALE` 无时间年龄（FULL 有 `STALE 1m`），信息略少但可接受。
- **FULL STALE（17/18）**：虚线圈 + `~` + 灰化 `WK ~96% · 30D ~42%` + `STALE` / `STALE 1m`，是本次审计中“数据诚实性”做得最好的一处；没有把旧值伪装成实时。
- **SLEEP（19）**：纯黑 749B，无残影/无烧屏风险；正确。
- **待机可发现性**：从 MAIN 进入 NIGHT DIAL 手动预览需 `下滑→指令舱→系统→电源模式 +`，普通用户几乎不可能发现；系统设置里 `电源模式 常亮` 的枚举切换其实可循环到 AOD/DIM/SLEEP，但只有点按选中后才生效，没有说明“+ 即进入预览”。建议在 SYSTEM 选中电源模式时，把底部提示改成 `点击:调整 · 选中即预览待机`（或点击行后给 0.5s 提示），并在 ABOUT 速查中加入 `电源模式 → 待机` 一行。

### 3.10 跨屏一致性总结

- **颜色**：token 与实现基本一致（AV_COL_SIGNAL #C7FF3A、ASH #8A8F98、DIM_BONE #84837D、SURFACE_TOP #171B20、CONTROL_TOP #22272E、HAIRLINE alpha≈0.2）。`STALE` 统一走琥珀（CAUTION）点/字、非 LIVE 绿，很稳。只有 STOP 误用 SIGNAL。
- **圆角**：卡片 12px、胶囊全圆角、按钮 8px、小胶囊 7px，系统化良好。
- **字体**：Display bold（Rajdhani 类似）+ Mono（JetBrains 类似）用于拉丁/数字，CJK 用 Noto Sans SC 子集；主字号阶梯 104 → 60（待机）→ 32–36 → 22–28 → 16–18 → 12–14。问题集中在 **12px 档被大量用于关键副信息**（OBS、会话副行、卡片标签、OBS、提示），以及中文界面中大量全大写英文眉题（BURN/ETA/RESET/OFFICIAL/HOLD AI）。
- **按钮/状态混淆**：描边胶囊同时用于选中态（tab、磁贴、行）、可点按钮（← 返回、STOP）和纯状态（MAIN `巡航`、PULSE 选中卡、MAG 胶囊）；建议状态一律用“填充或更矮的 chip”，描边留给可点/选中。
- **数据诚实性**：LIVE/STALE/DEMO/NOT LIVE/SAMPLE/OFFICIAL 的标注体系完整、颜色正确；仅 SYSTEM 关于行 v1.0 与 ABOUT v2.6.0 冲突是明显破绽。
- **密度节奏**：MAIN/HUB 留白舒适；PULSE/LEDGER/LOG 底部过度压紧；HAPTICS/PAIR 过空；FOCUS/ABOUT 合适。三档节奏并存削弱了整体的“仪器感”。

---

## 4. v2.7 优先设计打磨建议（8 条，高影响、低风险；均标注 QA/像素断言影响）

> 全局提醒：所有文案新增汉字都要先在 `av_ui_cjk_strings.txt` 登记并重建 CJK 字体子集；涉及布局常量/探针区域的改动应同步 `verify_ui_assets.py`、`qa_v09/v10/v20` 和 `polish-v2.x` 目标图。

### P1 · MAIN lens 指示器：从 4px 小点升级为“可读的三段指示”
- 位置：`av_main_screen.c`，y=133 行；现为 3 点（激活段宽 ~7px × 5px，未激活 r=2px，pitch 8）。
- 建议：保持 3 个分离 run 且每个宽度 ≤9px、位于 y=129..137、x≈226..254（适配 `qa_v09.lens_dots_probe` 扫描窗 x 215..265 / y 128..138 / run 宽 2..9）；将激活段做成 **9×5px 全圆角胶囊**（#C7FF3A + 2px soft glow），未激活点做成 **4×4px**（#8A8F98，alpha 180），间距保证 ≥2px。横滑切 lens 时加 160ms 水平滑动过渡（现已有跟随跟手位移动画，保留即可）。同时在 `OPENCODE · 5H` 中让 `5H` 使用 BONE、`OPENCODE` 用 ASH，并保留小点。
- 好处：不改版式即可把“可横滑”的线索提升约 2 倍可见度；顺带强化当前 lens 名称。
- QA 影响：**直接触碰** `qa_v09.lens_dots_probe` 的 run 宽度/间距假设、`qa_v10/qa_v20/qa_v21` 的 `active_class`/`active_index` 断言；若超过 9px 宽或移动 y 需同步探针。建议先在 host render 核对 run 列表输出。

### P2 · MAIN 状态栈：去掉“预计 —”的空占位感，状态 chip 去按钮化
- `预计 —` → 当 pace 不可靠时显示 `预计 累积中` 或 `预计 · 样本不足`（新字形需加白名单；或退而求其次用 `ETA --` + 上方小字 `LIVE` 语义），可靠时显示 `预计 1h18m` 并与 PULSE 的 BURN 耗尽预计明确区分（建议 MAIN 写 `预计 2h 后耗尽`，BURN 卡写 `燃烧率`）。文案要统一 `ETA`/`预计` 二选一，中文界面优先中文。
- `巡航` 状态胶囊（y≈286..322，36px 高，描边）改为 **30px 高填充 chip**（surface gradient + 1px hairline，无亮描边，居中 y 调整到 292..322；或保持外框 36px 仅换填充材质），把荧光描边留给可交互/选中元素。同时给它加状态语义色点（cruise=ASH/绿小点，warn=CAUTION 等）。
- 好处：消除“坏了/不能点”的错觉，释放视觉层级给 hero 与弧。
- QA 影响：中。`qa_v10/v20` 主要检查 hero、ring、topbar、AI pill，不直接读 ETA 文案；但 `verify_ui_assets` 的 `MS_CHIP_Y/MS_CHIP_H` 等常量和 polish 目标图需同步；`qa_v20` 的 `_topbar_color_counts` 只扫 topbar，不受影响。

### P3 · AI 胶囊放大一档并固定视觉锚点（AGENTS 发现性）
- 现为 36×22 @ (32,436)，12px mono；热区 [26,92)×[430,468)。
- 建议在**不改热区**的前提下，把视觉胶囊扩大到 **48×24 @ (34,432)**（x 34..82，y 432..456，仍完全在热区与 qa_v20 的 accent 统计框 (24,432)-(94,464) 内），文字 13px mono `AI`，running 时在右侧加 1 个 3px 绿点/或 `AI · 2` 计数（如空间允许）、边框用 accent 1.5px；非 running 时保持 1px 灰描边 + 无点（现状保留）。同时把左边缘从 32 挪到 32→34 仍小于版心 56，如需对齐版心可把胶囊 x 调为 56..104——但后者会超出当前 76 右界的热区，**必须同步** `qa_v10.AI_PILL_HIT_RECT`、`TAP_AI=(50,448)`、`qa_v20` 的 (24,432)-(94,464) 统计框；如不想动 QA，选 48×24 @ (34,432) 最安全。
- 好处：点击目标视觉上从 792px² 增到 1152px²，更符合“AI 是 v2.x 核心入口”的定位；与 AGENTS 页、ABOUT 速查（补 AGENTS 行）形成呼应。
- QA 影响：低–中。维持在热区内则 `qa_v10/qa_v20` 通过；`qa_v10` 的 `AI_PILL_HIT_RECT=(26,430,77,468)` 对 48 宽胶囊（34..82）会截掉 x 77..82 的 5px，但 `ai_pill_ink` 阈值 80 与 `accent_px≥30` 仍应通过（建议 host 验证）；若移动热区则 3 处探针需同步。

### P4 · DETAIL PULSE / LOG：页脚“松绑”+ 中文化统一
- 页脚：`source_obs` 行从 y=411..429 上移 4px 至 **y=407..425**（cy=416），把 `OBS 16:06:36` 合并进来源胶囊文本或缩小到 13px 并与右缘对齐；返回胶囊保持 y=430..458，使两排从 1px 间隙变为 ≥5px。或反向把返回胶囊下移 2px 至 y=432..460（当前命中区 430..460 仍覆盖）。`PULSE_REGIONS["source_obs"]=(30,400,450,430)` 仍然包含新位置，`all_region_ok` 不受影响。
- 文案统一（zh）：`BURN · 燃烧率` → `燃烧率`（或保留 BURN 但统一成 `BURN 燃烧率` 无间隔点）；`ETA · 用尽` → `耗尽预计`；卡片头 `MASTER/WEEKLY` → `5H 主窗口/WK 周窗口` 或统一英文；`RESET` → `重置`；`OFFICIAL · 官方 · 7s` → `官方 · 7s`（去掉重复意译）。统一 `ETA —` 的占位为 `累积中`。需要加白名单汉字。
- LOG 页隐私条底边 430 与返回胶囊顶边 430 零间隙：把隐私条 y 从 394 上移到 **390..426**（h=36），与返回胶囊之间留 4px，`DT_LOG_PRIVACY_Y` 同步；`DT_LOG_SUMMARY_Y=380` 与隐私条间距仍够（摘要行约 12px 高，结束在 392→若上移需微调 summary y 到 377）。QA 影响：中，`verify_ui_assets` 的 `DT_LOG_PRIVACY_Y/DT_HINT_Y` 与 polish 目标图、`qa_v10` 的 `pulse regions`（只涉及 PULSE）需同步；换文案需要更新目标图和字形白名单。

### P5 · PAIR / HAPTICS 稀疏页：补上下文与准确提示
- **PAIR**：
  - 底部提示改为 `在 mosaico.ai 输入配对码 · ← 返回`（或英文 `PAIR AT MOSAICO.AI · ← BACK`，按 lang 切换），不再显示“点击:调整 · 横滑:行”，因为本页两行全是只读。
  - 在 `状态 等待配对` 行右侧或下方加一行 13–14px 说明：`打开 mosaico.ai → 配对 → 输入上方 6 位码`；如空间不够，可在第二行卡内用两行文字（上行“状态 等待配对”，下行小字提示）。也可把第一行 `配对码 123 456` 做成“点击复制/长按刷新码”——若产品未实现则不要暗示可点。
  - 可把两个 98px 大卡保持位置，只在卡片内部增加辅助说明，避免改动行几何（`HS_SUB_Y0_2=169 / ROW_H2=98 / GAP2=18`）。
- **HAPTICS**：在两张卡底部各加一行 13px ASH 微文案（如 `触觉反馈：全局开关`、`强度：轻 / 标准 / 强`），或第三张只读卡 `试振预览`（点击触发一次 preview，需要注意固件已有 `HAPTICS_PAGE` 预览脉冲，正好可复用）。若不改高度，同样仅在卡内加说明即可把 110px 空洞的“未完成感”降一半；同时能解释强度档位差异。
- 好处：两屏从“空 + 误导”变成“知道下一步”；PAIR 对发布可信度很关键。
- QA 影响：中–高。`verify_ui_assets` 断言了 `HS_SUB_Y0_2/ROW_H2/GAP2` 及 2-row 几何、子页行命中区域；加行/改高度会触碰 `qa_v09` 子页 probe 与 polish 目标图。仅改底部提示/卡内文案并沿用现有 2-row 几何只影响文案白名单与目标图；底部提示位于 `HS_HINT_Y=442` 区域，qa 只查 ink。

### P6 · AGENTS：STOP 改危险色 + 中文提示 + 副行可读性
- STOP：把描边/方块/文字从 SIGNAL 改为 **AV_COL_OVER #FF2E4C**（或 CAUTION #FFC400 作为次级危险），填充仍保持暗底；rect 不变 (356,424,453,455)。`qa_v10.agents_screen_probe` 只看 stop 区域 threshold 80 的墨量（≥25），红/黄亮度足够通过 `stop_present`；`qa_v10` 的 `AGENTS_SELECTED_ACCENT_MIN` 只针对选中行卡片，不受影响。最好再加 0.6s 长按确认或双段确认（行为变更，需更新 AGENTS QA 的 stop 触发流程与用户操作说明）。 
- 底部提示：`TAP: SELECT · HOLD AI -> S1` → 中文 `点击选择 · 长按 AI 键切到 S1`（14px，限制在 `AGENTS_HINT_RECT=(28,440,330,459)` 内，约 19 字 × 14 ≈ 266px 可放下；需加入白名单字形）。英文模式保留原句。
- 副行 `S1 · OPENCODE · 5 SUB · UPD 08:05`：12px→**13px**、颜色从 DIM_BONE→ASH（或 WEEK_DIM #7E848E→#8A8F98），字距从宽距略减，保持 24 字左右可放入；右侧 `IDLE` 12→13px。
- 兜底标题 `SESSION 2/3`：host 侧在缺少标题时返回 `未命名会话 2`（中文）或 `OPENCODE 2`，比“SESSION 2”更像会话。
- QA 影响：低（STOP 颜色、提示文案）–中（长按确认或字号变化影响 `agents_screen_probe` 行墨/选中阈值与目标图）；`verify_ui_assets` 无需改几何除非改卡片高。

### P7 · 全站小字下限与次级文本对比
- 把 **12px 档的说明性文本**提升到 13px（mono）/14px（CJK）：重点包括 `OBS`、AGENTS 副行、`LEDGER` 卡片标签（窗口/剩余/已用/重置）、`PULSE` 的 MASTER/LEFT、HUB/子页底部提示 13→14px CJK（保持基线 y≥442 且墨量不超 458，`HS_HINT_Y=442` 常量不动，字高 14 行高 18 仍收在 442..460 安全线内）。
- 小字颜色：`DIM_BONE #84837D` 仅用于装饰/禁用；可读的小字统一 ASH #8A8F98（on #171B20 约 5.1:1，on #000 6.5:1）；`WEEK_DIM #7E848E` 用于已用比例数字。避免把 12px 字降到 alpha<200。
- LEDGER 三卡在 166px 高内塞 6 行偏碎：可把 `剩余 97%` 与 `已用 3%` 合并为同一行（左“剩余 97%”右“已用 3%”），腾出的 14–16px 留给“重置”与时间，既减少 12px 标签数量又统一 `WK 周窗口` 叫法（`5H 窗口 / WK 周窗口 / 30D 窗口` 或全用 `5H / WK / 30D`）。几何改动需同步 `verify_ui_assets` 的 `DT_LEDGER_*` / 目标渲染图。
- 好处：真实 480 面板 1:1 像素下，小字的“点阵感”和读数疲劳会明显改善；不改变任何主布局。QA 影响：中，主要触碰像素墨量/目标图与排版常量（字号数组/行高），纯颜色改动对 threshold 80 的探针是单向利好（墨量增加），不会误报。

### P8 · 诚实性与待机细节：SYSTEM 版本号、关于行可点暗示、NIGHT DIAL DND 图标
- SYSTEM `关于` 行右侧值：`TOKEN DIAL v1.0` → **`TOKEN DIAL v2.6.0`**（或 `版本 2.6.0`，直接取运行时版本串，避免下次再漂移）。同时在行尾加 `›` 或选中时把值染成 accent，表明它会打开 ABOUT；ABOUT 右上同样显示 `TOKEN DIAL v2.6.0`，两处同源。
- ABOUT 手势速查补一行 `AI` 胶囊入口说明（`MAIN · 左下 AI：Agent 会话`），并压缩 4 行行高 48→44 以腾出空间（或把标签列 `MAIN/DETAIL/HUB/SUB` 扩为 5 行：MAIN/DETAIL/HUB/SUBPAGE/AI），底边距从 y≈454 提到 ≥448；同时把 `HOLD AI`、`横滑:选择` 这类含混提示写清楚。
- NIGHT DIAL：DND 图标从 ~14×12 放大到 **16×16**，位置仍留在 `dnd_ink` 探针框 (300..336, 80..108) 内（例如 x=302..318, y=84..100），颜色由 ASH 提到 BONE 或保持 ASH 但加 1px 描边；FULL 界面在 `LIVE` 下方或 `WK` 行右侧增加 `免打扰 22–08` 小字（13px ASH）；LITE 只保留图标。待机中的 `RESET 21:01` 中文模式改为 `重置 21:01` 以与 MAIN 一致（需加字形；待机重绘开销极低）。
- 在 SYSTEM 电源模式行选中时，底部提示改为 `点击:切换 · 选中即预览待机`（或点击 `+` 前给一次短提示），把隐藏的 NIGHT DIAL 预览能力暴露出来。
- QA 影响：低–中。`verify_boot_standby_device.py` 的 `dnd_ink(rgb, 300, 80, 336, 108)`、`standby_live_lite_night` 阈值依赖图标落入该盒；图标放大后墨量增加是单向安全，但若移到盒外需更新探针。`verify_ui_assets` 若断言 `TOKEN DIAL v1.0` 字样或 `av_ui_state.c` 关于行值需要同步；ABOUT 行数变化触碰速查卡布局常量与目标图；SYSTEM 版本号只改文案渲染，qa_v09 子页像素 probe 不查具体字符串。

**（备选）P9 · 待机自动进入的“唤醒一致性”**：从 AUTO 待机唤醒回到 MAIN 时，现在第一次触摸被吞掉（符合设计），但用户看到黑屏/待机→Main 需要一次额外点击；可在 LITE/FULL 画面右下或底部加极淡的 12px 提示 `轻触唤醒`（仅在 AUTO 待机、不与 STALE 同时显示），减少“点一下没反应”的困惑。属于产品取舍，不作为前 8 必做项。

---

## 5. mosaico.ai 发布页截图候选（4–6 张）

> 所有候选均为真实 480×480 真机原始 PNG；发布时建议保留原始像素并注明“480×480 AMOLED 真机截图”，可配黑色圆角表壳/圆角裁切。**不要使用 `05_detail_ledger.png`、`06_detail_log.png` 作为真实数据展示**（已标 NOT LIVE 示例）；`15_sub_pair.png` 当前为演示配对码 123 456，产品化前不建议上线。

1. **`01_main_live_5h.png` — Hero 主视觉（首屏必选）**
   - 卖点：一眼看懂“还剩 98%”的跑道表盘、重置倒计时、周余量分段条、LIVE 呼吸点；最能代表产品识别度。
   - 后期：无裁切；可叠加 2–3 个极细引线标注（`剩余额度 98%` / `重置倒计时` / `周余量`），或右侧配 120–160px 高的手机/网页 WebUI 面板截图对照（本地控制台）。
2. **`04_detail_pulse.png` — PULSE 细节页**
   - 卖点：5H/WK 双窗口卡 + 燃烧率/耗尽预计 + 官方来源与 7s 新鲜度，证明“不仅看剩余，还看速度和来源”。
   - 后期：整图直接用或放大热点区域标注 `燃烧率 75%/h`、`≈1h18m`、`官方来源 · 7s`；强调实时曲线/仪表感。文案注：截图时点的 BURN 数值为当时实时计算值。
3. **`08_hub.png` — COMMAND DECK 指令舱**
   - 卖点：6 个磁贴一屏展示显示/声音/触觉/专注/系统/配对，体现“一块 480×480 屏幕上的完整设备控制台”；2×3 网格非常上镜。
   - 后期：可做 6 宫格爆炸/标注（`亮度 · 触觉 · 免打扰 · 配对`），或与 `09_sub_display.png`、`12_sub_focus.png` 组三连屏。
4. **`20_standby_full_day_auto.png` + `ref_v26_standby_live_lite_night.png` — NIGHT DIAL 待机组合（桌面时钟/AOD 故事）**
   - 卖点：真·桌面仪表待机；FULL 显示实时时钟 17:12 + 90% + WK/30D + 重置时间，LITE 夜间（23:00）只保留时钟/余量并带 DND 静音图标，体现“放桌上不打扰、余光可读”。
   - 后期：两张并排（日/夜）。**注意截图不含背光亮度**：建议配真实机身摄影，或在图上注明夜间亮度 15–20% / 日间 20–30%；可将 `ref_v26_standby_auto_dim_stale.png`/`17_standby_full_stale.png` 作为“数据过期用虚线圈+~标注”的信任卖点小图（不适合当主视觉）。
5. **`07_agents.png` — AGENT DECK 会话页**
   - 卖点：设备端直接看 AI 编程会话（4 个 session、SUB 数、更新时间、STOP），是区别于普通配额表盘的差异化功能。
   - 后期：裁掉/弱化底部 STOP 当前绿色（建议等 v2.7 改红后再用）；给卡片区加 `4 个实时会话` 标注。标题里的中文会话名本身就是很好的本地化证据。
6. **`14_about.png` — 设计理念/隐私（“额度在这里，凭证留在主机。”）**
   - 卖点：一句有力的本地优先隐私宣言 + 手势速查，适合放在发布页“Privacy / Own your data”区块；也可作为社交卡片配文。
   - 后期：只取第一张标语卡（y≈105..200 区域）放大做引言排版，或整图配 `凭证只留在主机，不上传云端` 小注；若按 P8 补上 AGENTS 行后重新截图更佳。

（备选：`09_sub_display.png` 或 `12_sub_focus.png` 展示细腻的触控开关质感；`21_main_stale.png` 展示“旧数据不会伪装成实时”的诚实设计，适合工程博客而非营销首屏。）

---

## 6. 结束时设备状态与恢复验证

- 最终 ACTIVE MAIN（5H LIVE）截图：`shots/99_final_main.png`（最后一次 `final_check.py` 于 09:34:33Z 唤醒后归位并记录，88%→87% LIVE；因固件 60s 无触摸自动进入 NIGHT DIAL 待机属正常行为，若现在再抓屏可能看到待机画面）。
- 最终 `/api/prefs`（`final_restore.json` 的 `prefs_after`，与进入前 `prefs_before` 逐字段一致，dnd 全程保持 true）：
  `accent_name=SIGNAL, accent_theme=0, adaptive_chime=false, aod_enabled=false, brightness=100, default_lens=0, dnd=true, face_dnd=true, haptics_on=true, haptics_strength=1, lang=1, large_type=false, reduce_motion=false, show_30d=true, sound_on=false, sound_tone=1, sound_volume=35`
- 最终设备：`app_version=2.6.0, boot_id=14919280185361410216, crash_count=0, online=true, firmware_mode=normal`（`/api/device`）
- push_service：`running=true, pid=7060, managed_by_webui=false`；日志尾部 `09:34:15Z ... seq=1798796055 ... sent=ok`、`09:34:25Z ... seq=1798796065 ... sent=ok`；`.push_sequence.json = 1798796065`（高于当前时间且单调）；`supervisor.hold` 不存在。
- 说明：本次会话中 WebUI 在部分时刻出现瞬时 502/503（如 `/api/prefs`、`/api/screenshot`），Gateway 会话偶发 connection refused / `gateway_unavailable`，均通过等待/重试恢复；待机注入尝试中 `seq=1..4` 的包被设备以 `01` 拒绝（设备序列校验正常，未污染 push service 序列），未对设备做任何破坏性操作、未改生产源码/公开仓库。

## 7. 证据与脚本

- `shots/`：全部 480×480 原始 PNG（编号清单见 `design-audit-index.md`）；`shots/_debug/`：带下划线的过程/诊断截图（含 PULSE STALE 等）；`zoom/`：2× 放大审计裁切（footer、卡片、待机、DND 等）
- 脚本（均在本目录，不改公开仓库）：`nav.py`（官方手势/截图/RPC 包装）、`standby_capture.py`/`standby_capture2.py`/`standby_capture3.py`/`standby_lite_capture*.py`（待机采集尝试，含问题记录）、`final_check.py`（恢复并记录）、`make_zoom.py`
- 数据：`final_restore.json`、`standby_capture.json`、`standby_capture3.json`、`standby_lite_capture2.json`
- 参考旧证据（只读引用）：`token_dial/evidence/firmware/v2.6/device/` 的 v2.6 真机验证脚本与 4 张 `standby_live_*` LIVE 待机截图（已复制为 `ref_v26_*`）
