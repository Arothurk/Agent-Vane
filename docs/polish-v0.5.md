# Token Dial v0.5 · 设计目标、实机批判与审计（A9 · Design Targets & Audit v0.5）

> 日期：2026-12-22 · 角色：A9（Design Targets & Audit v0.5）· 方向：**Instrument Grade → Quiet Precision（精准收束）**
> 只写范围：`token_dial/design/polish-v0.5/**`、`token_dial/docs/polish-v0.5.md`；**未改**固件/工具/证据/其他文档，**未触碰设备**，未 git commit。
> 依据：`projects/token_dial/POLISH_V0.5.md`、`docs/polish-v0.4.md`、`design/polish-v0.4/render_targets_v04.py` 与 v0.4 目标图、`design/tokens.json`、`av_theme.h`、`av_ui_state.h`（含 `AV_UI_ABOUT = 4`）、`av_about_view.h`、`av_ui_cjk_strings.txt`（119 行，运行时读取校验）、v0.4 实机截图 `evidence/firmware/v0.4/final/` 与 `evidence/firmware/v0.4/verified/main_default_en.png`、v0.4 基线源码 `firmware/token_dial/components/app_game_runtime/`（`av_detail_screen.c` / `av_hub_screen.c` / `av_main_screen.c` / `av_power_view.c`）。
> **声明**：本文与目标图是 v0.5 的设计基准与离线审核，**不是 v0.5 实机验收**；最终以主代理整合、刷机后 `tools/qa_v05.py --device --host --tag final` 的设备截图为准。

---

## 0. 交付物清单

| 文件（均在 `design/polish-v0.5/`） | 说明 |
| --- | --- |
| `render_targets_v05.py` | 可重复渲染/审计/指标脚本：复用 `design/polish-v0.4/render_targets_v04.py` 的 SDF 覆盖图元、渐变/顶缘高光/柔光与 FreeType 1:1 AA（Noto Sans SC VF `wght=500`）；导入 v0.4 前设 `sys.dont_write_bytecode=True`（不在只读目录留 `__pycache__`）。只写 `design/polish-v0.5/`。 |
| `target_about_en_480.png` | **ABOUT（EN，新屏）**：顶栏 + `ABOUT` + `TOKEN DIAL v0.5.0` + 隐私卡（锁图标 + `QUOTA HERE. CREDENTIALS STAY HOME.`）+ 手势速查卡（MAIN / DETAIL / HUB / SUBPAGE 各 2 行）+ 底部 `TAP / SWIPE: BACK` |
| `target_about_zh_480.png` | **ABOUT（ZH，新屏）**：`关于` + `TOKEN DIAL v0.5.0` + 隐私卡（`额度在这里，凭证留在主机。`）+ 中文手势速查（全部来自 `av_ui_cjk_strings.txt` 字符/短语）+ `点击/滑动: 返回` |
| `target_transition_storyboard.png` | **转场 storyboard**（1600×806 拼图，3 帧 480×480）：Screen A（MAIN EN）→ tick 3（≈100 ms，50%）黑幕 α=75/255 下的 HUB → tick 6（≈200 ms）HUB 终帧；含 α 150→125→100→75→50→25→0 曲线与 `reduce_motion` 跳过说明 |
| `target_detail_polish_480.png` | **DETAIL · PULSE（EN）精修目标**：保留 v0.4 实机紧凑布局（tab strip y=72..104），hint y_top=442；卡片 240..324 / 334..418（h=84） |
| `target_detail_ledger_polish_480.png` | （附加）DETAIL · LEDGER（EN）精修：5H/WK 卡 146..230 / 240..324，估算/来源卡 334..424，hint y_top=442 |
| `target_detail_log_polish_480.png` | （附加）DETAIL · LOG（EN）精修：柱图区上移（base 320）、摘要 cy=365、隐私面板 378..420（锁图标 + 说明条卡）、hint y_top=442 |
| `target_hub_polish_480.png` | **HUB（EN）精修目标**：行 108..426（h=48 gap=6），hint y_top=442；选中行 2px signal + 左条 + 柔光；未选序号/标签/摘要改 ash（对比度修复） |
| `target_subpage_polish_480.png` | **SUBPAGE · DISPLAY（EN）精修**：行 132..410（h=62 gap=10），hint y_top=442 |
| `target_subpage_system_zh_polish_480.png` | （附加）SUBPAGE · SYSTEM（ZH）精修：`关于` 行值 `TOKEN DIAL v0.5`，行 132..410，hint y_top=442 |
| `target_main_polish_480.png` | **MAIN（EN，NORMAL 64%）精修**：顶栏 y=40、环/刻度/帽保持，章渐变+顶缘高光，hint y_top=442（ink 446..455） |
| `target_main_zh_polish_480.png` | （附加）MAIN（ZH，NORMAL 64%）精修：hint y_top=442（ink 443..457），周行 `周 … 41% · 周一 00:00` |
| `layout-audit.json` | 10 屏逐文本 ink bbox、字体/字号/颜色/对比度、容器内缩、hint 位置与内容间距、CJK 白名单、重叠/安全区/环带避让审计 |
| `current-vs-target.json` | v0.4 实机截图 vs v0.5 目标图指标（颜色数/非黑占比/亮度/边缘平滑/off-palette）+ 对比度对（v0.4 主题对 + v0.5 目标最低值） |
| `compare_v04_vs_v05_detail_hub.png` | （附加）DETAIL PULSE 与 HUB 的 **v0.4 实机 vs v0.5 目标**并排标注图（底边距/卡片位置/材质/对比度差异，1560×1240） |
| `docs/polish-v0.5.md` | 本文（逐屏批判、v0.5 规格、无障碍/性能、审计结果、偏差/风险） |

复现：在 `token_dial/` 下运行 `python design/polish-v0.5/render_targets_v05.py`（约数秒；无网络/无时间戳/无随机数；连续两次运行 14 个产物 SHA-256 完全一致；输出 10 张 480×480 目标图 + storyboard + 对比标注图 + 两份 JSON）。

---

## 1. 对 v0.4 实机截图的逐屏批判（`evidence/firmware/v0.4/`）

### 1.1 证据口径与注意事项

- 主证据：`evidence/firmware/v0.4/final/` 30 张 480×480 设备截图（QA final）+ `verified/main_default_en.png`（重启后复核的 EN / NORMAL / 64% / CRUISE / 倒计时运行）。
- **证据漂移**（`verified/README.md` 已记录）：`final/final_main_en.png` 与部分 `subpage_*_en.png` 实际是中文 / WARN80 画面；例如 `final/subpage_display_en.png` 画面为中文 `显示 / 亮度 / 大字模式 / 减弱动效 / 息屏显示`。因此本文以 `verified/main_default_en.png` 作为 EN 主屏基线，子页布局以 `subpage_system_zh.png` 与 `subpage_display_en.png`（实为 ZH）为准，不把它们当作 EN 文案验收。
- v0.4 实机是**真正落地的完整演示界面**（AA 矢量、EN/ZH、7 状态、3 tab、6 子页、大字/低电/AOD/SLEEP/DIM 均可演示），与 `docs/polish-v0.4.md` 的“目标图（大间距三段式）”并非逐像素一致——v0.4 实机选择了**更紧凑的仪表布局**（tab strip 直接位于顶栏下、卡片 412 宽、行高 48/62）。v0.5 的设计立场：**以实机布局为基线做精修，而不是推倒重排**。

### 1.2 定量证据（同一 `image_metrics` 口径，见 `current-vs-target.json`）

| v0.4 实机截图 | unique_colors | nonblack | luma_mean | smooth≤7 | strong≥32 | off_palette |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `verified/main_default_en.png` | 479 | 13.34% | 20.03 | 12.46% | 63.72% | 0.78% |
| `final/main_zh.png` | 481 | 13.63% | 20.32 | 11.91% | 64.84% | 0.76% |
| `final/main_large.png` | 469 | 14.55% | 21.76 | 11.59% | 65.71% | 0.82% |
| `final/main_lowbattery_4.png` | 561 | 15.60% | 20.41 | 15.36% | 60.68% | 1.60% |
| `final/detail_pulse.png` | 449 | 37.55% | 15.40 | 18.93% | 52.43% | 0.64% |
| `final/detail_ledger.png` | 407 | 52.35% | 17.59 | 18.86% | 49.45% | 0.55% |
| `final/detail_log.png` | 477 | 20.99% | 26.28 | 28.43% | 54.36% | 8.68% |
| `final/detail_log_zh.png` | 485 | 21.04% | 26.43 | 28.29% | 55.42% | 8.75% |
| `final/hub.png` | 330 | 54.78% | 17.05 | 22.38% | 52.43% | 1.15% |
| `final/hub_row2.png` | 333 | 54.78% | 17.29 | 22.74% | 52.27% | 0.82% |
| `final/subpage_system_zh.png` | 335 | 47.00% | 14.30 | 22.02% | 55.14% | 0.69% |
| `final/subpage_display_en.png`（实为 ZH） | 334 | 46.92% | 14.05 | 23.58% | 53.40% | 0.70% |
| `final/aod.png` | 144 | 2.02% | 2.14 | 12.48% | 50.63% | 0.26% |

**实机像素级位置实测**（阈值：任一通道 > 24/40/80，脚本离线只读测量）：

| 项目 | v0.4 实机测量 | 判定 |
| --- | --- | --- |
| 顶栏（所有屏） | title ink `[34,44,208,59]`（`TOKEN DIAL // 01` x=34，Mono 16 tr1）；DEMO ink `[404,45,445,57]`；圆点 (391,51) r4.5 | ✅ 在安全区，和 v0.5 目标 `[34,44,208,59]` 一致 |
| MAIN EN hint | ink `[137,451,344,460)`（`MS_HINT_Y=447`） | ⚠️ 底边距恰 20px，**ink 底 460**（v0.5 要求 ≤458），且比 ZH 低 1px |
| MAIN ZH hint | ink `[170,446,311,459)` | ✅ 底边距 21px，但同样未统一 y_top=442 |
| MAIN 大字 | 无 hint；周行 ink `[33,396,445,412)`；ETA 36 / 重置 32 / 周条 18×16 | ✅ 安全区与“隐藏 hint/副文”成立（左右余量 9/11px） |
| MAIN 低电 4% | 顶栏电池组 `[333,45,375,57]` + `4%`（over），DEMO 圆点 x=387..397（间距 12px）；低电 pill 外框 `[119,431,362,455]`，文字 ink `[134,438,347,448]` | ✅ 安全区、对比度（over/低电底 ≈5.3–5.7）成立；pill 底 455（距底 25px） |
| DETAIL 卡片（PULSE） | x=34..446；5H `y=232..312`、WK `y=322..402`（h=80，gap 10） | ✅ 卡片不越界；但底部到 hint 留白 56px，上紧下松 |
| DETAIL tab strip | `[34,72,446,104]`（h=32，R16），选中深色 pill + 2px signal 下划线 + 柔光 | ✅ 紧凑、清晰；v0.5 保留并升级材质 |
| DETAIL hint（PULSE/LEDGER/LOG EN & ZH） | `DT_HINT_Y=456` → ink `[133,458,348,470)` / ZH `[164,458,317,470)` | ❌ **底边距 10px**，越出 `[20,460]` 安全区 10px |
| LEDGER 卡片 | 5H `146..226`、WK `235..315`、估算/来源卡 `324..418`（x=34..446） | ✅ 内容完整；底 418 → hint 458 仅 40px 且 hint 越界 |
| LOG | 图区 x=48..432、base=330、top=156；7 柱 `[42,55,78,40,95,64,52]`（F=95 caution+斜纹）；摘要 cy=377（Display 22）；隐私句 ink `[106,398,376,407)`（Mono 12 ash，无锁图标/无面板） | ⚠️ 信息齐全、峰值可辨；隐私行仅为普通小字，缺少 v0.4 目标的“锁 + 面板”质感；off_palette 8.68% 来自斜纹×渐变（预期） |
| HUB 行 | 6 行 `y=114..162/168..216/222..270/276..324/330..378/384..432`（h=48 gap=6，x=28..452） | ✅ 选中行 2px 感知 + 左条 + 柔光；但底 432 → hint ink 460 仅 28px，hint 本身越界 |
| HUB hint | `HS_HINT_Y=456` → ink `[98,460,384,469)` | ❌ **底边距 11px**，越出安全区 9px |
| HUB 未选序号 | `AV_COL_WEEK_DIM #5F656E` on 未选卡渐变 `#14171A→#0F1114` | ❌ 对比度 **3.06–3.22:1**（12px 文本 < 4.5:1） |
| HUB 未选标签 | `AV_COL_DIM_BONE #84837D` on 未选卡渐变 | ⚠️ **4.73–4.97:1**，贴线通过（卡片顶部 4.73），明显弱于选中 bone 18:1 |
| SUBPAGE 行 | 4 行 `y=135..197/207..269/279..341/351..413`（h=62 gap=10，x=28..452）；选中行 signal 描边+左条；值右对齐 434 | ✅ 布局清晰；行底 413 → hint ink 457 仅 44px 且 hint 越界 |
| SUBPAGE hint | `HS_HINT_Y=456` → ink `[129,457,351,469)` | ❌ **底边距 11px**，越出安全区 9px |
| AOD | 环 R84 W8 300°（center 240,240；环像素 152..160 / 320..328）；4 个 R106.5 小点（bbox 132..135 等，整体 `132..348`）；`5H` Mono 12 tr2、数字 Bold 40 + `%` Bold 18；无顶栏/无 hint/无中文 | ✅ 极简、纯黑、2.02% 非黑；144 色（低色数来自 alpha 压暗，属预期） |
| SLEEP | `sleep.png`：1 色、0 非黑 | ✅ 纯黑 |
| 材质（DETAIL/HUB/SUBPAGE） | 卡渐变 `#14171A→#0F1114`，1px `DIVIDER #272B32` 描边，顶缘高光 white α14（≈5.5%）；选中行 `#1F2325→#15181B`、1.5px signal（呼吸 α 204..255）、左条 4×24/26、柔光 α 22..48 | ⚠️ 比 v0.4 目标（`#171B20→#0C0E11` + `#48505E` α55% 高光 + 2px 描边）更平：实机 330–481 色 / 平滑边 19–23%，目标 1362–2017 色 / 平滑边 42–51% |
| 转场/反馈 | v0.4 无屏间转场（瞬切）；tab 下划线有呼吸（14..42/255） | ❌ v0.5 需 6 tick 黑幕淡出（reduce_motion 跳过） |
| ABOUT | v0.4 无 ABOUT 屏；SYSTEM 第 4 行 `关于 TOKEN DIAL v0.4` 为只读行 | ❌ v0.5 新增 ABOUT（EN/ZH） |

