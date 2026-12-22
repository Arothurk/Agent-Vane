# Token Dial · v0.5「打磨 + 真实功能」契约

> 2026-12-22 · 主代理制定 · 10 路并行
> 基线：v0.4.0 已安装并验证（`evidence/firmware/v0.4/`，GitHub `7e3396d`）。
> 目标：在完整演示界面基础上继续提高美学/质感/性能/交互，并补齐真实功能（NVS 偏好持久化、Host Bridge 实测数据采集、ABOUT/手势指南、转场反馈）。

## 共享契约（主代理已写入头文件，签名不可改）
- `av_ui_state.h`：新增 `AV_UI_ABOUT = 4` 屏幕枚举。
- `av_prefs.h`：`void av_prefs_load(av_ui_state_t*); void av_prefs_save(const av_ui_state_t*);` 持久化用户偏好（lang/large_type/reduce_motion/aod_enabled/brightness/sound_on/sound_volume/sound_tone/adaptive_chime/haptics_on/haptics_strength/dnd/face_dnd），不持久化屏幕/子页/电源预览/演示电量；host 为 no-op；设备 NVS 命名空间 `token_dial`，绝不整片擦除 NVS。
- `av_about_view.h`：`void av_about_draw(const av_ui_state_t *ui, uint32_t tick);`。

