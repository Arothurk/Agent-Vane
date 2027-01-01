# Token Dial v2.7.0 发布准备与草稿说明

日期：2027-01-01 · 设备 `4553502d49524953010030eda0f4609e` · app `2.7.0` · WebUI `2.7`

## 1. 已完成（离线）

- 固件构建与真机安装验证（`evidence/firmware/v2.7/`）：
  - `.irisfw` **1,548,356 B**，SHA-256 `26E24B67E6EE2A2370B9B027293F0F58A24E1CA5AE50FF5C4D54FD2A3AC2E419`
  - app bin 2,631,776 B，SHA-256 `F71791869DA755528F62C4FCE2552CFB17CE3FE22982A371029D3C8B841A782A`
  - 最终构建已安装到设备，boot `6968928796630610888`；WebUI 2.7 / app 2.7.0 / `crash_count=0`
  - DETAIL 第三页由 LOG 演示图表改为 `WEEK` 实时本周视图：完全基于当前快照显示本周剩余百分比、10 格分段条、重置倒计时与重置时间；下方两张小卡显示实时 5H 与 30D 剩余和重置时间；底部保留来源与 OBS 更新时间。原 LOG 演示柱状图、演示数据标注和底部隐私条已移除。
  - PULSE 标签为 `消耗速度` / `预计耗尽`；主屏严重提醒为 `留点余量，等重置。`
- 仓库许可证：根 `LICENSE`（Apache License 2.0，与源码 SPDX 头一致）。
- 公开项目 README 重写为图文并茂、先讲清楚“是什么、怎么看、怎么装”的版本（中文主文 + English summary，17,101 字符 / 27,587 B；无相对本地 Markdown 链接，避免官方发布校验失败）。
- `CHANGELOG.md`：v2.7.0 详细记录 + v2.6.0 + 历史摘要（7,907 字符 / 8,029 B，低于 40,000 B 上限），包含最新构建哈希和 WEEK 页面变更。
- 发布素材：`release/media/`（`00_cover_16x9.png` 1920×1080、`00_cover_1x1.png` 1600×1600、`02_detail_pulse.png` 更新为带 WEEK 页签的真机截图、`09_week.png` 为 WEEK 实时本周视图真机截图，另保留 `08_system.png` 等素材）。
  - 16:9 封面为主屏 + 指令舱 + 夜间待机；1:1 封面使用更新后的 PULSE 截图重新生成，说明文字位于图片下方不遮挡截图。
  - 发布 cover 清单 9 张：`00_cover_16x9.png`、`01` 到 `07`、`09_week.png`（`08_system.png` 与 `00_cover_1x1.png` 保留为仓库素材，不放进官方 ZIP 的 cover 清单）。
- 设备展示资源：`release/device/zh-CN`（33,728 B）与 `release/device/en`（17,209 B），prebuilt `display.json` + MIFF/1 字体子集 + 64×64 RGBA icon。设备展示简介为通俗说明：超过 15 秒没有新数据时保留上次读数并标明多久没更新，API 密钥只留在电脑上。
- 作者配置：根 `mosaico-ideas.json`（`project.category_id=30 效率工具`、面向用户搜索的 tags、GitHub external_link、9 张 covers、1 个 attachments、zh-CN/en device presentation）。
- 官方 Agent release ZIP：`release/token-dial-v2.7.0-release.zip`
  - **1,998,417 B**，SHA-256 `50e49e09a31e3f48953eda5999830cb585f4a989bb2123cb0a0c74887b1cd924`
  - 27 个文件（含 5 个本地 SVG 徽章 `docs/assets/badges/`，已在 `website.resources` 声明）
  - `release/SHA256SUMS.txt` 为仓库与构建资产清单：包含未打进 ZIP 的 `00_cover_1x1.png`、`08_system.png` 以及 `token_dial.bin` / `token_dial.elf` 构建哈希记录；ZIP 内只包含 `mosaico-ideas.json` 的 9 张 covers 与 `firmware/app.irisfw`，校验以 ZIP 内 `manifest.json` 和 `release/validation.json` 为准
  - `mosaico.py project validate` → `{"ok": true, "status": "valid", "version": "2.7.0", "files": 27}`（`release/validation.json`）
- 注意：本机标准 Python 缺少 `cryptography`；打包时通过独立 shim 目录（`agent_vane_ws/evidence/py-shim`）提供 `cryptography`（不修改系统 Python/仓库）。
- 官方 CLI `project package` 要求 `--project` 是 ESP-IDF 项目目录；因此使用 staging 容器目录（`agent_vane_ws/evidence/v27-release-authoring`，含最小 CMakeLists + 复制后的发布文件），源文件与配置均来自 `D:\Mosaico\token_dial`。

## 2. 网站发布页前期工作（已执行）

页面：https://mosaico.ai/zh-hans/publish?type=software （用户已登录账号 **Arno**）。

已填写并点击 **保存草稿**，服务端 `POST /api/v1/projects` 创建草稿后，本次更新通过 `PATCH /api/v1/projects/VxC8ELVvND57` 保存成功（HTTP 200）：

- 草稿标识：`id=1072`，`public_id=VxC8ELVvND57`，`status="draft"`，`kind="software"`，`category_id=30`
- 标题：`Token Dial · 配额罗盘`
- 简介（108 字）：`放在桌边的 ESP-Mosaico 配额小仪表：一眼看到 Claude Code、Codex、OpenCode 还剩多少额度、何时重置。超过 15 秒没更新会保留上次读数并提示；API 密钥只留在电脑上，不写入设备。`
- 软件分类：`效率工具`
- GitHub 项目链接：`https://github.com/Arothurk/Agent-Vane`
- 正文 Markdown：`release/website-body-zh.md`（6,939 字符；DETAIL 页签说明改为 PULSE / LEDGER / WEEK，写明 WEEK 为实时本周视图且不保存历史曲线）
- 图片 9 张（按顺序上传，首张 `00_cover_16x9.png` 自动作为封面）：
  `00_cover_16x9.png`、`01_main_live_5h.png`、`02_detail_pulse.png`、`03_hub.png`、`04_night_dial_full_day.png`、`05_night_dial_lite_night.png`、`06_stale_retention.png`、`07_about.png`、`09_week.png`
  - `02_detail_pulse.png` 与 `09_week.png` 为最新真机截图；`08_system.png` 本次不在发布草稿清单内
- 软件附件：`token_dial-system-update.irisfw`（**1,548,356 B**，最终 WEEK 构建，attachment `purpose=software`）
- 服务端保存后的附件字段确认：9 张图片 + 1 个 `software` 附件，封面 URL 已绑定 `00_cover_16x9.png`，正文 6,939 字符，简介 108 字符；更新时间 `2027-01-01T12:25:41`。
- 注意：手动上传的表单附件在草稿里为 `purpose=software`；API 返回的 `iris_firmware_url` 仍为 `null`（由平台审核或官方 CLI 上传链路填充）。如审核时需要正式固件字段，可在提交前核对页面提示，必要时使用官方 CLI 上传 `release/token-dial-v2.7.0-release.zip`。
- 未执行/未代用户确认：
  - “加入 ESP-Mosaico 开发者共创计划”授权（checkbox `coop_consent` 保持未勾选）
  - 《项目上传及内容审核规则》确认（checkbox `content_consent` 保持未勾选）
  - “提交审核”按钮未点击
  - “允许评论”开、“同步到社区”关（保持页面默认）

## 3. 用户需人工完成

1. 在已打开的发布页草稿中核对标题、简介、正文、9 张图片顺序、封面与 `.irisfw` 附件，可先点“预览”检查。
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