### 1.3 逐屏批判

#### MAIN（`verified/main_default_en.png`、`main_zh.png`、`main_large.png`、`main_lowbattery_4.png`、`main_warn80_en.png`、`main_crit95_en.png`、`main_over_en.png`）

**已达到目标（应保留）**
- 300° 开环 + 刻度 + 信号帽 + 柔光（halo 22, α0.30）在实机清晰；`64` Bold 112 是唯一主峰，`%` 40 信号色、`OUT ≈ 23m`、`CRUISE` 描边章、`RESET 02:13:58 → 22:40`、周条 10 段（18×14，41%=4 整段+2px 残段）层级成立。
- 状态语义完整且**不靠颜色单通道**：`main_warn80_en.png`（20%、caution 弧+斜纹、caution 填充章 `EASE OFF`、副文 `Keep some in reserve.`）、`main_crit95_en.png`（critical 弧+斜纹+双刻度）、`main_over_en.png`（0% over 满环斜纹 + `OVER +4%` + over 填充章 `HOLD` + 周条压暗）。
- 中文主屏 `main_zh.png`：`剩余 / 预计 ≈ 23分 / 重置 / 周 / 周一` 混排正确，无 `->`/`~`，`·`/`≈`/矢量箭头正常；周行 ink `40..438` 在安全区内。
- 低电 `main_lowbattery_4.png`：顶栏电池 glyph + `4%`（over，`333..375`，与 DEMO 点间距 12px），底部低电 pill `[119,431,362,455]` 文字 ink `[134,438,347,448]`，替换 hint 且不遮周行（周行底 411 → pill 顶 431，间距 20px）。
- 大字 `main_large.png`：隐藏 hint 与副文；ETA 36 / 重置 32 / 周条 18×16；周行 ink `33..445` 仍满足左右 ≥9px。
- 颜色/亮度稳定：EN/ZH 非黑 13.3–13.6%，luma ≈20.0–20.3，没有因材质提亮而发灰。

**待精修（数据）**
1. **底部 hint 不一致（P1）**：EN ink `451..460`（底边距 20px，贴着边界），ZH ink `446..459`（21px）；两者 y_top 都是 447，但 Mono 12 与 CJK 13 的墨迹起点差 5px。v0.5 统一 `y_top=442`：EN `446..455`（`TAP: STATE · SWIPE: SOURCE` 无下伸部）或 `444..456`（含斜杠/下伸），ZH `443..457`，底边距 23–25px。
2. **材质仍偏平（P1）**：`CRUISE` 描边章为纯 `CARBON` 填充 + 2px signal 描边，无渐变/顶缘高光；与 DETAIL/HUB 的卡片语言不统一。v0.5 目标章为 `#191D22→#0D0F12` 渐变 + 2px signal + 顶缘高光 α0.5。
3. **AOD 小点/呼吸（P2）**：AOD 的 4 个 R106.5 方位点（α75）属可接受风格；`reduce_motion` 相关呼吸在实机未做 AOD 呼吸（静态，符合契约）。v0.5 可加极轻呼吸（reduce_motion 停），非必须。
4. **证据**：`main_warn80_en.png` 副文与章、`main_over_en.png` 的 `OVER +4%` 均比 v0.4 目标更紧凑，可保留；仅需在整合后 QA 确认 EN/ZH hint 新 y 位置。

#### DETAIL（`detail_pulse.png`、`detail_ledger.png`、`detail_log.png`、`detail_log_zh.png`）

**已达到目标**
- 顶栏 + 32px tab strip（PULSE / LEDGER / LOG）结构紧凑，选中深色 pill + signal 下划线 + 柔光可辨；tab 文字 Mono 14 tr1，选中 bone / 未选 ash。
- PULSE：`CLAUDE CODE` + `CRUISE` 章（y=114..144）、`LEFT` + `64%`（Bold 64 + 32）、`OUT ≈ 23m`（Display 28 右对齐 446）层级明确；5H/WK 卡片（x=34..446，h=80）含 tag/`WINDOW`/右对齐 `%`（Bold 32 + 20）/信号色进度条（6px 圆角）/`RESET 22:40`、`RESET MON 00:00`，卡内边距充足。
- LEDGER：`LEDGER` + `DEMO LEDGER`；5H/WK 窗口卡（剩余大数 28+20、已用条 36%/59%、`LEFT`、`USED 36%`、`RESET …`）与估算/来源卡（`TOKENS 1.28M`、`EST COST $4.20`、`SOURCE ● OFFICIAL · DEMO`）语义完整、样本值显式标注 DEMO/OFFICIAL，无真实数据误导。
- LOG：7 天柱图（x=48..432、base=330、柱宽 36/pitch 58）带 25/50/75/100 网格与 80% 虚线阈值；峰值 `95`（F）caution 渐变 + 45° 斜纹 + caution 数值/日标；其余柱 bone→ash 渐变；摘要 `RESETS 4 · WORST 95% · LOCAL`（Display 22）与隐私句 `DAILY AGGREGATES ONLY · NO PROMPTS` 存在；中文 `detail_log_zh.png` 标题/摘要/隐私句正确。

**待精修（数据）**
1. **hint 越界（P0）**：`DT_HINT_Y=456` → EN ink `458..470`、ZH `458..470`，底边距仅 10px，**违反 `[20,460]` 安全区 10px**。v0.5 目标：`y_top=442`，EN ink `444..456`，ZH（CJK 13）`443..457`。
2. **垂直节奏“上紧下松”（P1）**：PULSE 卡 232..312 / 322..402；hero 墨迹底 208 → 卡顶 232 仅 24px，而卡底 402 → hint 458 有 56px。v0.5 目标：卡 240..324 / 334..418（h=84，gap 10）→ hero 底 208 到卡顶 32px，卡底 418 到 hint ink 444 为 26px；LEDGER 卡 146..230 / 240..324 / 334..424（h=84/84/90），底到 hint 20px；LOG 图 base 330→320、摘要 377→365、隐私面板 378..420（h=42），底到 hint 24px。
3. **材质平（P1）**：卡渐变 `#14171A→#0F1114`、1px `DIVIDER` 描边、顶缘高光 white α14（5.5%）；实机 407–477 色、平滑边 18.9–28.4%。v0.5 目标：`#171B20→#0C0E11`、1px `TRACK #2A2E35`、顶缘高光 `#48505E` α55%；进度条改为裁剪在圆角内的 signal 渐变（`#D6FF62→#B4EC2A`）；目标 1983–3061 色、平滑边 42.1–45.9%。
4. **LOG 隐私行质感（P1）**：实机隐私句只是 y≈398..407 的 Mono 12 ash 文本（无锁图标、无面板）；v0.5 目标为 34..446 × 378..420 的 strip 卡（`#13161A→#0B0D10` + 1px track + 高光）+ 16×18 锁图标 + Mono 13 tr1 bone 文本（居中组），与 v0.4 目标语言一致，且给底部一个稳定的“收束块”。
5. **PULSE 重置行语义（P2）**：实机卡片底部只显示 `RESET 22:40`（目标时钟），v0.4 目标文档曾写 `RESET 02:14:08 → 22:40`；v0.5 目标保持实机简洁写法（`RESET 22:40` / `RESET MON 00:00`），不引入新字符串；主屏已有完整倒计时。
6. **样本值（P2，不强制）**：LEDGER 实机样本 `1.28M/$4.20`、LOG 样本 `[42,55,78,40,95,64,52]` 与 v0.4 目标文档示例不同；均为 DEMO 样本，v0.5 目标沿用实机样本以保持可对比性。
7. **LOG off_palette 8.68%（非缺陷）**：来自峰值柱 caution 渐变×void 45° 斜纹的混合像素；v0.5 目标 8.59%，同源，不视为脏色。

#### HUB（`hub.png`、`hub_row2.png`）

**已达到目标**
- `COMMAND DECK // SETTINGS` + 页码 `01 / 06`（Mono 12 tr1 ash，右 452）清晰；6 行一屏不滚动（x=28..452，h=48，gap=6）。
- 选中行：1.5px signal 描边 + 4×24 左条 + 柔光 + 更亮渐变（`#1F2325→#15181B`）+ 序号/标签/摘要提亮；选中态不只靠颜色；呼吸 60 tick（2.0s）三角波，stroke α204..255、bar α176..255、glow α22..48，`reduce_motion` 固定中点（p=15 → 230/216/35）。
- 摘要 `BRIGHT 60%` / `OFF` / `STANDARD` / `DND 22-08` / `EN` / `WAITING` 与 S1 状态一致；`hub_row2.png` 显示 row3 HAPTICS 选中且文字位置不位移。

**待精修（数据）**
1. **hint 越界（P0）**：`HS_HINT_Y=456` → ink `460..469`（底边距 11px，违反安全区 9px）；且最后一行底 432 → hint ink 460 间距 28px。v0.5 目标：行首 y=108 → 行 108..426（最后一行底 426），hint y_top=442 → ink `446..455`（底边距 25px，与末行间距 20px）。
2. **未选序号对比度不足（P0）**：`AV_COL_WEEK_DIM #5F656E` on 卡渐变 = **3.06–3.22:1**（12px 文本，<4.5:1）。v0.5 目标未选序号改 `ASH #8A8F98`（5.65:1+），仍明显弱于选中 `SIGNAL`（15+）。
3. **未选标签贴线（P1）**：`DIM_BONE #84837D` = 4.73–4.97:1；在选中渐变顶仅 4.17:1（若误用）。v0.5 目标未选标签改 `ASH`（5.65:1+），选中 `BONE`（15+），层级仍清楚（序号 ash < 标签 ash 22px < 选中 bone）。
4. **材质平（P1）**：未选卡 `#14171A→#0F1114` + 1px `DIVIDER`；选中 1.5px signal。v0.5 目标：未选 `#171B20→#0C0E11` + 1px `TRACK` + 顶缘高光 `#48505E` α55%；选中 `#1C2227→#0E1013` + 2px signal + 高光 α70% + 4×24 左条 + 柔光 α0.26；实机 330 色/平滑边 22.4% → 目标 1491 色/50.6%。
5. **行距节奏**：实机首行 114（标题基线 94 下 20px）；目标首行 108（标题墨迹底 94 下 14px），6 行末 426，与 hint 间距 20px，整屏上下更均衡。

