# S3 · Material FX (`av_draw.c`) — v0.4 预览与自检

Source: `projects/token_dial/components/app_game_runtime/av_draw.c`
(同时补充了 `av_draw.h` 的实现语义注释，函数签名未改；现有图元代码未改动)
Host harness: `C:\Windows\Temp\opencode\av_fx_test\harness_fx.c`（临时，480×480 stub 帧缓冲，
逐像素记录 alpha/重复绘制/越界/alpha=0 调用）。
编译：zig 0.17.1 `cc -std=c11 -Wall -Wextra -Werror -O2`，零警告。
回归：原 v0.3 `av_draw_test/harness.c` 对修改后的 `av_draw.c` 重新编译运行，全部检查通过；
8 张既有测试版与 `evidence/polish-v0.3/draw/*.png` 逐像素完全一致。

## 文件 / 预览

- `gradient-card.png` — 梯度卡片：碳黑卡片 + 顶缘/进度条、信号/警示/青色 alpha 渐变卡片
  （alpha 220→12 等）、钢灰→碳黑卡片、圆角 0/8/17 与 pill 半径样本。
- `glow-cap.png` — glow 多半径：第一行纯 glow（R6/H14 满 alpha、R8/H24 a160、R10/H34 a110、
  R8/H30 a90）；第二行 glow 垫在实心圆点/信号帽下；底部主环 mock 的信号帽 glow（R7/H22 a110）。
- `material-preview.png` — 材质合成预览：表盘环 + 信号帽柔光、顶部状态点 glow、两张渐变仪表卡
  （1px 描边 + 渐变进度条）、警示小帽柔光。

## 实现要点

### `av_draw_round_rect_gradient_v`

- 只用 `av_pixel_bounds(x, y, x+w, y+h)` 裁剪后的包围盒循环；不分配堆、无全局状态。
- 圆角 SDF 与覆盖率与 `av_draw_round_rect_fill` 完全一致（同一 `q`/`m` 公式、`AV_AA_REACH=0.5`），
  `radius` 夹到 `0..min(w,h)/2`（负值→0），圆角与填充同心同边界。
- 逐行预计算：`py = row + 0.5`，`t = clamp((py - y)/h, 0, 1)`，RGB 与 base alpha 按 `t`
  线性插值（`av_round_u8` 四舍五入）；逐像素 `cov = clamp(0.5 - d, 0, 1)`，
  `alpha = clamp(floor(base_a * cov + 0.5), 1..255)`，每像素最多一次 `DrawPixel`；
  `alpha < 1` 直接跳过（不会发出 alpha=0 调用）。
- 颜色只在垂直方向变化（同行 RGB/alpha 恒定）。
- 非有限输入、`w<=0`、`h<=0`、`top.a==bottom.a==0` 直接返回；单端 alpha=0 正常淡入/淡出。

### `av_draw_circle_glow`

- **内部填充：是**。`d <= radius` 为满覆盖实心核心，峰值 alpha 恰为 `color.a`
  （可直接叠在实心圆点/信号帽下，也可单独作为光点）；并带 1px 抗锯齿内缘过渡。
- `radius..halo_radius` 采用二次衰减 `(1-u)^2`，`u = (d - radius)/(halo_radius - radius)`，
  在 `halo_radius` 处值与斜率均为 0；内缘 AA：`solid = clamp(radius + 0.5 - d, 0, 1)`，
  `cov = solid + (1 - solid) * halo`，使很薄的 halo 也平滑。
- 包围盒仅 `cx±halo_radius, cy±halo_radius`（再按既有 `av_pixel_bounds` 裁到 480×480）；
  核心内部用平方距离快路径避免 `sqrtf`，halo 外以 `d² >= halo²` 快速剔除。
- 每像素最多一次 `DrawPixel`；`alpha = clamp(floor(color.a * cov + 0.5), 0..color.a)`，
  永不超过 `color.a`，`<1` 跳过。
- `halo_radius <= radius`（含 0/负值，以及亚像素差 ≤1e-4）退化为
  `av_draw_disc(cx, cy, radius, color)`，像素与调用次数完全一致（安全路径）。
- `radius == 0` 且 `halo_radius > 0` 合法（中心峰值为 `color.a` 的纯径向光晕）。
- `radius < 0`、任一参数 NaN/Inf、`color.a == 0` 为空操作。

## 自检结果（全部 PASS）

