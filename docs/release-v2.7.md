# Token Dial v2.7.0 发布准备与草稿说明

日期：2027-01-01 · 设备 `4553502d49524953010030eda0f4609e` · app `2.7.0` · WebUI `2.7`

## 1. 已完成（离线）

- ✅ 固件构建与真机安装验证（`evidence/firmware/v2.7/`，`.irisfw` 1,574,567 B，SHA-256 `2420E15C…5D85B2`）。
- ✅ 仓库许可证：根 `LICENSE`（Apache License 2.0，与源码 SPDX 头一致）。
- ✅ 公开项目 README 重写（中文完整说明 + English summary；无相对本地 Markdown 链接，避免官方发布校验失败）。
- ✅ `CHANGELOG.md`（v2.7.0 详细 + v2.6.0 + 历史摘要，7,380 B < 40,000 B 上限）。
- ✅ 发布素材：`release/media/`（`00_cover_16x9.png` 1920×1080、`00_cover_1x1.png` 1600×1600、8 张 v2.7 真机截图；全部只读自真机验证捕获；封面为合成排版，图集本身为真机截图）。
- ✅ 设备展示资源：`release/device/zh-CN` 与 `release/device/en`（prebuilt `display.json` + MIFF/1 字体子集 + 64×64 RGBA icon）。说明：官方 `generate` 模式需要 `freetype-py` + 主机 `libraqm`，本机不可用；改用协议支持的 `prebuilt` 模式，经 Pillow FreeType 生成并已通过官方 `validate_display` 校验。
- ✅ 作者配置：根 `mosaico-ideas.json`（`project.category_id=30 效率工具`、tags、GitHub external_link、9 张 covers、1 个 attachments、zh-CN/en device presentation）。
- ✅ 官方 Agent release ZIP：`release/token-dial-v2.7.0-release.zip`
  - **2,014,845 B**，SHA-256 `8c97883045323a6a7da7f2363989c3957a1a28de613b02f020452e2d31e67f3e`
  - 27 个文件（新增 `docs/assets/badges/` 5 个本地 SVG 徽章并在 README 引用；`website.resources` 已声明）；`mosaico.py project validate` → `{"ok": true, "status": "valid", "version": "2.7.0", "files": 27}`（`release/validation.json`）
  - 注意：本机标准 Python 缺少 `cryptography`；打包时通过独立 shim 目录（`agent_vane_ws/evidence/py-shim`）提供 `cryptography`（不修改系统 Python/仓库）。
  - 官方 CLI `project package` 要求 `--project` 是 ESP-IDF 项目目录；因此使用 staging 容器目录（`agent_vane_ws/evidence/v27-release-authoring`，含最小 CMakeLists + 复制后的发布文件），源文件与配置均来自 `D:\Mosaico\token_dial`。

## 2. 网站发布页前期工作（已执行）

- 页面：https://mosaico.ai/zh-hans/publish?type=software （用户已在浏览器登录账号 **Arno**）。
- 当前表单已填写并点击 **保存草稿**：
  - 标题：`Token Dial · 配额罗盘`
  - 简介 109 字：`ESP-Mosaico 桌面 AI 配额罗盘：显示 Claude Code、Codex、OpenCode 的 5H/WK/30D 剩余额度，LIVE / STALE / DEMO 状态诚实；凭证只留主机，固件离线运行。`
  - 软件分类：`效率工具`
  - GitHub 项目链接：`https://github.com/Arothurk/Agent-Vane`
  - 正文 Markdown：`release/website-body-zh.md`（9,920 字符；含 v2.7 亮点、功能、操作、安装/数据源/待机、验证数据、隐私与诚实边界）
  - 图片 8 张（首张 `00_cover_16x9.png` 自动作为封面）：
    `00_cover_16x9.png`、`01_main_live_5h.png`、`02_detail_pulse.png`、`03_hub.png`、`04_night_dial_full_day.png`、`05_night_dial_lite_night.png`、`06_stale_retention.png`、`07_about.png`
  - 软件附件：`token_dial-system-update.irisfw`（1,574,567 B）
- 服务端响应：`POST /api/v1/projects` → **201 Created**：
  - `id=1072`，`public_id=VxC8ELVvND57`，`status="draft"`，`kind="software"`，`category_id=30`，封面已绑定 `00_cover_16x9.png`，附件列表含 `.irisfw`。
- 未执行/未代用户确认：
  - “加入 ESP-Mosaico 开发者共创计划”授权（checkbox 保持未勾选）
  - 《项目上传及内容审核规则》确认（checkbox 保持未勾选）
  - “提交审核”按钮未点击
  - “允许评论”/“同步到社区”开关保持页面默认（允许评论开、同步社区关）

## 3. 用户需人工完成

1. 在发布页草稿中核对标题、简介、正文、8 张图顺序与 `.irisfw` 附件（可先在页面点击“预览”检查）。
2. 阅读并亲自勾选两项授权/审核规则确认框。
3. 如希望与完整 release ZIP 同步，可另行用官方 CLI 登录后上传草稿：
   `python mosaico.py account login --open-browser` → `python mosaico.py project upload release\token-dial-v2.7.0-release.zip --create --yes --json`
   （当前网站手动草稿已创建 `VxC8ELVvND57`；注意官方 Agent 草稿与网站手动草稿可能属于不同项目记录，不要重复创建/替换未知 public_id，上传前先在网站核对。）
4. 最终点击“提交审核”；平台审核通过后正式发布。
5. 隐私提醒：`evidence/firmware/v2.7/final/v2_agents_live.png` 与 `v2_voice_overlay_sent.png` 含真实 OpenCode 会话标题，**未上传**到发布页；发布附件/后续素材不要公开这两张原图。

## 4. 复现打包命令（离线）

```powershell
# 在 D:\Mosaico\agent_vane_ws 下
$env:PYTHONPATH = 'D:\Mosaico\agent_vane_ws\evidence\py-shim'
python -X utf8 mosaico.py project package `
  --project D:\Mosaico\agent_vane_ws\evidence\v27-release-authoring `
  --bundle D:\Mosaico\token_dial\evidence\firmware\v2.7\build\token_dial-system-update.irisfw `
  --output D:\Mosaico\token_dial\release\token-dial-v2.7.0-release.zip
python -X utf8 mosaico.py project validate D:\Mosaico\token_dial\release\token-dial-v2.7.0-release.zip --json
```

staging 目录由 `token_dial` 的 `mosaico-ideas.json`、`README.md`、`CHANGELOG.md`、`release/{media,device,SHA256SUMS.txt}` 与最小 `CMakeLists.txt` 构成；`project package` 的 `--bundle` 会嵌入 `firmware/app.irisfw`，不改 `.irisfw` 字节。