#### SUBPAGE（`subpage_system_zh.png`、`subpage_display_en.png`（实为 ZH）、`subpage_pair_en.png` 等）

**已达到目标**
- 标题（EN Bold 28 / ZH CJK 32）+ 页码 `05 / 06` 右 452；4 行（x=28..452，h=62，gap=10，行 135..413）一屏；选中行 signal 描边 + 左条 + 柔光；标签 x=56，值右对齐 434，选中值 signal / 未选 ash。
- SYSTEM ZH：`语言 中文 / 演示电量 插电 / 电源模式 常亮 / 关于 TOKEN DIAL v0.4` 正确；`subpage_system_battery4.png` 显示 `4%`；DISPLAY 4 行 `亮度 60% / 大字模式 关 / 减弱动效 关 / 息屏显示 关`（ZH 截图）与 EN 源码标签一致。
- 配对页/声音/触觉/专注行数与摘要合理，无溢出。

**待精修（数据）**
1. **hint 越界（P0）**：`HS_HINT_Y=456` → ink `457..469`（底边距 11px，违反安全区 9px）。v0.5 目标：行 132..410（首行上移 3px），hint y_top=442 → EN ink `444..456`，ZH `443..457`；末行底 410 到 hint ink 444 为 34px。
2. **未选标签/值对比度（P1）**：未选标签 `DIM_BONE`（4.73–4.97:1）与未选值 `ASH`（5.65:1）；v0.5 目标未选标签改 `ASH`，选中 `BONE`；值选中 `SIGNAL`、未选 `ASH`；行底 410 更透气。
3. **材质（P1）**：同 HUB 卡片配方；实机 334–335 色/平滑边 22–23.6% → 目标 1362–1422 色/49.9–51.3%。
4. **ABOUT 入口（P0，v0.5 功能）**：v0.4 SYSTEM 第 4 行 `关于` 只读；v0.5 目标值显示 `TOKEN DIAL v0.5` 并 tap 进入 ABOUT 屏（`AV_UI_ABOUT`）。
5. **证据漂移（仅证据侧）**：`final/subpage_display_en.png` 实为中文画面；v0.5 QA 应每次用像素/DOM 探针确认语言/屏幕后再截图（A8 范围）。

#### AOD / DIM / SLEEP（`aod.png`、`sleep.png`、`after_aod_wake.png`、`after_sleep_wake.png`）

- **AOD 达标**：纯黑底，300° 细环 R84 W8（120°→420°，缺口 60°–120°），track α140、弧 bone α155、端帽 r3.2 signal α170、4 个 R106.5 方位点 r1.7 α95；`5H` Mono 12 tr2（ink y≈213..225）、数字 Bold 40 + `%` Bold 18 caution；无顶栏/刻度/ETA/重置/周条/hint/中文。非黑 2.02%、144 色（alpha 压暗，属预期）。`after_aod_wake.png` 唤醒被吞、停留原 SYSTEM 页。
- **SLEEP 达标**：纯黑 1 色 0 非黑；`after_sleep_wake.png` 唤醒行为正确。
- **DIM**：`PW_DIM_OVERLAY_ALPHA=165`（≈35% 残亮）未在 final 截图中强制捕获（可选 `dim.png`），代码路径与 v0.4 契约一致；v0.5 不改。
- v0.5 对 AOD 仅建议可选“极轻呼吸/柔光”（`reduce_motion` 停），不新增文字/元素，保持纯黑与 2% 级非黑占比。

#### 转场与 ABOUT（v0.4 缺失项）

- **转场**：v0.4 无屏间过渡（瞬切）。v0.5 目标：屏幕 / tab / 子页切换时新屏立即完整绘制，再叠全屏黑幕，α 由 150 线性淡出至 0，6 tick（30Hz 下 ≈200 ms；`α(k)=round(150×(1−k/6))`，k=0..6：150/125/100/75/50/25/0）；`reduce_motion=true` 跳过（0 tick 瞬切、不额外重绘）；静态截图取 k=6（α=0）终帧，因此不影响最终画面。Storyboard 中帧取 k=3（50%，α=75/255≈29% 黑），并画出 6 tick α 曲线。
- **ABOUT**：v0.4 不存在；v0.5 新增（见 §3.6）。

### 1.4 问题与优先级

| # | 优先级 | 维度 | v0.4 实机数据 | v0.5 目标 | 主要归属 |
| --- | --- | --- | --- | --- | --- |
| 1 | **P0** | 底部安全区 | DETAIL ink 458..470（底距 10px）、HUB 460..469（11px）、SUBPAGE 457..469（11px） | 统一 `y_top=442`：EN ink ≤456、ZH ink ≤457（≤458 上限），底距 ≥22px | A2 / A3 |
| 2 | **P0** | 对比度 | HUB 未选序号 `WEEK_DIM` 3.06–3.22:1（<4.5） | 未选序号改 `ASH`（5.65:1+）；未选标签改 `ASH` | A2 |
| 3 | **P0** | ABOUT 屏 | 无（SYSTEM 行只读） | 新增 `AV_UI_ABOUT`：EN/ZH 标题、版本 `TOKEN DIAL v0.5.0`、隐私句、4 组手势速查、返回 hint | A1 / A7 |
| 4 | **P0** | 转场反馈 | 瞬切，无反馈 | 6 tick 黑幕 α150→0；`reduce_motion` 跳过；终帧不变 | A1 |
| 5 | **P1** | 材质/质感 | 卡 `#14171A→#0F1114` + DIVIDER + 高光 α14；330–481 色 / 平滑边 19–24% | `#171B20→#0C0E11` + TRACK + `#48505E` α55%（选中 α70% + 2px signal）；1362–2017 色 / 平滑边 42–51% | A2 / A3 |
| 6 | **P1** | 垂直节奏 | PULSE 卡 232/322 h80（底 402 → hint 56px）；HUB 114..432；SUBPAGE 135..413 | PULSE 240/334 h84（底 418，距 hint 26px）；LEDGER 146/240/334（底 424，距 20px）；HUB 108..426；SUBPAGE 132..410；LOG 隐私面板 378..420 | A2 |
| 7 | **P1** | LOG 隐私面板 | 纯文本行（Mono 12 ash，无锁/无面板） | strip 卡 34..446×378..420 + 锁图标 + Mono 13 tr1 bone | A2 |
| 8 | **P1** | 主屏 hint 一致性 | EN 451..460（贴 460）、ZH 446..459；均 y_top=447 | 统一 y_top=442：EN 446..455、ZH 443..457 | A3 |
| 9 | **P2** | 图标/细节 | 主屏章无渐变；LOG 无锁；AOD 无呼吸 | 章渐变+高光；LOG 锁图标；AOD 可选呼吸（reduce_motion 停） | A2 / A3 |
| 10 | **P2** | 证据/QA | `subpage_display_en.png` 实为 ZH；`final_main_en.png` 漂移 | A8 像素/DOM 探针确认后再截图；不要求逐像素一致 | A8 / 主代理 |

**一句话诊断**：v0.4 实机已经把“完整演示闭环 + 紧凑仪表布局”做扎实了；v0.5 不需要换风格，而是**收束**：把底部 hint 拉回安全区、把对比度贴线项拉回 4.5:1 以上、用克制的渐变/高光/面板补上最后一点质感，并用 ABOUT + 6 tick 转场补齐“可解释/有反馈”的闭环。

---

## 2. v0.5 设计系统（Quiet Precision）

### 2.1 颜色与材质 token

基础色严格沿用 `av_theme.h` / `design/tokens.json`（`void #000000`、`carbon #14171A`、`card #0F1114`、`bone #F0EEE4`、`ash #8A8F98`、`track #2A2E35`、`signal #C7FF3A`、`caution #FFC400`、`critical #FF6A00`、`over #FF2E4C`、`sync #4DE8FF`、`divider #272B32`、`week_dim #5F656E`、`dim_bone #84837D`、`tick_*` 等）。**不新增主题常量**；v0.5 只把下列材质端点作为参数传给已有 `av_draw_round_rect_gradient_v / av_draw_round_rect_stroke / av_draw_line_aa / av_draw_circle_glow`：

| 材质用途 | top RGB / Hex | bottom RGB / Hex | 描边 / 顶缘高光 | 说明 |
| --- | --- | --- | --- | --- |
| 普通卡片 / 未选行（DETAIL / HUB / SUBPAGE / ABOUT） | `(23,27,32)` `#171B20` | `(12,14,17)` `#0C0E11` | 1px `TRACK #2A2E35`；顶缘 1px `#48505E` α0.55（内缩 `max(r+2,12)`） | 比 v0.4 实机 `#14171A→#0F1114` 略提亮顶缘、压暗底部，层次更清楚但不发灰 |
| 选中行（HUB / SUBPAGE） | `(28,34,39)` `#1C2227` | `(14,16,19)` `#0E1013` | 2px `SIGNAL`；顶缘高光 α0.70；左侧 4px signal 条（HUB 4×24、SUBPAGE 4×26，R2）+ 柔光 `r=2.5 halo=18 α0.26` | 保留实机“深色底 + 亮描边 + 左条”，描边 1.5→2px |
| 底部 strip 卡（LOG 隐私面板 / ABOUT 隐私卡可用普通卡） | `(19,22,26)` `#13161A` | `(11,13,16)` `#0B0D10` | 1px `TRACK`；高光 α0.55 | 视觉权重低于主卡 |
| Tab 容器（DETAIL） | `(20,23,27)` `#14171B` | `(12,14,17)` `#0C0E11` | R16，1px `TRACK` | x=34..446，y=72..104，h=32 |
| Tab 选中 pill | `(34,39,45)` `#22272D` | `(22,25,29)` `#16191D` | R13，1px `(62,69,79)` α190/255；下划线 2px `SIGNAL` + 柔光 `r=1.5 halo=14`（α 14..42 呼吸，静态目标取峰值 42/255） | 保留实机“深色 pill + 信号下划线”，不采用 v0.4 目标的整块亮 signal 胶囊（避免与 hero 抢主峰） |
| 描边章（CRUISE 等） | `(25,29,34)` `#191D22` | `(13,15,18)` `#0D0F12` | 2px `SIGNAL`；顶缘高光 α0.50 | 主屏章 h=36 R18 w=124；DETAIL 章 h=30 R15 |
| 进度条轨 / 填充 | 轨 `(35,39,46)` `#23272E`；填充 `#D6FF62→#B4EC2A` | — | R3 胶囊裁剪 | 填充改为 signal 渐变（实机为单色 `lighten`） |
| 隐私/说明条 | 同 strip 卡 | — | 锁图标 `ash`（16×18：锁身 13×10.5 R2.5 1.5px + 锁梁 R4 180° 1.5px） | LOG / ABOUT |

约束：**禁止**大面积发光、彩虹渐变、投影/模糊、整屏叠色（DIM 预览黑纱与 v0.5 6 tick 转场黑幕除外）；柔光仅用于主屏信号帽（halo 26）、选中行左条（halo 18）与 tab 下划线（halo 14）三个局部。

### 2.2 字体契约（只使用已烘焙字号）

