# Token Dial v0.9（Refined Display + Control Settings + Local Console）实拍/对比

2026-12-22 · 设备 `0.9.0` 实拍。PNG 原始来源 `evidence/firmware/v0.9/final/`（`qa_v09.py --device --tag final`，61/61）与 `evidence/firmware/v0.9/device/`（WebUI 真实链路）。

## 文件

| 文件 | 内容 |
| --- | --- |
| `v09_screens_sheet.png` | 9 屏总览：MAIN DEMO 5H、DISPLAY 6 行设置、CYAN 主题主屏、AMBER+30D off 主屏、AMBER LEDGER、SYSTEM 5 行设置、ABOUT v0.9、真实 OpenCode LIVE 5H/30D |
| `compare_v08_vs_v09.png` | 左 v0.8 / 右 v0.9：MAIN DEMO、HUB、SYSTEM 子页、ABOUT、LIVE 5H、LIVE 30D |
| `webui_local_console.png` | 本机 Web 控制台真实浏览器整页截图（1440×2054）：LIVE/ONLINE/RUNNING、AMBER 自定义已应用到设备、实时 SVG 预览+真实 480 设备截图、三窗口数据、远程控制、推送服务、活动日志 |
| `v09_*_480.png` | 17 张 480×480 真机原图（主屏/设置/详情/HUB/ABOUT/LIVE/停服 DEMO） |

## 关键变化

1. **设置页可见控件**：开关胶囊、数值进度条+`−`/`+`、枚举胶囊+左右 chevron、只读弱化；DISPLAY 6 行 / SYSTEM 5 行 / 其它页动态行高；live hit-test 与控件区域一致（x≥300 加、250..299 减、toggle 任意点切换）。
2. **主题强调色**：`Accent` 5 档（SIGNAL/CYAN/AMBER/VIOLET/CORAL）应用到 MAIN 环帽/指示点、DETAIL tab/卡片/进度条、HUB 选中态、ABOUT 竖条；顶栏 LIVE/DEMO 语义色和 WARN/CRIT/OVER 状态色保持固定。
3. **可控显示内容**：`30D window` 开关（关闭后 lens 只 5H/WK、只画 2 点）；`Default window` 开机/重置应用；PULSE 新增 `LIVE · Ns` / `DEMO SAMPLE` 新鲜度。
4. **本机 Web 控制台**：离线、回环绑定、无外链；实时快照/设备截图/远程切 lens 与页面/编辑全部 16 项偏好+预设/启停自己的 push_service。截图对应真实操作：AMBER 应用成功、设备 480 采集显示琥珀帽、Reset Defaults 恢复默认。
5. **远程 RPC 与持久化**：`0x2001/2` SET_PREFS（AVC1 24B）、`/3` GET_PREFS、`/4` ACTION（4B）；NVS v2 32B 兼容 v1；重启后 GET 确认默认偏好持久化。