## 行为规格
- **ABOUT**：SYSTEM 子页 row3（关于）tap → `screen=AV_UI_ABOUT`（不再只读）；ABOUT 内 tap / 长按 / 下滑 / 上滑 → 返回 `screen=AV_UI_SUBPAGE, subpage=AV_SUB_SYSTEM, sub_row=3`；横滑忽略。内容：标题 `ABOUT`/`关于`，版本 `TOKEN DIAL v0.4.0`（或 v0.5.0 由主代理统一改），隐私句 `额度在这里，凭证留在主机。` / `QUOTA HERE. CREDENTIALS STAY HOME.`，手势速查（主屏/详情/指令舱/子页：用现有 `av_ui_cjk_strings.txt` 中可用字符拼句；中文仅用表内字符），底部 `TAP / SWIPE: BACK` / `点击/滑动: 返回`（确保字符在表内；若缺字改用表内已有短语，不擅自改 cjk 文本表）。
- **转场/反馈**：屏幕或 tab/subpage 变化时 6 tick（~200ms）黑色 alpha 淡出（~alpha 150→0）；`reduce_motion=true` 时禁用；不得影响静态截图最终帧；Runtime 保留旧 ABI/state_hash/state_json/倒计时/手势防抖/唤醒逻辑。
- **设置持久化**：initialize 时 `av_ui_state_init` 后 `av_prefs_load`；RESET 回默认且可保存默认；每次 `av_ui_setting_adjust` 成功后 `av_prefs_save`；`av_prefs_load` 不得改变 screen/power/battery_demo/hub_row/sub_row/tab 等临时状态。
- **视觉安全区**：v0.5 所有屏文字/关键图形应落在 `[24,456]×[20,460]`（底部 hint 统一 y_top ≈ 442–447，墨迹 ≤ 458）；保留 480×480、0 重叠。主屏/DETAIL/HUB/子页/AOD 维持现有语义与绿色信号探针（QA 依赖）。
- **性能**：任何优化必须保持现有像素结果/API 语义；Host `host_render_ms` 目标继续 ≤1ms，给出优化前后对比数据与证据。
- **只读项目**：`D:\Mosaico\token_dial\evidence\firmware\v0.4\**`、`design/polish-v0.4/**` 不改；只写各自范围。不 git commit/push；不刷机/不 restart/不直接串口；不要运行共享 `mosaico.py game sim/build`（主代理整合后跑）。临时测试放 `C:\Windows\Temp\opencode\`。

## 分工与文件所有权
- **A1 Runtime v0.5**：`components/app_game_runtime/app_game_runtime.c`、`CMakeLists.txt`、`projects/token_dial/game.sim.json`。集成 `av_ui_state.h` 新增 ABOUT、`av_prefs.h`（initialize load、setting adjust 后 save）、`av_about_view.h`、转场淡出。CMake/game.sim 增加 `av_prefs.c`、`av_about_view.c`；CMake `PRIV_REQUIRES` 增加 `nvs_flash`（若 A5 报告需要）。保留旧静态契约（`verify_firmware.py` 检查项）。
- **A2 Detail/Hub 视觉精修**：`av_detail_screen.c`、`av_hub_screen.c`。主要：底部 hint 从 y=456 上移至 y_top≈442（目标安全区），重排卡片/行底边距保持不重叠；微调标题/间距/层级与选中态动效（tick、reduce_motion）；修任何过密/对比问题；保持 EN/ZH 字符串仅来自 `av_ui_cjk_strings.txt`。
- **A3 Main/Power 精修**：`av_main_screen.c`、`av_power_view.c`。微调主屏目标 parity（顶栏/ETA/章/重置/周条安全区、低电条与 hint 排布）；AOD 可加极轻呼吸/柔光（reduce_motion 停）；SLEEP 仍纯黑；DIM 仍 35% 遮罩；不破坏 QA 绿色探针/状态语义/倒计时。
- **A4 性能优化**：`av_font.c`、`av_font_internal.h`、`av_draw.c`（不改 `av_font.h`/`av_draw.h` 签名、不改数据文件）。Profile 热点（文字 alpha 混合、圆环/渐变/glow、重复绘制），在保持逐像素结果与测试通过前提下优化；写 `evidence/polish-v0.5/perf/` 报告（host 帧耗时前后对比、调用次数）。不修改其他文件。
- **A5 NVS 偏好持久化**：新建 `av_prefs.c`（头文件已写）。设备 `#if defined(ESP_PLATFORM)` 使用 `nvs.h`/`nvs_flash.h`（`nvs_open("token_dial", ...)`，blob 或键值；版本/magic 校验；错误安全返回；绝不 `nvs_flash_erase`）；host（无 ESP_PLATFORM）全部 no-op 且可编译。用 host cc + `riscv32-esp-elf-gcc -fsyntax-only`（可 stub ESP_PLATFORM 宏/头？主线 IDF 头路径）自检；写 `evidence/polish-v0.5/prefs/` 说明 + 临时测试（可 stub nvs）。
- **A6 Host Bridge 实测采集**：`D:\Mosaico\token_dial\bridge\av_bridge\live.py`（新）、`bridge/tests/test_live.py`（新）、可小改 `adapters.py`/`__init__.py`/`bridge/README.md`；不破坏现有 51+ 测试。实现真实数据源读取（只读本机文件/环境变量/标准输入，绝不打印/存储凭据）：Claude Code statusline `rate_limits` JSON、Codex rollout JSONL `token_count.rate_limits`、OpenCode Go usage JSON（`rolling/weekly/monthly`），拒绝缺失/error 不造数；仍严格区分 `opencode stats` 本地估算；CLI 例如 `python -m av_bridge.live --source all --out bridge/out` 输出合法 v2 snapshot（复用 `adapters.py`），支持 `--input-dir`/`--stdin`/`--sample` 回退并标注 fixture；测试全部通过。
- **A7 ABOUT 屏**：新建 `av_about_view.c` 实现 `av_about_draw`（头文件已写）。480×480 顶栏 + 标题 + 版本 + 隐私句 + 手势速查卡片 + 底部返回提示；EN/ZH；CJK 用 `AV_FACE_CJK` 且只用 `av_ui_cjk_strings.txt` 表内字符（可把英文手势提示与中文短语组合；缺字不要新增字符，改用表内已有字符串）；可调用 `av_draw` 渐变/柔光；无堆/清屏；自检布局安全区/不重叠。
- **A8 QA v0.5 工具**：新建 `tools/qa_v05.py`（参考 `qa_v04.py`，可 import/复用），修复状态跟踪：不用假设 hub_row/语言，每次用截图像素/DOM 探针确认当前屏幕/语言/phase，恢复语言从 SYSTEM 实际进入（必要时用 restart? 不允许 restart？本次允许仅最终归位不使用 restart，优先手势；脚本可记录实际最终截图并断言 EN/NORMAL）；覆盖 ABOUT、新安全区、全部屏；`--device --host --tag final` 输出 `evidence/firmware/v0.5/<tag>/`。**先只写脚本+自检**（当前设备 v0.4 无 ABOUT/新转场，不跑全量设备），完成整合刷机后由主代理 follow-up 运行。
- **A9 设计目标 v0.5**：`token_dial/design/polish-v0.5/**` + `docs/polish-v0.5.md`：对 v0.4 实机截图逐屏批判，输出 v0.5 目标图（ABOUT EN/ZH、转场 storyboard 3 帧、视觉精修后的 DETAIL/HUB 或 main 低电/大字对照，至少 5 张）与无障碍/对比度/安全区审计；参考 `design/polish-v0.4/render_targets_v04.py`。
- **A10 UI 资源/无障碍验证器**：新建 `tools/verify_ui_assets.py`（标准库；可跑当前 v0.4 源码）验证：所有固件源码中含非 ASCII 的字面量只在 `av_ui_cjk_strings.txt` 白名单；`av_font_data_cjk.c` 覆盖该表全部非 ASCII 字符与规定字号；`av_theme.h` 关键前景/背景对比度 ≥4.5/3.0；扫描硬编码颜色（Color literal）与 480 安全区常量；输出 JSON+markdown 到 `evidence/polish-v0.5/assets/`。不修改固件；若发现违规只报告并给修复建议。另写 `tools/test_verify_ui_assets.py` 或 `--self-test` 验证检测逻辑（故意坏样本）。