| Face | 字体 | 烘焙字号（px） | v0.5 目标用法 |
| --- | --- | --- | --- |
| `AV_FACE_DISPLAY` | Rajdhani SemiBold | 18, 20, 22, 24, 26, 28, 30, 32, 36, 40, 48, 64 | 主屏 ETA 30 / 重置 24；LOG 摘要 22；ABOUT 手势分区键 18（MAIN/DETAIL/HUB/SUBPAGE）；SUBPAGE 英文标签 22；HUB 标签 22 |
| `AV_FACE_DISPLAY_BOLD` | Rajdhani Bold | 18, 20, 22, 24, 26, 28, 32, 36, 40, 48, 64, 88, 104, 112 | 主屏 hero 112 + `%` 40；ABOUT 标题 36；DETAIL 标题 28、hero 64 + `%` 32、卡片 `%` 32/28 + `%` 20、估算值 28；LOG 标题 28；HUB/SUBPAGE 标题 28；章 20/18 |
| `AV_FACE_MONO` | JetBrains Mono Medium | 12, 13, 14, 16, 18, 20 | 顶栏 16、provider 16、tab 14、hint 12、卡片标签/重置 12、卡片摘要/值 13、HUB 序号 12、SUBPAGE 值 18、ABOUT 版本 14、隐私句 14、手势提示 12、日志轴/值 13 |
| `AV_FACE_CJK` | Noto Sans SC Medium（VF `wght=500`） | 12, 13, 14, 16, 18, 20, 22, 24, 26, 28, 32, 36 | 主屏 `剩余` 14 / `预计` 18 / `分` 20 / `重置` 20 / `周` 14 / `周一` 14；DETAIL 提示 13；HUB 中文标签 22 / 摘要 13；SUBPAGE 标题 32 / 标签 20 / 值 18；ABOUT 标题 28 / 隐私句 18 / 手势提示 14 / 底部提示 13 |

- 字距：Mono 标签/顶栏 1，DETAIL tab 1，HUB/SUBPAGE 标题 0（英文标签 tr1），CJK 一般 0（`剩余` tr2、`周窗口` 等沿用实机）。
- 最小字号：全目标 **12px**（Mono）；中文目标最小 **13px**（CJK）；无 <12px 文本、无 emoji、无外链资源。
- 符号：`· ≈ → ●` 在 Mono/CJK 中为真字形；**Rajdhani Display/Bold 不含 `→ α ↑ ●`**（脚本已用字形测试确认），因此目标图中箭头/圆点一律用矢量胶囊/圆盘或由 Mono 承担；实现时同样不要把这些字符交给 `AV_FACE_DISPLAY*`。

### 2.3 布局与安全区

- 画布 480×480，1:1 物理像素，AMOLED 纯黑底。
- **硬安全区**：所有文本/箭头 ink 必须落在 `x∈[24,456]`、`y∈[20,460]`（即左/右 ≥24px、上/下 ≥20px）；`layout-audit.json` 逐条验证，**零例外**。
- **底部 hint 统一契约**：居中 `cx=240`，`y_top=442`：
  - EN：Mono 12 tr1 ash → 含斜杠/下伸部 ink `444..456`，纯大写（如 HUB）`446..455`；
  - ZH：CJK 13 tr0 ash → ink `443..457`（≤458 上限）；
  - 底边距 ≥22px；内容底与 hint ink 顶间距 ≥12px（本目标 20–34px）。
- **栅格**：
  - 顶栏：`TOKEN DIAL // 01` Mono 16 tr1 bone x=34，y_top=40（ink `[34,44,208,59]`）；`DEMO` Mono 16 tr1 sync 右 446（ink `[404,45,445,57]`）；圆点 r4.5 sync，圆心 (391.5,51)（距 DEMO 左 11.5px）。
  - DETAIL：tab strip `x=34..446, y=72..104`（R16）；卡片/内容 `x=34..446`（w=412）；内缩 18（内容 `52..428`）。
  - HUB / SUBPAGE / ABOUT：卡片 `x=28..452`（w=424）；标题左缘 x=28（HUB/SUBPAGE 标题 ink top=76；ZH 标题 CJK 32 ink top=70）；页码/右列右缘 446（SUBPAGE 页码右 452 与实机一致，ink 右 452≤456）。
  - 主屏：环中心 (240,212) R146 W16 300°（120°→420°），刻度 15°；hero ink top=145；章 y=273..309；重置 cy=362；周行 cy=404；hint y_top=442。
- 不重叠：任意文本/箭头 ink bbox 两两不相交；主屏文本与环带（R138..154 的 300° 扇区）重叠像素 = 0。

### 2.4 动效时序（v0.5 新增/保留）

| 动效 | 规格 | reduce_motion |
| --- | --- | --- |
| **屏/tab/子页转场黑幕**（新） | 新屏先完整绘制；全屏黑幕 α 从 150 线性→0，6 tick（30Hz ≈200 ms；`α(k)=round(150×(1−k/6))` = 150,125,100,75,50,25,0）；只叠黑矩形（不做模糊/位移/缩放） | 跳过：0 tick 瞬切，不叠黑幕、不额外重绘 |
| Tab 选中下划线柔光（保留） | 60 tick（2s）三角波，α 14..42/255（目标静态取峰值 42） | 固定中点（≈28/255） |
| HUB/SUBPAGE 选中行呼吸（保留实机） | 60 tick（2.0s）三角波：描边 α 204..255、左条 α 176..255、柔光 α 22..48（`hs_breath_alphas`） | 固定中点 p=15：描边 230、左条 216、柔光 35 |
| 主屏弧长过渡（保留 v0.3/v0.4） | 260 ms / 8 ticks cubic ease-out；端帽跟随 | 直达终值 |
| 主屏信号帽呼吸（保留实机） | 柔光 α 62±≤15%，周期由现有实现决定 | 静止 |
| AOD 呼吸（可选，P2） | 仅柔光 α 微幅（≤±10%），≤1 fps 级；不改变环/文字几何 | 静止 |
| 转场与静态截图 | 截图/静态帧取 k=6（α=0）终帧，终帧像素不受转场影响 | — |

### 2.5 文案表（EN / ZH；中文只来自 `av_ui_cjk_strings.txt`）

| 场景 | EN | ZH | 备注 |
| --- | --- | --- | --- |
| 顶栏 | `TOKEN DIAL // 01` / `● DEMO` | 同左 | 品牌保留英文 |
| ABOUT 标题 | `ABOUT` | `关于` | EN Bold 36 / ZH CJK 28 |
| ABOUT 版本 | `TOKEN DIAL v0.5.0` | 同左 | Mono 14 tr1 ash，标题行右对齐 446 |
| ABOUT 隐私句 | `QUOTA HERE. CREDENTIALS STAY HOME.` | `额度在这里，凭证留在主机。` | EN Mono 14 tr1 bone / ZH CJK 18 bone；锁图标 + 卡片 |
| ABOUT 手势卡头 | `GESTURES` / `TAP · SWIPE · HOLD` | `提示` / `点击 · 滑动 · 长按` | `提示`=提示音/提示词子串；`滑动`=上下滑动选行子串 |
| ABOUT 分区键 | `MAIN` `DETAIL` `HUB` `SUBPAGE` | 同左 | Display 18 tr1 bone；结构键保留英文 |
| ABOUT · MAIN | `TAP: STATE · SWIPE: SOURCE` / `UP/HOLD: DETAIL · DOWN: HUB` | `点击状态 · 横滑来源` / `长按/上滑: 详情 · 下滑: 指令舱` | 长按/上滑进详情，下滑进指令舱 |
| ABOUT · DETAIL | `TAP/SWIPE: TAB` / `DOWN/HOLD: BACK` | `点击/横滑: 标签` / `下滑/长按: 返回` | |
| ABOUT · HUB | `SWIPE: SELECT · TAP: OPEN` / `UP/DOWN/HOLD: BACK` | `横滑选择 · 点击打开` / `上滑/下滑/长按: 返回` | |
| ABOUT · SUBPAGE | `UP/DOWN: ROW · TAP/SWIPE: CHANGE` / `HOLD: BACK` | `上下滑动选行 · 点击调整` / `长按返回` | |
| ABOUT 底部提示 | `TAP / SWIPE: BACK` | `点击/滑动: 返回` | 点击/长按/上下滑均返回 SYSTEM row3；横滑忽略 |
| 主屏 hint | `TAP: STATE · SWIPE: SOURCE` | `点击状态 · 横滑来源` | y_top=442 |
| DETAIL hint | `TAP/SWIPE: TAB · DOWN: BACK` | `点击/横滑: 标签 · 下滑: 返回` | 实机英文为 `TAP/SWIPE: TAB · DOWN: BACK` |
| HUB hint | `SWIPE: SELECT · TAP: OPEN · UP: BACK` | `横滑选择 · 点击打开 · 上滑返回` | |
| SUBPAGE hint | `UP/DOWN: ROW · TAP/SWIPE: CHANGE · HOLD: BACK` | `上下滑动选行 · 点击调整 · 长按返回` | |
| SUBPAGE SYSTEM `关于` 行值 | `TOKEN DIAL v0.5` | 同左 | v0.5 起该行 tap 进入 ABOUT（不再只读） |
| LOG 隐私面板 | `DAILY AGGREGATES ONLY · NO PROMPTS` | `仅每日聚合 · 不存提示词`（S5 现有中文） | 锁图标 + strip 卡 |

> 中文校验（`layout-audit.json` `cjk_from_curated_set=true`）：`target_about_zh_480.png` 实际出现的非 ASCII 字符/连续汉字片段全部来自 `av_ui_cjk_strings.txt`（119 行，脚本运行时读取并校验字符 + 连续 Han 串）：`关于`、`额度在这里，凭证留在主机。`、`提示`、`点击 · 滑动 · 长按`、`点击状态 · 横滑来源`、`长按/上滑: 详情 · 下滑: 指令舱`、`点击/横滑: 标签`、`下滑/长按: 返回`、`横滑选择 · 点击打开`、`上滑/下滑/长按: 返回`、`上下滑动选行 · 点击调整`、`长按返回`、`点击/滑动: 返回`。连续 Han 片段：`上下滑动选行/上滑/下滑/关于/凭证留在主机/指令舱/提示/标签/横滑/横滑来源/横滑选择/滑动/点击/点击打开/点击状态/点击调整/详情/返回/长按/长按返回/额度在这里`，均为表中字符串的子串；未新增/修改字符表。

---

## 3. 目标屏精确规格

> 坐标均为 480×480 像素；`ink` 为 `[x0,y0,x1,y1)` 实际墨迹框（来自 `design/polish-v0.5/layout-audit.json`）。C 实现允许 ±2–4px 光学偏差；**硬约束**：安全区、无重叠/裁切、最小字号 ≥12、CJK 白名单/已烘焙字号、对比度 ≥4.5、hint 墨迹 ≤458、层级与状态语义。

### 3.1 公共组件

| 组件 | 规格 |
| --- | --- |
| 顶栏 | 同实机：`TOKEN DIAL // 01` Mono 16 tr1 bone x=34 y_top=40（ink `[34,44,208,59]`）；`DEMO` Mono 16 tr1 sync 右 446（ink `[404,45,445,57]`）；圆点 r4.5 sync 圆心 (391.5,51)（bbox `[387,46.5,396,55.5]`）。所有 480 目标屏（含 ABOUT）均使用；AOD 不画。 |
| 标题行（HUB / SUBPAGE） | HUB：`COMMAND DECK` Bold 28 bone x=28 ink top 76（ink `[29,76,210,94]`）；`//` Mono 12 tr1 ash x=222、`SETTINGS` x=244（中心 y≈85）；页码 `01 / 06` Mono 12 tr1 ash 右 452。SUBPAGE EN：`DISPLAY` Bold 28 x=28 ink top 76；页码 `01 / 06` 右 452。SUBPAGE ZH：`系统` CJK 32 x=28 ink top 70（`[30,70,91,102]`）；页码 `05 / 06` 右 452。 |
| DETAIL tab strip | 容器 `[34,72,446,104]`（w=412 h=32 R16），渐变 `#14171B→#0C0E11` + 1px `TRACK`；三段各 137.33 宽；选中 pill x+3/w−6、y+3/h−6（R13），渐变 `#22272D→#16191D` + 1px `(62,69,79)` α190；下划线 2px signal 位于 y=96.5，宽 `clamp(tw+4, 30, seg_w−24)`，柔光 (cx,97.5) r1.5 halo14（峰值 α42/255）；标签 Mono 14 tr1，选中 bone（ink `[82,83,125,93]` 等）、未选 ash。 |
| 卡片 | 圆角 12（HUB/SUBPAGE 行 10）；渐变 `#171B20→#0C0E11` + 1px `TRACK` 内描边 + 顶缘高光 `#48505E` α0.55（内缩 `max(r+2,12)`）。 |
| 选中行 | 渐变 `#1C2227→#0E1013` + 2px signal 描边 + 顶缘高光 α0.70 + 左侧 4px signal 条（HUB 4×24、SUBPAGE 4×26，R2，x=40..44）+ 柔光 (42, cy) r2.5 halo18 α0.26；未选行左侧 4×20 `TRACK` 条。文字位置不随选中位移。 |
| 描边章 | 渐变 `#191D22→#0D0F12` + 2px signal 描边 + 顶缘高光 α0.50；signal 字 Bold tr1。 |
| 底部 hint | 居中 cx=240，y_top=442；EN Mono 12 tr1 ash（ink 444..456 / 纯大写 446..455）；ZH CJK 13 tr0 ash（ink 443..457）。 |

