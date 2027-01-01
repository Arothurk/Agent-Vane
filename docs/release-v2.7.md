# Token Dial v2.7.0 发布准备与草稿说明

日期：2027-01-01 · 设备 `4553502d49524953010030eda0f4609e` · app `2.7.0` · WebUI `2.7`

## 1. 已完成（离线）

- 固件构建与真机安装验证（`evidence/firmware/v2.7/`）：
  - `.irisfw` **1,567,544 B**，SHA-256 `77088E5F2FF4B2B4AD38724CFC57491AA258E2BEFFD7B7A7AF25C7BC0694FA57`
  - app bin 2,661,328 B，SHA-256 `B4042FC4C84B3862CC66E082227AA15F0FBA5FFB40AAAC05E3D276A413CBECF4`
  - 文案修订后重新构建并安装到设备，boot `12397241667690677272`；WebUI 2.7 / app 2.7.0 / `crash_count=0`
- 仓库许可证：根 `LICENSE`（Apache License 2.0，与源码 SPDX 头一致）。
- 公开项目 README 重写为图文并茂、先讲清楚“是什么、怎么看、怎么装”的版本（中文主文 + English summary，约 16,261 字符 / 25,868 B；无相对本地 Markdown 链接，避免官方发布校验失败）。
- `CHANGELOG.md`：v2.7.0 详细记录 + v2.6.0 + 历史摘要（7,480 字符 / 7,644 B，低于 40,000 B 上限），包含最新构建哈希和设备文案修订。
- 发布素材：`release/media/`（`00_cover_16x9.png` 1920×1080、`00_cover_1x1.png` 1600×1600、8 张 v2.7 真机截图；封面为合成排版，图集本身为真机截图）。
  - `02_detail_pulse.png` 已替换为文案修订后的真机截图（PULSE 显示“消耗速度 / 预计耗尽”）；
  - 封面文案同步简化（去掉“诚实状态”“凭证只留主机”等内部说法，改为“状态提示”“API 密钥只留电脑”等普通表达）。
- 设备展示资源：`release/device/zh-CN` 与 `release/device/en`（prebuilt `display.json` + MIFF/1 字体子集 + 64×64 RGBA icon）。官方 `generate` 模式需要 `freetype-py` 和主机 `libraqm`，本机不可用；改用协议支持的 `prebuilt` 模式，经 Pillow FreeType 生成并已通过官方 `validate_display` 校验。设备展示简介文案也已改为通俗说明（中文 29,190 B / 英文 16,725 B）。
- 作者配置：根 `mosaico-ideas.json`（`project.category_id=30 效率工具`、tags、GitHub external_link、9 张 covers、1 个 attachments、zh-CN/en device presentation）。
- 官方 Agent release ZIP：`release/token-dial-v2.7.0-release.zip`
  - **2,010,108 B**，SHA-256 `310683cf92aba0f503d8d6916811ba529053ddf2444bd55d2bcc4ad9af22459b`
  - 27 个文件（含 5 个本地 SVG 徽章 `docs/assets/badges/`，已在 `website.resources` 声明）
  - `mosaico.py project validate` → `{"ok": true, "status": "valid", "version": "2.7.0", "files": 27}`（`release/validation.json`）
- 注意：本机标准 Python 缺少 `cryptography`；打包时通过独立 shim 目录（`agent_vane_ws/evidence/py-shim`）提供 `cryptography`（不修改系统 Python/仓库）。
- 官方 CLI `project package` 要求 `--project` 是 ESP-IDF 项目目录；因此使用 staging 容器目录（`agent_vane_ws/evidence/v27-release-authoring`，含最小 CMakeLists + 复制后的发布文件），源文件与配置均来自 `D:\Mosaico\token_dial`。

## 2. 网站发布页前期工作（已执行）

页面：https://mosaico.ai/zh-hans/publish?type=software （用户已登录账号 **Arno**）。

已填写并点击 **保存草稿**，服务端 `POST /api/v1/projects` 创建草稿后，本次更新通过 `PATCH /api/v1/projects/VxC8ELVvND57` 保存成功（HTTP 200）：

- 草稿标识：`id=1072`，`public_id=VxC8ELVvND57`，`status="draft"`，`kind="software"`，`category_id=30`
- 标题：`Token Dial · 配额罗盘`
- 简介（97 字）：`放在桌边的 ESP-Mosaico 配额小仪表：一眼看到 Claude Code、Codex、OpenCode 还剩多少额度、何时重置。数据过期会明确提示；API 密钥只留在电脑上，不写入设备。`
- 软件分类：`效率工具`
- GitHub 项目链接：`https://github.com/Arothurk/Agent-Vane`
- 正文 Markdown：`release/website-body-zh.md`（6,199 字符；重写为通俗说明，技术细节放到开发/验证章节）
- 图片 8 张（按顺序上传，首张 `00_cover_16x9.png` 自动作为封面）：
  `00_cover_16x9.png`、`01_main_live_5h.png`、`02_detail_pulse.png`、`03_hub.png`、`04_night_dial_full_day.png`、`05_night_dial_lite_night.png`、`06_stale_retention.png`、`07_about.png`
  - 其中封面（258,386 B）与 `02_detail_pulse.png`（21,802 B）已替换为最新文件。
- 软件附件：`token_dial-system-update.irisfw`（**1,567,544 B**，最新文案修订构建，attachment `purpose=software`）。
- 服务端保存后的附件字段确认：8 张图片 + 1 个 `software` 附件，封面 URL 已绑定 `00_cover_16x9.png`，正文 6,199 字符，简介 97 字符；更新时间 `2027-01-01T11:16:59`。
- 注意：手动上传的表单附件在草稿里为 `purpose=software`；API 返回的 `iris_firmware_url` 仍为 `null`（由平台审核或官方 CLI 上传链路填充）。如审核时需要正式固件字段，可在提交前核对页面提示，必要时使用官方 CLI 上传 `release/token-dial-v2.7.0-release.zip`。
- 未执行/未代用户确认：
  - “加入 ESP-Mosaico 开发者共创计划”授权（checkbox `coop_consent` 保持未勾选）
  - 《项目上传及内容审核规则》确认（checkbox `content_consent` 保持未勾选）
  - “提交审核”按钮未点击
  - “允许评论”开、“同步到社区”关（保持页面默认）

## 3. 用户需人工完成

1. 在已打开的发布页草稿中核对标题、简介、正文、8 张图片顺序、封面与 `.irisfw` 附件，可先点“预览”检查。
2. 阅读并亲自勾选两项授权/审核规则确认框。
3. 如希望使用完整官方 release ZIP，可另行用官方 CLI 登录后上传：
   `python mosaico.py account login --open-browser` → `python mosaico.py project upload release\token-dial-v2.7.0-release.zip --create --yes --json`
   （当前网站手动草稿已创建 `VxC8ELVvND57`；官方 CLI 草稿与网站手动草稿可能是不同项目记录，不要重复创建或替换未知 `public_id`，上传前先在网站核对。）
4. 最终点击“提交审核”；平台审核通过后正式发布。
5. 隐私提醒：`evidence/firmware/v2.7/final/v2_agents_live.png` 与 `v2_voice_overlay_sent.png` 含真实 OpenCode 会话标题，**未上传**到发布页；发布附件和后续素材不要公开这两张原图。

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