| 用例 | 实测 | 期望 / 参考 |
| --- | --- | --- |
| gradient 120×48 r20 opaque | 面积 5416.35，AA partial 120 px，DrawPixel 5464 | 圆角矩形面积 5416.64；fill 调用 5464，hash 完全一致 |
| gradient 常量 alpha=128（分数坐标/尺寸） | DrawPixel 3763，max alpha 128 | 与 `round_rect_fill` hash 完全一致 |
| gradient 半径 clamp（r=999）与负半径 | 像素 hash | 与同参数 `round_rect_fill` 完全一致 |
| gradient RGB 插值（80×80） | 各像素中心行 | 与线性插值 ±1 LSB，R 单调降 / B 单调升，行内无水平变化 |
| gradient alpha 插值 255→128 | 各行 | 与线性插值 ±1 LSB，单调 |
| gradient r20 圆角 | 角点 (101,101).a=0，顶边中点为 255，内部 255 | 角外不绘制，内部满覆盖 |
| gradient 100×80 alpha 255→0 | 面积 4000.00，DrawPixel 8000，max alpha 253 | 线性积分 4000.00；顶行中心 t=0.5/80 → ~253 |
| gradient 超大矩形(-1000,-1000,3000²) | 调用 230400 = 480×480，面积 230400.0，oob=0 | 裁剪到屏幕且每像素一次 |
| glow R20 H60 a255 | 面积 3768.97，partial 9388，calls 10660（bbox 14400），max 255 | 解析 πR²+πw(4R+w)/6 = 3769.91（-0.025%） |
| glow 像素场参考比对 | 全屏 0 处不匹配 | 独立 double 二次模型完全一致 |
| glow 径向平滑 | 沿射线最大相邻 Δalpha=13，单调不增 | 理论最大斜率 2·255/(H-R)=12.75/px |
| glow alpha=100 | max alpha=100，面积比 0.3922 | 100/255 = 0.3922（alpha 上限=color.a） |
| glow halo<=radius | halo==R / <R / =0 均与 `av_draw_disc` hash+调用数一致 | 退化实心 AA 圆 |
| glow R0 H24 a255 | 面积 301.61，中心 255，calls 1649 | πH²/6 = 301.59 |
| glow 薄 halo H=R+0.2 | 参考场 0 处不匹配，核心满 | 合法、无越界 |
| glow 大 halo R10 H10000 | 调用 230400 = 全屏一次，oob=0 | 仅占满屏一次 |
| 预览版 DrawPixel | gradient-card 198,726；glow-cap 33,268；material-preview 96,042 | 全部 oob=0、无 alpha=0、单图元无重复像素 |

边界/安全：gradient `w/h<=0`、双端 alpha=0、`x/y/w/h/radius` 为 NaN/Inf → 0 调用；
glow `color.a=0`、`cx/cy/radius/halo_radius` 为 NaN/Inf、`radius<0`、`R=0/H=0` → 0 调用；
越界图形 0 调用、部分出屏裁剪无越界；两个 API 重复调用 hash 一致（确定性）。
所有测试+预览累计 `DrawPixel`：0 次越界、0 次 alpha=0、每个图元单次调用内 0 重复像素。

## 性能（host, zig cc -O2，`clock()` 均值）

| 调用 | 耗时 |
| --- | --- |
| gradient 卡片 400×80 r16（不透明碳黑渐变） | 0.206 ms/call（多次运行 0.19–0.21） |
| gradient alpha 卡片 208×140 r16（a220→8） | 0.250 ms/call（0.24–0.27） |
| glow 信号帽 R8 H24 a120 | 0.028 ms/call（0.027–0.030） |
| glow R20 H60 a255 | 0.112 ms/call（0.108–0.116） |

既有图元回归（原 harness）：main-mimic 0.365 ms/frame、over+hatch 0.580 ms/frame、
dashed thick 0.545 ms/frame，与 v0.3 宿主测量同量级；8 张测试版像素完全一致。

## 限制 / 说明

- 以上为桌面 host 测量，未运行共享固件 build/设备（按分工要求）；ESP32-S31 上绝对耗时待整合后验证。
- 沿用以像素中心 SDF 解析覆盖的 v0.3 约定（`clamp(0.5 - d, 0, 1)`），不是超采样或面积卷积。
- gradient 只做垂直渐变；glow 保持单一 RGB，只调制 alpha。
- 无堆分配、无全局可变状态；裁剪只按 480×480 帧缓冲及图元自身包围盒。