### 3.2 DETAIL · PULSE（`target_detail_polish_480.png`，EN）

| 元素 | 文案 | 字体 / px / tr | 颜色 | 位置 / 对齐 | ink bbox |
| --- | --- | --- | --- | --- | --- |
| 顶栏 | 见 3.1 | Mono 16 tr1 | bone / sync | x=34 / 右 446，y_top=40 | `[34,44,208,59]` / `[404,45,445,57]` |
| Tab strip | PULSE 选中 | Mono 14 tr1 | bone / ash | `[34,72,446,104]` | PULSE `[82,83,125,93]`；LEDGER `[215,83,267,93]`；LOG `[365,83,390,93]` |
| Provider | `CLAUDE CODE` | Mono 16 tr1 | bone | x=34，中心 y=129 | `[35,123,153,135]` |
| 状态章 | `CRUISE` | Bold 18 tr1；h=30 R15，w=87 | 描边底渐变 + 2px signal + signal 字 | x=359..446，y=114..144 | 字 `[373,124,431,135]` |
| 余量标签 | `LEFT` | Mono 14 tr1 | ash | x=34，中心 y=152 | `[35,147,69,157]` |
| Hero 数字 | `64` | Bold 64 | bone | x=34，ink top 166，ink 底 208 | `[37,166,102,208]` |
| Hero `%` | `%` | Bold 32 | signal | x=34+69+4=107，底对齐 208 | `[108,188,130,208]` |
| ETA | `OUT ≈ 23m` | Display 28（`OUT ` ash + `≈ 23m` bone） | ash / bone | 右对齐 446，ink top 166（中心 y=175） | `[325,166,367,184]` / `[375,166,445,184]` |
| 5H 卡片 | `5H` + `WINDOW`；`64%`；进度条 64%；`RESET 22:40` | tag Bold 20 tr1；sub Mono 12 tr1；num Bold 32 + `%` Bold 20；bar 6px R3；reset Mono 12 tr1 | tag signal；sub ash；num bone；`%` signal；条 signal 渐变；RESET ash / 22:40 bone | 卡 `[34,240,446,324]`（h=84，R12）；tag x=52 中心 y=263；pct 右 428 底 274；条 `[52,286,428,292]`；reset cy=308 | tag `[52,256,74,269]`；sub `[82,258,129,267]`；`64` `[378,254,411,274]`；`%` `[414,261,427,274]`；RESET `[53,304,91,313]`；22:40 `[97,304,136,313]` |
| WK 卡片 | `WK` + `WINDOW`；`41%`；进度条 41%；`RESET MON 00:00` | 同上 | 同上 | 卡 `[34,334,446,418]`（h=84）；tag 中心 y=357；条 `[52,380,428,386]`；reset cy=402 | tag `[52,350,80,363]`；`41` `[384,348,409,368]`；reset 时钟 `[97,398,168,407]` |
| 提示 | `TAP/SWIPE: TAB · DOWN: BACK` | Mono 12 tr1 | ash | 居中 y_top=442 | `[132,444,347,456]` |

- 卡内文字距卡边 ≥10px 左右 / ≥6px 上下（审计通过）；卡底 418 → hint ink 顶 444 = **26px**；hero 底 208 → 卡顶 240 = 32px。
- 状态适配沿用实机：WARN/CRIT 用填充章 + 状态色；OVER hero 数字/`%` over；STALE/OFFLINE/UNPAIRED 沿用现有降级（不伪装 0%）；`reduce_motion` 只停动效，不改布局。

### 3.3 DETAIL · LEDGER（`target_detail_ledger_polish_480.png`，EN）

- 标题 `LEDGER` Bold 28 x=34 ink top 116（`[35,116,118,134]`）；右列 `DEMO LEDGER` Mono 12 tr1 ash 右 446（`[360,120,446,129]`）；tab 选中 LEDGER。
- 5H 卡 `[34,146,446,230]`（h=84）：`5H`/`WINDOW`、右列 `LEFT 64%`（num Bold 28 + `%` Bold 20，底 180）、`USED 36%`、`RESET 22:40`、已用条 36%（signal 渐变，`[52,192,428,198]`）。
- WK 卡 `[34,240,446,324]`（h=84）：`WK`/`WINDOW`、`LEFT 41%`、`USED 59%`、`RESET MON 00:00`、已用条 59%（`[52,286,428,292]`）。
- 估算/来源卡 `[34,334,446,424]`（h=90）：`TOKENS` / `1.28M`（Bold 28，右 428）、`EST COST` / `$4.20`、分隔线 y≈398、`SOURCE` / `● OFFICIAL · DEMO`（sync 圆点 r=3，cx≈296.5）。
- 提示 `TAP/SWIPE: TAB · DOWN: BACK` ink `[132,444,347,456]`；估算卡底 424 → hint ink 顶 444 = **20px**。
- 样本/DEMO 语义：保留 `DEMO LEDGER`、`OFFICIAL · DEMO`、`USED` 与剩余 `LEFT` 双标签，不声称真实 token/费用。

### 3.4 DETAIL · LOG（`target_detail_log_polish_480.png`，EN）

- 标题 `7-DAY PEAK USED %` Bold 28 x=34 ink top 116（`[34,116,257,134]`）；tab 选中 LOG。
- 柱图：绘图区 `x=48..432`，`base_y=320`，`top_y=152`（plot_h=168）；网格 25/50/75/100%（50% 用 `divider`，其余 `(29,33,39)`）；80% 虚线 caution α96（y≈186，4px on/5px off）；基线 2px `(54,60,68)`。
- 7 天柱：样本 `[42,55,78,40,95,64,52]`（M T W T F S S）；柱宽 36、pitch 58（中心 66/124/182/240/298/356/414）、圆角 R6；普通柱 bone→ash 渐变；峰值 F=95 caution 渐变 `#FFC400→(122,100,32)` + 45° void 斜纹（6px/2px）；数值标签 Mono 13 tr1 位于柱顶上方 6px（峰值 caution，其余 bone）；日标 Mono 13 tr1 中心 y=336（峰值 caution，其余 ash）；数值标签与柱体零相交（审计 `log_value_labels_clear_bars=true`）。
- 分隔线 y=350（x=48..432，divider）；摘要 cy=365：`RESETS 4 · WORST 95% · LOCAL` Display 22（`RESETS`/`WORST`/点 ash，`4`/`LOCAL` bone，`95%` caution），整体居中（ink x≈102..379）。
- 隐私面板：strip 卡 `[34,378,446,420]`（h=42，R10，`#13161A→#0B0D10` + 1px track + 高光）；锁图标 ash（组居中，锁身 13×10.5 R2.5 1.5px + 锁梁 R4 180° 1.5px）；`DAILY AGGREGATES ONLY · NO PROMPTS` Mono 13 tr1 bone（ink `[101,394,404,404]`）；图标与文字 gap 10。
- 提示 ink `[132,444,347,456]`；隐私面板底 420 → hint ink 顶 444 = **24px**。

### 3.5 HUB（`target_hub_polish_480.png`，EN）

| 元素 | 文案 | 字体 / px / tr | 颜色 | 位置 / 对齐 | ink bbox |
| --- | --- | --- | --- | --- | --- |
| 顶栏 | 见 3.1 | Mono 16 tr1 | bone / sync | 同 3.1 | `[34,44,208,59]` / `[404,45,445,57]` |
| 标题 | `COMMAND DECK` | Bold 28 | bone | x=28，ink top 76 | `[29,76,210,94]` |
| 子标题 | `//` + `SETTINGS` | Mono 12 tr1 | ash | `//` x=222（gap 12），`SETTINGS` x=244（gap 7），中心 y≈85 | `[222,79,237,91]` / `[244,80,307,89]` |
| 页码 | `01 / 06` | Mono 12 tr1 | ash | 右 452，中心 y≈85 | `[397,79,452,91]` |
| 行容器 | 6 行 | 424×48，gap 6（pitch 54），R10；首行 y=108 → 108/162/216/270/324/378，末行底 426 | 未选：卡渐变 + 1px track + 高光 α55%；选中（行 1）：`#1C2227→#0E1013` + 2px signal + 高光 α70% + 左条 4×24 + 柔光 α0.26 | x=28..452 | — |
| 行序号 | `01`…`06` | Mono 12 tr1 | 选中 signal；未选 **ash** | x=56，中心=行 cy | 行1 `[56,128,71,137]`；行6 `[56,398,71,407]` |
| 行标签 | `DISPLAY` / `SOUND` / `HAPTICS` / `FOCUS` / `SYSTEM` / `PAIR DEVICE` | Display Bold 22 tr1 | 选中 bone；未选 **ash**（ZH CJK 22） | x=84，中心=行 cy | 行1 `[85,125,165,139]`；行6 `[85,395,203,409]` |
| 行摘要 | `BRIGHT 60%` / `OFF` / `STANDARD` / `DND 22-08` / `EN` / `WAITING` | Mono 13 tr1 | 选中 bone；未选 ash | 右对齐 434，中心=行 cy | 行1 `[346,127,434,137]`；行6 `[372,397,433,407]` |
| 提示 | `SWIPE: SELECT · TAP: OPEN · UP: BACK` | Mono 12 tr1 | ash | 居中 y_top=442 | `[96,446,383,455]` |

- 选中态不只靠颜色：2px 描边 + 4px 左条 + 更亮渐变 + 更亮文字 + 呼吸（60 tick / 2s；reduce_motion 中点）；未选序号/标签/摘要统一 `ASH` 后最低对比度 5.65:1（审计）。
- 末行底 426 → hint ink 顶 446 = **20px**；行切换文字位置不变。

### 3.6 SUBPAGE（`target_subpage_polish_480.png` / `target_subpage_system_zh_polish_480.png`）

- 顶栏见 3.1；标题：EN `DISPLAY` Bold 28 x=28 ink top 76（`[29,76,124,94]`）；ZH `系统` CJK 32 x=28 ink top 70（`[30,70,91,102]`）；页码 EN `01 / 06` ink `[397,79,452,91]`、ZH `05 / 06` ink `[397,80,452,92]`（Mono 12 tr1 ash 右 452，垂直居中于标题墨迹）。
- 4 行：x=28..452（w=424），h=62，gap=10，首行 y=132 → 132..194 / 204..266 / 276..338 / 348..410；R10；选中行（行 1）：`#1C2227→#0E1013` + 2px signal + 高光 α70% + 左条 4×26（x=40..44，y+18..y+44）+ 柔光 α0.26；未选行 4×20 track 条；标签 x=56，值右对齐 434。
- DISPLAY（EN）：`Brightness 60%` / `Large type OFF` / `Reduce motion OFF` / `AOD OFF`；标签 Display Bold 22 tr1（选中 bone / 未选 ash；行1 ink `[57,154,160,172]`）；值 Mono 18 tr1（选中 signal / 未选 ash；行1 ink `[400,156,434,169]`，行2–4 值 ink 约 `[400,228/300/372,433/433/433,241/313/385]`）。
- SYSTEM（ZH）：`语言 中文` / `演示电量 插电` / `电源模式 常亮` / `关于 TOKEN DIAL v0.5`；标签 CJK 20（选中 bone / 未选 ash）；值 CJK 18（选中 signal / 未选 ash），`关于` 行值为 Mono 18 tr0 ash（右 434）；`关于` 行 tap → ABOUT（`AV_UI_ABOUT`）。
- 提示：EN `UP/DOWN: ROW · TAP/SWIPE: CHANGE · HOLD: BACK` ink `[61,444,419,456]`；ZH `上下滑动选行 · 点击调整 · 长按返回` ink `[130,443,350,457]`；末行底 410 → hint ink 顶 444/443 = **34/33px**。
- 其它子页（SOUND/HAPTICS/FOCUS/PAIR）沿用实机行高规则（4 行 h62/gap10；3 行 h66/gap12；2 行 h76/gap14，区域 118..430 居中）与相同材质；不新增字符。

### 3.7 MAIN（`target_main_polish_480.png` / `target_main_zh_polish_480.png`）

| 元素 | 文案 | 字体 / px / tr | 颜色 | 位置 / 对齐 | ink bbox（ZH / EN） |
| --- | --- | --- | --- | --- | --- |
| 顶栏 | 见 3.1 | Mono 16 tr1 | bone / sync | y_top=40 | `[34,44,208,59]` / `[404,45,445,57]` |
| 圆环 | 64% / 300° | 中心 (240,212)，R146，W16；120°→312° 活动弧（192°） | 底轨 track；弧 bone；刻度 15°（跳过 60–120°，主 0/90/180/270） | 刻度 r155.5→165（主 2.4）/157.5→164（次 2.0） | — |
| 信号帽 | — | r=9，圆心 (337.69,103.5) | signal + 柔光 r9 halo26 α0.30 | 先 glow 后实心圆 | bbox `[328.7,94.5,346.7,112.5]` |
| Provider | `CLAUDE CODE · 5H` | Mono 16 tr1 | ash | 居中 cx=240，中心 y=117.5 | `[153,111,326,123]` |
| Hero 数字 | `64` | Bold 112 | bone | 组合居中，ink top 145，底 218 | `[166,145,280,218]` |
| Hero `%` | `%` | Bold 40 | signal | 底对齐 218，gap 8 | `[291,192,317,218]` |
| 余量标签 | `剩余` / `LEFT` | CJK 14 tr2 / Mono 14 tr1 | ash | 居中，中心 y=230.5 | `[225,224,255,237]` / `[223,225,257,235]` |
| ETA | `预计 ≈ 23分` / `OUT ≈ 23m` | ZH：CJK 18 + Display 30 + CJK 20（gap 8/3）；EN：Display 30（`OUT ` ash + `≈ 23m` bone） | 前缀 ash；值/单位 bone | 组合居中，中心 y=256.5 | ZH `[180,248,216,265]` / `[226,247,276,266]` / `[280,247,300,267]`；EN `[175,247,303,266]` |
| 状态章 | `CRUISE` | Bold 20 tr1；h=36 R18 w=124 | 描边底渐变 + 2px signal + 高光 + signal 字 | 居中 y=273..309 | 字 `[209,284,271,297]` |
| 重置行 | `重置 02:14:08 → 22:40` / `RESET 02:14:08 → 22:40` | ZH：CJK 20 + Display 24；EN：Display 24 | 标签 ash；时间/目标 bone；箭头 22×11 矢量（2.2px） | 组合居中，中心 y=362 | ZH `[127,353,165,372]` / `[175,354,255,369]` / 箭头 `[266,355,290,369]` / `[299,354,352,369]`；EN `[117,354,362,369]` |
| 周行 | `周` + `41% · 周一 00:00` / `WK` + `41% · MON 00:00` | ZH：CJK 14 + Mono 16 tr1 + CJK 14；EN：Mono 14 tr1 + Mono 16 tr1 | 条 track+bone；`41%`/周名/时钟 bone；点 ash | 条 10 段 18×14 R2.5 gap4（216px），中心 y=404；整行 ink EN `[36,398,443,410]`、ZH `[38,397,440,410]` | ZH `周 [38,397,52,410]`、`周一 [354,397,383,410]`；EN `WK [36,399,53,409]`、`MON [355,398,385,410]` |
| 提示 | `点击状态 · 横滑来源` / `TAP: STATE · SWIPE: SOURCE` | CJK 13 tr0 / Mono 12 tr1 | ash | 居中 y_top=442 | ZH `[178,443,301,457]`；EN `[136,446,343,455]` |

- 文本与环带重叠像素 = 0（审计 `text_clears_ring_band`）；周行左右余量 ≥11px；EN/ZH hint 统一 y_top=442。
- 状态差异（实机已具备，目标保持）：NORMAL bone 弧/描边章；PACE 同 NORMAL；WARN80 caution 弧+斜纹+caution 填充章+副文；CRIT95 critical 弧+斜纹+双刻度+critical 填充章+副文；OVER over 满环斜纹+无帽+over 字/填充章；STALE/OFFLINE 降级；UNPAIRED `--`/`PAIR TO START`。
- **低电态（沿用实机，已在安全区内，不单出目标图）**：顶栏电池 glyph（外壳 18×11 R2.5 1.5px 描边 + 右侧 3×5 触点 + 内部按 soc 比例填充，`over`）+ `4%` Mono 14 over（组 ink `[333,45,375,57]`，与 DEMO 圆点间距 12px）；底部低电 pill 替换 hint：`[119,431,362,455]`（h=24 R12，渐变 `#200E12→#0C0809` + 1.2px `over` α0.9），文字 `LOW POWER · 4% · PLUG IN`（EN）/ `低电量 · 4% · 请插电`（ZH）ink `[134,438,347,448]`；`soc≤15` caution、`soc≤5` over；`charging`/USB demo 隐藏 glyph/pill。
- **大字模式（沿用实机，不单出目标图）**：隐藏 hint 与 WARN/CRIT 副文；hero 仍 112/40；ETA 36 / 重置 32 / 周条 18×16；周行 ink `[33,396,445,412]` 仍在 `[24,456]` 内。

### 3.8 ABOUT（新屏：`target_about_en_480.png` / `target_about_zh_480.png`）

**行为**：SYSTEM 子页 row3（关于）tap → `screen=AV_UI_ABOUT`；ABOUT 内 tap / 长按 / 下滑 / 上滑 → 返回 `screen=AV_UI_SUBPAGE, subpage=AV_SUB_SYSTEM, sub_row=3`；横滑忽略；`reduce_motion` 不影响静态布局（仅影响进入/退出转场）。

**布局（EN / ZH 共用结构，480×480）**

| 区域 | bbox / 样式 | EN 内容（字体 / 颜色 / ink） | ZH 内容（字体 / 颜色 / ink） |
| --- | --- | --- | --- |
| 顶栏 | 见 3.1 | `TOKEN DIAL // 01` `[34,44,208,59]`；`● DEMO` `[404,45,445,57]` | 同左 |
| 标题行 | x=28，ink top 70；右列版本 Mono 14 tr1 ash 右 446 垂直居中于标题墨迹 | `ABOUT` Bold 36 bone `[28,70,124,93]`；`TOKEN DIAL v0.5.0` `[294,77,446,87]` | `关于` CJK 28 bone `[29,70,83,97]`；`TOKEN DIAL v0.5.0` `[294,79,446,89]` |
| 隐私卡 | 卡 `[28,110,452,168]`（h=58，R12，普通卡渐变 + 1px track + 高光 α55%）；锁图标 ash（16×18，锁身 13×10.5 R2.5 1.5px + 锁梁 R4 180° 1.5px，中心 (52,137.5)）；文字 x=74，中心 y=139 | 锁 + `QUOTA HERE. CREDENTIALS STAY HOME.` Mono 14 tr1 bone `[75,133,377,146]` | 锁 + `额度在这里，凭证留在主机。` CJK 18 bone `[74,130,297,149]` |
| 手势速查卡 | 卡 `[28,178,452,424]`（h=246，R12，普通卡渐变 + 1px track + 高光 α55%）；头部中心 y=198（左 x=44，右 436）；分隔线 y=213（x=44..436，divider α0.9）；4 个分区各高 50（中心 243/293/343/393），分区键 Display 18 tr1 bone x=44；提示 x=132（EN Mono 12 tr1 ash，两行中心 cy∓8；ZH CJK 14 ash，两行中心 cy∓10）；分区分隔线 y=268/318/368（divider α0.75） | 头部 `GESTURES` `[45,194,107,203]` / `TAP · SWIPE · HOLD` `[293,194,436,203]`；MAIN：`TAP: STATE · SWIPE: SOURCE` `[132,230,339,239]` / `UP/HOLD: DETAIL · DOWN: HUB` `[133,245,347,257]`；DETAIL：`TAP/SWIPE: TAB` `[132,279,243,291]` / `DOWN/HOLD: BACK` `[133,295,251,307]`；HUB：`SWIPE: SELECT · TAP: OPEN` `[132,330,331,339]` / `UP/DOWN/HOLD: BACK` `[133,345,275,357]`；SUBPAGE：`UP/DOWN: ROW · TAP/SWIPE: CHANGE` `[133,379,387,391]` / `HOLD: BACK` `[133,396,211,405]` | 头部 `提示` `[44,191,72,205]` / `点击 · 滑动 · 长按` `[314,191,435,206]`；MAIN：`点击状态 · 横滑来源` `[132,225,263,240]` / `长按/上滑: 详情 · 下滑: 指令舱` `[133,245,325,261]`；DETAIL：`点击/横滑: 标签` `[132,275,228,291]` / `下滑/长按: 返回` `[132,295,228,311]`；HUB：`横滑选择 · 点击打开` `[132,326,263,340]` / `上滑/下滑/长按: 返回` `[132,345,261,361]`；SUBPAGE：`上下滑动选行 · 点击调整` `[132,376,291,390]` / `长按返回` `[133,395,188,410]` |
| 底部提示 | 居中 cx=240，y_top=442 | `TAP / SWIPE: BACK` Mono 12 tr1 ash `[172,444,307,456]` | `点击/滑动: 返回` CJK 13 tr0 ash `[196,444,285,457]` |

- 分区键 ink：MAIN `[45,238,85,249]`、DETAIL `[45,288,99,299]`、HUB `[45,338,75,349]`、SUBPAGE `[45,388,118,399]`（与提示 x=132 间距 ≥13px）。
- 卡片内缩：隐私卡文字距边 ≥12px；手势卡所有文本距卡边 ≥8px 左右 / ≥6px 上下（审计 `text_inside_containers=true`）；手势卡底 424 → hint ink 顶 444 = **20px**。
- 视觉层级：`ABOUT`/`关于` 标题（Bold 36/CJK 28）> 隐私句（bone 14/18 + 锁）> 分区键（Display 18 bone）> 提示（ash 12/14）> 版本/头部/底部提示（ash）。无新主题色，无整屏渐变。

### 3.9 转场 storyboard（`target_transition_storyboard.png`）

- 尺寸 1600×806，3 帧 480×480 并排（x=40/560/1080，y=122），1px `track` 边框：
  1. **Frame 1**：Screen A = MAIN（EN，v0.5 目标帧）；标签 `1 · SCREEN A` / `t = 0 · MAIN (EN) · last frame before navigation`。
  2. **Frame 2**：Screen B = HUB（EN，v0.5 目标帧）叠黑幕 α=75/255（`rgb×(1−75/255)`，≈29% 黑；即 150→0 淡出的 50% 进度、tick 3 ≈100 ms）；标签 `2 · MID-FADE (50%)`（signal 色）/ `tick 3 ≈ 100 ms · HUB + black α 75/255 (29% black)`。
  3. **Frame 3**：Screen B = HUB（EN，α=0 终帧）；标签 `3 · SCREEN B` / `tick 6 ≈ 200 ms · HUB final · curtain α = 0`。
- 底部 α 阶梯：7 个 tick 柱 `t0 α150 → t1 125 → t2 100 → t3 75（signal 高亮）→ t4 50 → t5 25 → t6 0`，标注 `50% of fade (storyboard mid-frame)`；右侧说明：`6 ticks × 33.3 ms = 200 ms @ 30 Hz; alpha = round(150 × (1 − k/6))`、`Static screenshots capture the final frame (α = 0)`、`reduce_motion = true → 0 ticks, no overlay, no extra redraw (instant cut)`、`New screen fully drawn before fade → no half-rendered frame / no heap allocation`。
- 说明：固件实现可对淡出做轻微 easing（例如 ease-out），但必须满足：6 tick 内完成、起始 α≈150、结束 α=0、`reduce_motion` 跳过、终帧像素与静态绘制一致、无堆分配/无整屏模糊。

---

## 4. 无障碍与性能注意

### 4.1 对比度

**v0.5 目标**（脚本按文本实际背景中值逐条计算，详见 `layout-audit.json`）：全部 10 屏所有文本 ≥4.5:1，**最低 5.38:1**（ABOUT 手势卡头部 `ash` on 卡片顶部渐变）；其余最低：DETAIL LEDGER 5.48、PULSE 5.51、HUB/SUBPAGE 5.65、LOG 5.75、MAIN 6.46。常用对：bone/void 18.06、ash/void 6.46、signal/void 17.79、caution/void 13.15、over/void 5.75、sync/void 14.30、bone/卡顶 ≈15.3–16.4、ash/卡顶 ≈5.38–5.9。

**v0.4 实机主题对（修复依据，`current-vs-target.json`）**：

| 前景 / 背景 | 对比度 | 结论 |
| --- | ---: | --- |
| `ASH` / void | 6.46 | ✅ |
| `ASH` / 未选卡顶/底（`#14171A` / `#0F1114`） | 5.54 / 5.82 | ✅ |
| `ASH` / 选中卡顶（`#1F2325`） | 4.88 | ✅ |
| `DIM_BONE` / 未选卡顶/底 | 4.73 / 4.97 | ⚠️ 贴线；v0.5 未选标签改 `ASH`（5.65+） |
| `DIM_BONE` / 选中卡顶 | 4.17 | ❌ 若用于选中卡会失败（实机选中行用 bone，未触发） |
| `WEEK_DIM` / 未选卡顶/底 | **3.06 / 3.22** | ❌ HUB 未选序号 12px 文本失败；v0.5 改 `ASH`（5.65+） |
| `BONE` / void；`SIGNAL` / void；`OVER` / void；`CAUTION` / void；`SYNC` / void | 18.06；17.79；5.75；13.15；14.30 | ✅ |

- 无仅靠颜色传递的状态：WARN/CRIT/OVER 有斜纹/双刻度/填充章/无帽；HUB/SUBPAGE 选中行有 2px 描边 + 左条 + 更亮渐变 + 更亮文字；峰值柱有斜纹 + `95` 数值；DEMO/OFFICIAL/LOCAL ESTIMATE 均有文字标注。
- 实现时不要把卡片顶部再提亮（保持 `#171B20` 附近），否则 `ash` 文本对比度会跌破 4.5；若必须调整，请重跑审计或 `tools/verify_ui_assets.py`。

### 4.2 最小字号、CJK 白名单与烘焙

- 全目标最小字号 12px（Mono：hint、卡片标签、ABOUT 手势提示、HUB 序号/页码）；中文目标最小 13px（hint；ABOUT 手势提示 14、隐私句 18）。无 <12px 文本、无 emoji、无位图外链。
- 所有文本 face+px 均在已烘焙表内（`font_sizes_baked=true`）：DISPLAY 12 档 / DISPLAY_BOLD 14 档 / MONO 6 档 / CJK 12 档（12–36）。
- CJK 字体为 Noto Sans SC VF **wght=500**（与 S2 `av_font_data_cjk.c` 一致）；CJK 白名单运行时读取 `av_ui_cjk_strings.txt`（119 行）校验字符 + 连续 Han 串；拉丁 face 未混入中文（`no_cjk_in_latin_face=true`）。
- Rajdhani Display/Bold 不含 `→ α ↑ ●`（脚本字形测试），这些符号只能由 Mono/CJK 承载或用矢量图元；实现新增文案时同样避免把箭头字符交给 DISPLAY face。

### 4.3 触控与命中区

- DETAIL tab：每段 137×32 视觉胶囊（实际点按整段 x 范围 ≥48px 宽；高 32，必要时上下各扩 4–8px 热区到 40–48px，不改变视觉）。
- HUB 行 424×48 + gap 6（pitch 54）；SUBPAGE 行 424×62 + gap 10（pitch 72）；ABOUT 整屏任意点击/上下滑/长按均返回（无小目标依赖）；主屏整屏可点；低电 pill 不承担交互。
- 底部 hint 字号小且非交互，不承担关键操作说明的唯一载体（配合图形/选中态/章/ABOUT 速查）。

### 4.4 性能注意（30Hz 预算、无堆、≤1ms host 目标）

- **材质替换零新增图元**：卡片渐变/描边/顶缘高光/柔光均已在 v0.4 实机路径中存在（只是端点/α 调整）；不增加每帧全屏混合。
- **新增绘制成本**：
  - LOG 隐私面板：+1 张 strip 卡（渐变 + 1px 描边 + 1 条高光）+ 锁图标（2 个小 SDF 图元），全屏静态；相对整屏 7 柱 + 网格仍很小。
  - ABOUT：2 张卡 + 1 锁 + 若干文本/分隔线；静态屏，无动效（除进入/退出转场）；`reduce_motion` 不改变绘制路径。
  - HUB/SUBPAGE 未选左条、选中行柔光：实机已有；v0.5 仅颜色/描边宽度变化。
- **转场黑幕**：只在屏/tab/子页切换后的 6 tick 内绘制 1 次全屏黑矩形 alpha 混合（30Hz 下最多 6 帧，≈200ms），`reduce_motion=true` 时 0 帧；不得在稳态每帧叠加全屏遮罩；不得使用模糊/后处理/堆分配。DIM 预览整屏黑纱（α165）仍为唯一稳态全屏混合。
- **无堆**：所有目标屏只需栈上小缓冲/静态字形表；ABOUT 文本为常量字符串；不要在每帧重复 `av_text_measure` 大段中文（可在屏初始化/静态缓存或直接使用已测宽度）。
- **功耗/AMOLED**：主屏非黑占比 13.9%（实机 13.3%）、DETAIL 39–53%、HUB 54.8%、ABOUT 57% 属卡片面积带来的预期值；luma 仅小幅上升（如 HUB 17.05→18.57），仍以黑底为主；AOD/SLEEP 不变（AOD 2.02% 非黑，SLEEP 0）。避免把卡片提亮成灰块或放大柔光。
- Host `host_render_ms` 目标继续 ≤1ms（v0.4 基线 0.658ms）；A4 的性能优化需保持逐像素结果与测试通过，A9 目标图不引入新算法。

---

## 5. 目标图清单与审计结果

### 5.1 自动审计（`design/polish-v0.5/layout-audit.json`）

`summary.all_checks_passed = true`（**10/10 屏全通过**；每屏 12–17 项检查）：

| 检查项 | 结果 | 说明 |
| --- | --- | --- |
| `all_text_within_canvas` | ✅ | 所有文本/箭头 ink 在 480×480 内 |
| `all_text_within_safe_area_24_20` | ✅ | 所有文本/箭头 ink ∈ `[24,456]×[20,460]`，**零例外** |
| `no_text_ink_overlap` | ✅ | 任意文本/箭头 ink bbox 两两不相交（含混合行各段） |
| `min_font_px_ge_12` | ✅ | 最小 12px（Mono）；CJK 最小 13px |
| `font_sizes_baked` | ✅ | 全部字号在 4 个 face 的烘焙表内 |
| `cjk_from_curated_set` | ✅ | 所有 CJK 文本的非 ASCII 字符/连续 Han 串均被 `av_ui_cjk_strings.txt`（119 行）覆盖 |
| `text_contrast_ge_4_5` | ✅ | 全部文本 ≥4.5:1；最低 5.38:1（ABOUT 手势卡头部 ash） |
| `no_cjk_in_latin_face` | ✅ | 拉丁 face 未混入中文 |
| `hint_present` / `hint_ink_bottom_le_458` / `hint_ink_inside_safe_area` | ✅ | 10 屏均有 hint，ink 底 ≤457（上限 458），位于安全区 |
| `content_clears_hint_gap_ge_12` | ✅ | 内容盒底到 hint ink 顶 20–34px（ABOUT 20、PULSE 26、LEDGER 20、LOG 24、HUB 20、SUBPAGE 34/33） |
| `text_inside_containers` | ✅ | 卡片/行/面板内缩（左右 ≥8–10px、上下 ≥6px） |
| `text_clears_ring_band`（MAIN） | ✅ | 主屏 EN/ZH 文本与环带重叠像素 = 0 |
| `log_value_labels_clear_bars`（LOG） | ✅ | 柱值标签与柱体零相交 |
| `about_required_texts_present` / `about_version_v050` / `about_privacy_sentence_exact` / `about_back_hint_exact` | ✅ | ABOUT 必需文本、版本 `TOKEN DIAL v0.5.0`、隐私句逐字、返回 hint 逐字 |

各屏最小字号/最低对比度/hint ink：

| 目标屏 | min px | min contrast | hint ink bbox | 内容→hint 间距 |
| --- | ---: | ---: | --- | ---: |
| `about_en` | 12 | 5.38 | `[172,444,307,456]` | 20px |
| `about_zh` | 13 | 5.38 | `[196,444,285,457]` | 20px |
| `detail_pulse` | 12 | 5.51 | `[132,444,347,456]` | 26px |
| `detail_ledger` | 12 | 5.48 | `[132,444,347,456]` | 20px |
| `detail_log` | 12 | 5.75 | `[132,444,347,456]` | 24px |
| `hub` | 12 | 5.65 | `[96,446,383,455]` | 20px |
| `subpage_display` | 12 | 5.65 | `[61,444,419,456]` | 34px |
| `subpage_system_zh` | 12 | 5.65 | `[130,443,350,457]` | 33px |
| `main_en` | 12 | 6.46 | `[136,446,343,455]` | —（环带避让 0 重叠） |
| `main_zh` | 13 | 6.46 | `[178,443,301,457]` | —（环带避让 0 重叠） |

### 5.2 目标文件与指标（`current-vs-target.json`）

| 目标 PNG（design/polish-v0.5/） | unique_colors | nonblack | luma | smooth≤7 | strong≥32 | off_palette |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `target_about_en_480.png` | 1461 | 57.36% | 17.43 | 28.32% | 42.93% | 0.53% |
| `target_about_zh_480.png` | 1544 | 57.11% | 17.97 | 26.71% | 46.25% | 0.50% |
| `target_detail_polish_480.png` | 2017 | 39.01% | 16.38 | 42.09% | 37.46% | 0.69% |
| `target_detail_ledger_polish_480.png` | 1983 | 53.07% | 18.86 | 42.86% | 34.49% | 0.56% |
| `target_detail_log_polish_480.png` | 3061 | 28.47% | 27.59 | 45.89% | 40.65% | 8.59% |
| `target_hub_polish_480.png` | 1491 | 54.83% | 18.57 | 50.60% | 31.06% | 0.57% |
| `target_subpage_polish_480.png` | 1422 | 47.09% | 15.43 | 51.28% | 32.54% | 0.53% |
| `target_subpage_system_zh_polish_480.png` | 1362 | 47.09% | 15.61 | 49.87% | 33.22% | 0.50% |
| `target_main_polish_480.png` | 1610 | 13.94% | 20.24 | 19.96% | 58.95% | 0.93% |
| `target_main_zh_polish_480.png` | 1622 | 13.91% | 20.14 | 19.75% | 59.92% | 0.93% |

**v0.4 实机 → v0.5 目标（同屏同内容）**：

| 屏 | colors | nonblack | luma | smooth≤7 | 说明 |
| --- | --- | --- | --- | --- | --- |
| MAIN EN | 479 → 1610 | 13.34% → 13.94% | 20.03 → 20.24 | 12.46% → 19.96% | 章渐变/高光 + hint 上移；主峰不变 |
| MAIN ZH | 481 → 1622 | 13.63% → 13.91% | 20.32 → 20.14 | 11.91% → 19.75% | 同上 |
| DETAIL PULSE | 449 → 2017 | 37.55% → 39.01% | 15.40 → 16.38 | 18.93% → 42.09% | 卡片渐变/高光/进度条渐变/位置精修 |
| DETAIL LEDGER | 407 → 1983 | 52.35% → 53.07% | 17.59 → 18.86 | 18.86% → 42.86% | 同上 |
| DETAIL LOG | 477 → 3061 | 20.99% → 28.47% | 26.28 → 27.59 | 28.43% → 45.89% | 隐私面板 + 图表重排；off_palette 8.68%→8.59%（斜纹×渐变） |
| HUB | 330 → 1491 | 54.78% → 54.83% | 17.05 → 18.57 | 22.38% → 50.60% | 材质 + 选中 2px + 行上移；非黑占比基本不变 |
| SUBPAGE SYSTEM ZH | 335 → 1362 | 47.00% → 47.09% | 14.30 → 15.61 | 22.02% → 49.87% | 材质 + 行上移 |
| SUBPAGE DISPLAY（实机 ZH vs 目标 EN） | 334 → 1422 | 46.92% → 47.09% | 14.05 → 15.43 | 23.58% → 51.28% | 语言/文案不同，仅作参考 |

其它 v0.4 实机指标（`device_v04`）：`main_large` 469 色 / 14.55% / luma 21.76 / smooth 11.59%；`main_lowbattery_4` 561 色 / 15.60% / luma 20.41 / smooth 15.36%；`aod` 144 色 / 2.02% / luma 2.14 / smooth 12.48%；`detail_log_zh` 485 色 / 21.04% / luma 26.43 / smooth 28.29%。

读法：目标颜色数/平滑边提升来自**渐变卡片 + 顶缘高光 + 渐变进度条 + 隐私面板**，非黑占比与 luma 仅小幅变化（HUB 54.78→54.83%，MAIN 13.34→13.94%），说明“质感提升”没有把 AMOLED 黑底抬成灰块；指标是丰富度/平滑度代理，不替代层级/文案/状态语义/不重叠审计。

### 5.3 复现与容差

- `python design/polish-v0.5/render_targets_v05.py` 重建全部 PNG 与 JSON；无随机数/无网络/无时间戳；连续两次运行 14 个产物 SHA-256 完全一致；导入 v0.4 时禁止写字节码，不在 `design/polish-v0.4/` 留任何文件。
- 实现容差：坐标/字号 ±2–4px 偏差可接受；**必须保持**：安全区 `[24,456]×[20,460]`、无文本重叠/裁切、最小字号 ≥12、CJK 白名单/已烘焙字号、对比度 ≥4.5、hint ink 底 ≤458、单一主峰层级、状态色+形状冗余、中文只使用字表字符、样本/DEMO 标注、转场不改变静态终帧。

---

## 6. 与并行实现可能偏差（A1–A8；不要求逐像素）

A1–A8 与本目标图由并行工作流独立落地，**能力/文案/硬约束应一致，几何与材质可能不完全相同**。主代理整合/QA 时可参考以下已知偏差与取舍：

1. **hint 字号与 y 偏移（A2/A3）**：目标图 ZH hint 用 CJK 13（ink 443..457）；A2 若沿用实机 CJK 12 于 y_top=442，ink 约 443..455，同样满足安全区与 ≤458，可接受。EN Mono 12 在固件字体的墨迹起点与 Pillow 有 ±1–2px 差（实机 y_top=456 → 458..470；目标 y_top=442 → 444..456），以固件实测 ink 底 ≤458 为准。
2. **MAIN hint（A3）**：目标统一 `y_top=442`；若 A3 保留 `MS_HINT_Y=447` 仅修 EN/ZH 对齐，必须保证 EN ink 底 ≤458（当前 EN 451..460 贴线/超 458 上限）且仍 ≥20px 底边距。建议 EN/ZH 都改 442–445。
3. **DETAIL 卡片几何（A2）**：目标 PULSE 卡 `240..324 / 334..418`（h=84）；A2 若保持 h=80 但把底边距收到 ≤440 且与 hint ink 间距 ≥12px（例如 `240..320 / 330..410`），同样可接受；LEDGER/LOG 同理。目标值来自“上紧下松”修正，不是硬性像素。
4. **LOG 隐私面板（A2）**：目标新增 `34..446×378..420` strip 卡 + 锁图标 + Mono 13 tr1 bone；A2 若时间有限保留纯文本行，至少需把隐私句上移/保持在安全区内且与 hint 间距 ≥12px，并尽量补锁图标（视觉资产已定义）。
5. **材质端点（A2/A3）**：目标卡渐变 `#171B20→#0C0E11`、描边 `TRACK`、高光 `#48505E` α55%（选中 α70% + 2px signal）；A2 若只改其中一部分（例如保留 1.5px 选中描边或原 `#14171A→#0F1114` 渐变），层级/可读性仍成立，但颜色数/平滑边会低于目标（实机 330–481 色 vs 目标 1362–2017 色），质感提升有限。建议至少落地：卡渐变端点、顶缘高光 α、选中 2px 描边与未选文字改 `ASH`。
6. **HUB 行位置与呼吸（A2）**：目标首行 y=108（末行底 426）；A2 若保留 y0=114（末行底 432），hint ink 顶 446 时间距 14px（仍 ≥12px，安全区成立），可接受；呼吸周期目标文档按实机 `HS_BREATH_TICKS=60`（2.0s，stroke 204..255 / bar 176..255 / glow 22..48，reduce_motion 中点 230/216/35），若 A2 改为 72 tick（2.4s）亦可接受，需在文档/测试注明。
7. **对比度修复（A2，必须）**：HUB 未选序号 `WEEK_DIM #5F656E`（3.06–3.22:1）必须改为 `ASH` 或更亮；未选标签 `DIM_BONE`（4.73–4.97:1）建议改 `ASH`。若 A2 只改序号，需确认未选标签在卡片最亮处仍 ≥4.5:1（当前 4.73 贴线，材质提亮后可能跌破）。
8. **SUBPAGE（A2）**：目标行 132..410；A2 若保留 135..413 且 hint 442，间距 31px 仍充足；`关于` 行值目标 `TOKEN DIAL v0.5`（v0.5.0 也可，需宽度不压标签：Mono 18 下 `TOKEN DIAL v0.5.0` ≈ 190px，右 434 → 左 244，`关于` 右缘 ≈96，间距 ≥148px，安全）。
9. **ABOUT（A1/A7）**：目标布局为“标题行（ABOUT/关于 + 版本右对齐）+ 隐私卡（h=58）+ 手势卡（h=246，4×50px 分区）+ hint”；A7 若采用不同标题字号（如 Bold 28/CJK 32）、不同卡片高度或把版本放在隐私卡内，只要满足：① 文案逐字（`ABOUT`/`关于`、`TOKEN DIAL v0.5.0`、`QUOTA HERE. CREDENTIALS STAY HOME.` / `额度在这里，凭证留在主机。`、`TAP / SWIPE: BACK` / `点击/滑动: 返回`）；② 手势速查覆盖 MAIN/DETAIL/HUB/SUBPAGE 四组且中文只用字表字符/短语；③ 安全区、无重叠、最小字号 ≥12、对比度 ≥4.5；④ 任意 tap/长按/上下滑返回 SYSTEM row3、横滑忽略；均可接受。若 A7 采用“单卡滚动”或省略分组键，需保证 4 组动作不丢失（信息完整性优先）。
10. **ABOUT 中文用词（A7）**：目标图使用 `长按/上滑: 详情 · 下滑: 指令舱`、`点击/横滑: 标签`、`下滑/长按: 返回`、`上滑/下滑/长按: 返回`、`点击/滑动: 返回` 等组合；若 A7 选用字表内其他等价短语（如 `点击: 状态 · 横滑: 来源`、`下滑: 返回`、`长按返回`、`上滑返回`），只要字符/连续 Han 串全在 `av_ui_cjk_strings.txt` 内且不新增字表字符即可；**不得**出现表中不存在的字（如 `手势`、`操作`、`页`、`子页`、`速查` 等）。
11. **转场实现（A1）**：目标 storyboard 按线性 `α(k)=round(150×(1−k/6))`（k=0..6，6 tick，30Hz≈200ms，mid α=75/255）；A1 若用 ease-out 或起始 α=150→0 的 6 tick 变体（仍约 200ms、终帧 α=0、reduce_motion 跳过、无堆/无模糊）可接受；注意转场期间不得吞手势/丢帧/把半成品帧暴露给静态截图。若黑幕以“旧屏渐黑→新屏瞬切”实现，会与 storyboard 语义不同（目标为“新屏已绘 + 黑幕淡出”），需在实现说明中标注。
12. **版本号与 SYSTEM 行（A1/A7）**：ABOUT 版本目标 `TOKEN DIAL v0.5.0`；SYSTEM `关于` 行值目标 `TOKEN DIAL v0.5`。主代理统一版本字符串时若两处都用 `v0.5.0` 也可（见第 8 条宽度余量），但 ABOUT 的 `about_version_v050` 检查期望 `TOKEN DIAL v0.5.0`。
13. **AOD（A3）**：目标不强制改 AOD；若加呼吸/柔光，保持纯黑、仅环/帽/文字、非黑 ≈2%、reduce_motion 停；不要新增顶栏/中文/hint。
14. **LEDGER/LOG 样本（A2）**：v0.4 实机样本（LEDGER `1.28M/$4.20`，LOG `[42,55,78,40,95,64,52]`）与 v0.4 目标文档示例不同；v0.5 目标沿用实机样本。QA 不应要求逐值一致，只需：峰值 >80% 高亮斜纹、摘要/标题/隐私句存在、DEMO/OFFICIAL/LOCAL 标注、不声称真实数据。
15. **A8 证据与跟踪**：`evidence/firmware/v0.4/final` 的 `subpage_display_en.png` 实为 ZH、`final_main_en.png` 漂移；v0.5 QA 应以像素/DOM 探针确认当前屏幕/语言/phase 后再断言（A8 契约），否则会把“语言/状态不对”误判成设计回归。

---

## 7. 验收建议（给主代理 / A8）

1. 整合刷机后先看 3 秒层级：MAIN `64%` 唯一主峰；DETAIL 标题/tab 选中明确、PULSE 卡 `%` 次之；HUB 选中行唯一；SUBPAGE 选中行唯一；ABOUT 标题 > 隐私句 > 分区键 > 提示；LOG 峰值 `95` caution 可辨。
2. 逐屏对照 §3 的“文案 / 最小字号 / 对比度 / 安全区 / 不重叠 / hint 墨迹 ≤458”，以及 `layout-audit.json` 的 ink bbox（±2–4px 或等价布局可接受）。
3. 安全区专项：DETAIL/HUB/SUBPAGE/ABOUT 的 hint 墨迹底 ≤458 且距屏底 ≥22px；主屏 EN/ZH hint 同步；内容盒底与 hint 间距 ≥12px；任何屏无文本越出 `[24,456]×[20,460]`。
4. 中文态：不出现豆腐块/缺字、不出现 `->`/`~`；ABOUT ZH 的隐私句/手势提示/底部提示全部为字表内字符；SYSTEM `关于` 行值正确；长中文不溢出。
5. 对比度：HUB 未选序号/标签已改 `ASH`；`tools/verify_ui_assets.py` 或重跑 `render_targets_v05.py` 审计 `text_contrast_ge_4_5=true`。
6. 功能与状态矩阵：ABOUT 入口/返回（tap、长按、下滑、上滑；横滑忽略）；转场 6 tick（`reduce_motion` 跳过、静态终帧不变）；EN/ZH × 7 状态 + 大字 + 低电（USB/82/12/4）+ 电源（DIM/AOD/SLEEP 唤醒）+ 导航 + 设置持久化（A5）均按 `POLISH_V0.5.md` 验收。
7. 性能：30Hz 无掉帧；`host_render_ms ≤1ms`；转场只在 6 tick 内叠加全屏黑幕；稳态无新增全屏混合/堆分配。

---

## 8. 范围与合规

- 本代理仅新增/修改 `token_dial/design/polish-v0.5/**` 与 `token_dial/docs/polish-v0.5.md`；**未编辑**固件、工具、证据、其他文档；未连接设备、未运行刷机/仿真构建、未 git commit。
- `render_targets_v05.py` 对 `design/polish-v0.4/` 只读导入且禁用字节码写入；对 `evidence/firmware/v0.4/**` 只读；全部产物落在 `design/polish-v0.5/`。
- 中文文本仅使用 `av_ui_cjk_strings.txt` 表内字符/短语（运行时读取校验）；未修改字符表；英文/品牌/结构键按设计正常使用。
