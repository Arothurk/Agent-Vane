# Token Dial v2.7 — Mosaico 软件发布准备调研报告

- 调研日期：2027-01-01
- 范围：只读调研；未登录 mosaico.ai、未上传/提交表单、未修改公开仓库 `D:\Mosaico\token_dial`、未改生产代码、未调用设备。
- 输出位置：`D:\Mosaico\agent_vane_ws\evidence\v27-agents\publish-requirements.md`

## 0. 结论摘要（TL;DR）

1. 官方软件发布有两条路径：
   - **推荐 / Agent 路径**：本地用 `python mosaico.py project package` 打出一个不可变 **release ZIP**（根 `manifest.json` + `.irisfw` + README/CHANGELOG/封面/附件 + zh-CN/en 设备展示资源），`project validate` 全量校验，`account login` 后 `project upload --create/--update` 通过 Agent API 创建/替换**草稿**；随后必须登录网站人工核对并**提交审核**。
   - **网站手动路径**：登录 `https://mosaico.ai/zh-hans/publish?type=software`，填写标题、简介、软件分类、GitHub 链接、图片/视频、正文、软件附件（必填至少一个文件，通常为 `.irisfw`），勾选两项同意，保存草稿/提交审核。当前页面代码里**没有**许可证、难度、标签、版本号、独立设备中英文名称/描述字段。
2. 当前站点 `GET https://mosaico.ai/api/v1/categories?group=software` 返回 5 个软件分类：`25 摄像应用 Camera`、`29 感知交互 Interaction`、`26 游戏娱乐 Games`、`27 智能家居 Smart Home`、`30 效率工具 Tools`。Token Dial 建议选 **`category_id = 30`（效率工具 / Tools）**；该字段是 `mosaico-ideas.json` 的 `project.category_id`，也是网站草稿的“软件分类”。
3. 网站当前“软件”发布表单要点：标题必填 ≤200 字符；简介选填 ≤500 字符；正文必填（Markdown 或富文本）；软件附件必填 ≥1 个（`.irisfw` 提示需基于 Vibe Mode v0.2+）；图片/视频可多选，**首张非视频图片为封面**，前端接受 JPG/PNG/WebP + MP4/WebM/MOV，单文件 ≤50 MiB（前端限制；服务器可能另有数量限制）；必须勾选“开发者共创计划授权”与《项目上传及内容审核规则》同意，才能提交审核。
4. 本地工具链/文档里的 release ZIP 约束更严格：原始 ZIP ≤100 MiB、解压后 ≤100 MiB、≤164 个普通文件/≤512 个 ZIP 条目、`.irisfw` ≤32 MiB、封面 0–9 张且每张单帧图片 ≤10 MiB/1–4096 px/推荐 16:9、README ≤100000 字符且 ≤400000 字节、CHANGELOG ≤10000 字符且 ≤40000 字节、设备展示必须含 zh-CN 与 en 两套（名称 ≤128 UTF-8 字节、描述 ≤512 字节、图标必须 64×64 RGBA PNG ≤64 KiB）、`mosaico-ideas.json` 不得包含旧 `categories`/`license` 字段。
5. Token Dial 当前可复用：v2.6 `.irisfw`（`D:\Mosaico\token_dial\evidence\firmware\v2.6\build\token_dial-system-update.irisfw`，1,572,158 B，sha256 已核对 `0d8afa25...62c7`）、64×64 品牌图标 `design/brand/icon-64.png`（2465 B，8-bit RGBA 非隔行，符合成图标约束）、OFL 字体（`assets/fonts/`）、v2.6 实机截图（480×480 等）、设计原型截图（1440×900，但属于设计稿）、公开 GitHub 仓库 `https://github.com/Arothurk/Agent-Vane`。
6. 主要缺口：v2.7 固件尚未构建/升版本；全工作区**没有 `mosaico-ideas.json`**；没有 release ZIP、没有 `website/` 打包目录、没有 `CHANGELOG.md`、仓库根目录**没有 LICENSE**（仅字体 OFL 文本）；仓库 README 仍是 v0.2.0 设计交付包（54,010 字符/78,596 字节，内容过时，需为 v2.7 重写/替代）；尚无中英文设备名称/描述与网站简介草稿；尚未做账号登录/草稿 `public_id`。离线可完成全部“材料+打包+校验”，登录授权、网站核对、提交审核及审核结果必须由人工在浏览器完成。

---

## 1. 来源引用与原文要点

### 1.1 本地官方发布协议与工具文档

| 来源 | 关键原文要点 |
| --- | --- |
| `D:\Mosaico\agent_vane_ws\submodule\esp-mosaico-utils\mosaico-tools\docs\ideas-file-release\README.md` | 上传**一个 ZIP**，根 `manifest.json` 描述完整不可变文件集合；固件保持 `.irisfw`。上传只创建 draft，不含设备、不提审、不发布。`project package`/`validate`/`upload` 各自职责；上传永不重新生成资源。项目元数据 `project.title` 1–200 Unicode 字符必填；`content_type` 可选 hardware/software（省略默认 software）；`category_id` Python API 省略但 **CLI upload 必填**；`boards` ≤2（camera/ethernet/battery）；`tags` ≤20 个、每个 1–50 字符；`external_links` ≤10 条，`label` 1–120 字符、`url` 1–2048 字符 HTTP/HTTPS、`platform` 为 github/oshwhub/makerworld/other。**没有 categories 或 license 字段**。 |
| 同上（容量/文件规则） | 上传根 `manifest.json` ≤64 KiB；原始上传 ZIP ≤100 MiB；外层解压集合（含根）≤100 MiB；≤164 个普通文件（含根）、≤512 个 ZIP 条目（含可选目录）；`.irisfw` ≤32 MiB、内部解压总计 ≤32 MiB、≤16 members；设备完整集合 ≤32 MiB/≤32 文件；普通固件组件 2–8 个、每个 ≤16 MiB；每语言 display+fonts+icon ≤1 MiB（双语 ≤2 MiB）；单个 `display.json` ≤32 KiB；设备图标固定 **64×64 px RGBA PNG，≤64 KiB**（8-bit/channel、非隔行、非动画、拒绝 APNG；允许透明）。网站封面 0–9 张，单帧 JPEG/PNG/GIF/WebP，每维 1–4096 px，1 B–10 MiB，数组顺序即展示顺序，建议 16:9；其他网站图片同格式限制；GIF 必须单帧、拒绝 APNG/动态 WebP。 |
| 同上（网站文本） | `readme` 恰好 1 个：非空 UTF-8 Markdown，≤100000 字符且 ≤400000 字节；`changelog` 可选 1 个：非空 UTF-8 Markdown，≤10000 字符且 ≤40000 字节；`resources` ≤100 个（非图片 ≤20 MiB；图片 ≤10 MiB；必须被 README/CHANGELOG 实际引用）；`attachments` ≤20 个（可下载文件，非图片 ≤20 MiB、图片 ≤10 MiB）；Markdown 本地链接相对 Markdown 文件解析、必须命中已声明文件且不得逃逸（`..`）、不得有 query/百分号编码；外部链接允许但要渲染时加载的图片依赖必须打包。 |
| 同上（设备展示） | 必须同时有 `zh-CN` 与 `en` 两个 presentation，`profile` 固定 `esp-mosaico/v2`，`default_locale` 为 zh-CN 或 en；展示路径固定 `device/zh-CN/display.json` 与 `device/en/display.json`，`locale` 必须等于目录；每个 display 由 `mosaico-ideas/display/1` 独占定义 name/description/fonts/icon，不复制到根；assets 恰好覆盖引用的 1–2 个 MIFF/1 字体 + 可选 PNG，共 1–3 个，必须同目录；`name.text` 非空 ≤128 UTF-8 字节，`description.text` 可为空 ≤512 字节，换行是唯一允许的控制字符；图标空字符串表示无图标。`default generated` 模式与 `prebuilt` 高级模式不能在同一语言混用；默认生成模式作者提供 name/description/font/可选源图标，工具生成 display、字形子集、归一化图标并全量校验。 |
| 同上（固件内容） | 普通 Idea `.irisfw` 保持 `esp-iris-system-update/0.2`：`manifest.release` 1–64 ASCII 字符，首字符字母/数字，后续字母数字 `. _ + -`；目标 ESP32-S31 `chip_id=32`，Flash 大小 4096 倍数且 ≤32 MiB 并匹配设备；组件 2–8 个：第一个且仅一个 `partition_table`（offset `0x8000`，size 4096，digest=`target_layout_sha256`），恰好一个 application（offset `0x210000`），其余只能是 data；flags 缺省或 0；ABI 2/layout 5；禁止 bootloader/Vibe/sysmeta/identity/credentials/受保护 NVS；内部 ZIP 仅 STORED/DEFLATED、无目录/重复/链接/未声明成员；保留 unsigned 普通 Idea 子集，**拒绝签名/`manifest.sig`**。 |
| 同上（上传 API 与错误） | Create draft: `POST /api/v1/agent/projects` (201 ProjectDetail)；Replace unsubmitted draft: `PATCH /api/v1/agent/projects/{public_id}` (200)；Bearer token；唯一的 multipart 文件字段名 `release`，其内容是完整 ZIP；响应至少含 `public_id` 与 `status=draft`，六位码可为 null；不发送 URL/version/APP code/device identity。写请求**不自动重试**；丢失响应先查网站，不要盲目重复创建。409 `VERSION_ALREADY_PUBLISHED` 表示云端已发布相同 application + Iris `manifest.release`，必须改实际版本并重建。错误：`invalid_release` 400、`invalid_category` 400（re-fetch 分类、改正 `category_id` 重新打包）、401/403、413、409。 |
| `...\docs\ideas-file-release\publishing.md` | 安装 host 依赖 `pip install -r mosaico-tools/requirements-ideas.txt`；生成 display 还需 FreeType/libraqm 运行时。上传前 `GET https://mosaico.ai/api/v1/categories?group=software`，按 `name/name_en` 选 ID 写入 `mosaico-ideas.json` 的 `project.category_id`（不能猜 ID）。配置示例字段：`schema: mosaico-ideas/project-release/1`、`project{title,content_type,category_id}`、`firmware`、`website{readme,covers}`、`device{default_locale,presentations{zh-CN:{name,description,font,icon}, en:{...}}}`。不要提供 `categories` 或 `license`。命令：`project package --project ... --output ...`、`project validate ... --json`、`account login`、`project upload ... --create --yes --json`、`--update PUBLIC_ID --yes --json`。 |
| `...\docs\ideas-file-release\testing.md` | 本地测试服务器：Python 3.10+、FreeType/libraqm，装 `requirements-ideas.txt` 与 ESP-Iris `requirements.txt`；测试 token 通过环境变量 `MAKER_SPARK_TOKEN` 传，不入命令行/包/日志；测试上传默认草稿、设备 GET 返回 404，测试管理员显式 `publish PUBLIC_ID --author "..."` 才分配 `app_number`/`release_id`。生产上传需真实分类 ID。提醒当前 Vibe Mode 客户端需要匹配 `author` 字段支持才能接收新 release（该协议文档记录的现状）。 |
| `...\docs\ideas-file-release\preview-response.md` | 发布后设备输入六位码，一次 `GET /api/v1/ideas/{code}/manifest.json?...&locale=...`（`Accept: multipart/related`）返回完整预览（root、firmware manifest、当前语言 display/fonts/icon，4–6 parts），确认后才下载固件组件和另一语言资源；`author` 为显示名称、新 release 必填、冻结进 root；预览响应 root ≤64 KiB、firmware manifest ≤3072 B、单语言资源 ≤1 MiB、总 body ≤1,128,280 B。上传 ZIP 永远不下发给设备。 |
| `...\skills\mosaico-ideas-upload\SKILL.md` | 用 consuming workspace 的 `mosaico.py`；`project package` 只打离线不可变 ZIP；`project validate` 独立复查；`project upload` 只读已有 ZIP，不构建/不生成资源，没有 `--skip-build`/`--version` 等选项。**Upload 成功只是保存草稿；review 和 publication 在网站完成**。记录 `public_id`、`status: draft`、本地版本与 archive SHA-256；六位码/APP ID 由云端生成。草稿可多次 PATCH 替换；已发布版本冲突时改实际版本重建，不要切换项目或自动改包版本。图标/描述缺失不是上传错误（best-effort），不得虚构功能或测试结果。 |
| `...\references\metadata.md` | `mosaico-ideas.json` 是打包输入；输出 ZIP 根为 `mosaico-ideas/release/1`，内部 `.irisfw` 为 `esp-iris-system-update/0.2`。设备名称区域 328×84、描述区域 416×176，实际字形像素必须放得下。源图标可单帧 JPEG/PNG/GIF/WebP ≤10 MiB ≤4096 px，打包器等比缩放 + 透明居中填充为 64×64 RGBA PNG；两语言可共用同一源文件。网站标题/README/另一语言文本不能作为自动 fallback。 |
| `...\references\upload.md` | 服务器是 HTTPS Origin（不含 `/api/v1`）；优先级 `--server` > `MOSAICO_IDEAS_SERVER` > `MAKER_SPARK_SERVER` > `https://mosaico.ai`。命令：`account status`、`account login --open-browser`、`project upload ... --create/--update ...`；`MAKER_SPARK_TOKEN` 优先于私有存储 token；私有凭据在 `state_root("esp-mosaico")/0.2/mosaico-ideas/<server-hash>/`。`--create`/`--update` 必须显式；`--json` 不是 dry-run；`public_id` 是服务器项目 ID 而非六位 APP code。 |
| `...\references\bundle.md` | 先构建应用的 `system-update-bundle`：`python "$IDF_PATH/tools/idf.py" -C "$PROJECT" -B "$PROJECT/build" -D "ESP_IRIS_PYTHON=$IRIS_PYTHON" system-update-bundle`，再 `project package --project "$PROJECT" --bundle "$BUNDLE" --output "$RELEASE_ZIP"`。`project package`/`upload` 不构建固件；`iris system-update` 写设备，不是打包命令。资源仅在显式声明时打包；不要生成全 FF 镜像凑文件。 |
| `D:\Mosaico\agent_vane_ws\submodule\esp-mosaico-utils\mosaico-tools\tools\mosaico_cli\ideas_release.py` | 实现确认：ZIP 必须含根 `manifest.json` 且文件集合与声明逐一完全一致；所有引用做 size/SHA-256 校验；Markdown 解析（commonmark）时 `<img src>` 等嵌入资源必须本地已声明，禁止 `srcset`，禁止百分号编码/query/越界；`resources` 必须被 README/CHANGELOG 引用，否则报 `Unused website resource`；covers 与所有图片都执行 `image_check`；每语言 display 总大小 ≤1 MiB、图标/字形像素越界校验；device release 预留 author 最大 JSON 转义长度（128 字符 × 6 字节）。 |
| `D:\Mosaico\agent_vane_ws\mosaico.py` CLI 实测帮助 | 顶层命令 `{project,game,account,iris,doctor,recover}`；`project {sim,package,validate,upload,init}`；`project package --project --bundle --output`；`project validate <package> --json`；`project upload <package> [--create|--update PUBLIC_ID] [--server] [--ca-file] [--yes] --json`；`account {login,status,logout}`，`account login --server --open-browser`；全局 `--json`/`--verbose`/`--workspace`。确认 CLI 无单独的 review/submit/publish 命令。 |

### 1.2 官方网页与前端代码

| 来源 | 关键内容 |
| --- | --- |
| `https://mosaico.ai/zh-hans/publish?type=software`（原始 HTML 已存 `D:\Mosaico\agent_vane_ws\evidence\mosaico-publish-raw.html`） | 页面为 Next.js 客户端渲染。未登录时页面逻辑调用 `openLogin()`，并在缺少 `type`/`code` 时 `replace("/")`；`type=software` 只有登录后才渲染发布表单。i18n `editor` 命名空间确认字段文案（见下）。 |
| 前端 JS chunk `/_next/static/chunks/app/%5Blocale%5D/publish/page-cb2fdcedfaa1a95c.js`（已下载分析） | 确认当前软件发布表单真实字段列表、必填/长度限制、媒体类型/大小、上传/保存/提交/预览/放弃更新 API 调用与同意勾选。 |
| `https://mosaico.ai/zh-hans/guide/develop`（官方《新手快速上手 · 开发 IDEA》） | 发布前“请准备好应用名称、封面、介绍等信息”。Agent 上传步骤：注册并登录 mosaico.ai IDEA 中心 → 让 Agent 准备/检查发布信息、构建检查 `.irisfw`、登录后创建草稿 → 用户在浏览器输入授权码完成授权 → 在“个人主页”查看草稿 → 确认无误后**手动提交审核**。手动上传步骤：点网站顶部“发布”→选择“软件”分类→填写 IDEA 信息、上传 `.irisfw` 文件→保存草稿、提交审核→审核通过后在软件栏目公开展示。 |
| `https://mosaico.ai/api/v1/legal/upload-rules` | 《项目上传及内容审核规则》V1.0（生效 2026-10-20）。要求：上传内容（名称、描述、代码、图片、音视频、文件、数据等）遵守法律法规；禁止违法/血腥暴力/恐怖/犯罪/仇恨歧视/骚扰威胁诽谤/侵犯隐私/危害公共安全或公序良俗；**禁止涉及国家版图、国界、主权或领土争议等敏感地图及相关内容**，禁止国家秘密、非法公开地理信息等；禁止侵犯第三方知识产权，需确保拥有上传、公开展示与分享所需权利/许可/授权及个人信息合法依据。审核可为人工 + 自动化工具；违规可拒绝发布、限制展示、隐藏或删除；提供反馈/申诉渠道。 |
| `https://mosaico.ai/api/v1/categories?group=software`（实测 2027-01-01，无需认证） | `[{"id":25,"name":"摄像应用","name_en":"Camera"},{"id":29,"name":"感知交互","name_en":"Interaction"},{"id":26,"name":"游戏娱乐","name_en":"Games"},{"id":27,"name":"智能家居","name_en":"Smart Home"},{"id":30,"name":"效率工具","name_en":"Tools"}]`，均 `is_active:true`。 |
| 前端 API 函数（同 page chunk） | 网站前端调用：`POST /api/v1/projects`（创建草稿）、`PATCH /api/v1/projects/{public_id}`（更新草稿/已发布修改）、`POST /api/v1/projects/{public_id}/submit`（提交审核）、`POST /api/v1/projects/{public_id}/discard-revision`（放弃待审更新）、`GET /api/v1/projects/{id}?preview=1`（编辑/预览加载）、`GET /api/v1/categories?group=...`、`POST /api/v1/upload`（multipart `purpose`+`file`，图片/媒体/附件等）。登录支持邮箱验证码/密码、OTP、Bearer token；本站前端默认 API origin `https://mosaico.ai/api/v1`。 |

---

## 2. 发布路径总览与边界

### 2.1 两条入口，最终都进入同一草稿/审核流

```text
[离线] 构建 v2.7 .irisfw
   └─ 准备 mosaico-ideas.json + website/ + assets/ + device 文案/图标
        └─ python mosaico.py project package / validate   （离线）
             └─ [需人工授权] python mosaico.py account login --open-browser
                  └─ python mosaico.py project upload ... --create/--update  → 云端 draft(public_id)
                       └─ [必须登录网站人工] 核对草稿/补简介等 → 勾选同意 → 提交审核
                            └─ 平台审核（人工/自动）→ 通过发布 / 拒绝给理由 → 修改重提
```

或直接走网站手动表单：登录后 `/zh-hans/publish?type=software` 填写并上传 `.irisfw`，保存草稿→提交审核。但本地协议文档与 skill 的完整中英文设备展示、封面/README/CHANGELOG、严格校验都在 Agent release ZIP 路径；**建议主路径走 CLI 打包 + 上传草稿，网站只做核对与提审**。

### 2.2 离线可完成 vs 必须登录/人工

| 阶段 | 是否离线 | 说明 |
| --- | --- | --- |
| v2.7 版本号、固件构建 `.irisfw` | ✅ 离线（需本机 ESP-IDF 环境与设备验证另计） | 改实际版本源并重建；不要手改 ZIP/manifest 冒充新版本。 |
| 中英文设备名称/描述、图标、字体、README、CHANGELOG、封面/媒体、`mosaico-ideas.json` | ✅ 离线 | 全部可离线准备并用 `project package`/`validate` 校验。 |
| 分类获取 | ✅ 公开 GET（无需登录） | 已取到真实 ID；不要猜。 |
| 本地打包/校验/host 测试 | ✅ 离线 | 需安装 Python 依赖与 FreeType/libraqm（仅生成 display 时需要）。 |
| `account login` 浏览器授权 | ❌ 必须人工 | device-code/browser 流程；不要自动尝试或代填凭据。 |
| 上传草稿 (`project upload`) | ⚠️ 需已登录 token | 可在获得授权后由 Agent 执行；**不自动重试**；丢失响应先查网站。 |
| 网站核对、填简介/分类/GitHub/封面/附件、勾选同意、提交审核 | ❌ 必须登录人工 | 不要代替用户点击提交/同意。 |
| 审核结果、公开页面验证、六位码/设备码预览 | ❌ 网站/平台侧 | 审核通过后才有公开页面与设备可下载 release；草稿不能凭码设备预览。 |

---

## 3. 网站“Software”发布表单字段清单（当前前端代码还原）

来源：publish page chunk + i18n `editor`/`upload` 消息 + `/legal/upload-rules`。**未登录无法看到表单，以下由 JS/i18n 反推，提交前仍应在真实登录态下核对。**

| 字段（前端 form name） | 界面标签 / 文案 | 必填 | 限制与行为（前端实测代码） | Token Dial 建议填写策略 |
| --- | --- | --- | --- | --- |
| `title` | 标题 / placeholder“项目标题” | ✅ 必填 | `maxLength: 200`；为空时提示“标题必填”并阻止保存/提交 | 建议：`Token Dial — ESP-Mosaico 配额罗盘` 或中英结合、≤50 字；与设备展示名/仓库名保持可识别。 |
| `summary` | 简介 / placeholder“用一小段话介绍你的内容” | ❌ 选填 | Textarea 4 行，`maxLength: 500`，显示计数 | 准备 1–3 句中文简介（≤500 字符），说明“把 AI 编程配额/Agent 状态做成 ESP-Mosaico 桌面硬件仪表，支持离线 Standby/NIGHT DIAL、双语、语音/触控”等真实功能；不要夸大/虚构测试。Agent release 元数据里无 summary 字段，可在网站草稿中手填。 |
| `category_id` | 软件分类 / placeholder“选择分类” | ✅ 必填 | Select，可选项来自 `GET /api/v1/categories?group=software`；无默认值 | 选 **`30` 效率工具 (Tools)**。Agent 配置写入 `project.category_id=30`；替换草稿 PATCH 会整体替换元数据，必须始终带分类。 |
| `github_url` | GitHub 项目链接 / placeholder“粘贴项目链接” | ❌ 选填 | 文本输入（前端无长度校验；建议真实可访问 HTTPS URL） | 填 `https://github.com/Arothurk/Agent-Vane`。该仓库目前 public（见 `evidence/release/github-push.json`），但 README 仍是 v0.2 设计包，发布前应更新或至少确保链接内容不误导。Agent 配置可用 `project.external_links`（platform=`github`）承载，同时在网站草稿核对 `github_url`。 |
| `attach_images`（图片/视频） | 图片；按钮“添加图片/视频”；提示“支持图片和视频，可拖拽调整顺序，第一张图片将作为封面。” | ❌ 选填（代码无必填校验） | 文件 input `multiple`，`accept="image/jpeg,image/png,image/webp,video/mp4,video/webm,video/quicktime"`；前端校验类型 + 单文件 `size <= 50 MiB`（0x3200000 字节；错误提示 `文件需小于 {mb} MB`，实际调用 mb:50）；拖拽排序；行上第一项非视频项显示“封面”徽标；`sensitiveNotice` 提示禁止敏感地图/地理信息。前端代码未见数量上限（服务器可能限制）。 | **至少准备 1 张 16:9 实机封面** + 3–5 张实机/场景图（真实 v2.7 设备画面；需新导出可放视频 15–30s 演示）。网站图可为 JPG/PNG/WebP，单张 ≤50 MiB；但若同时走 CLI release ZIP，封面需另按 ZIP 约束（≤9 张、单帧、≤10 MiB、≤4096 px、仅图片）准备一套 `web/` 资源。不要把旧设计原型图当作实机图；若用设计稿需明确标注。 |
| `content`（`{editor_mode, content_md}`） | 正文 / placeholder“用 Markdown 编写项目详情…” | ✅ 必填 | 可在 `Markdown` / `富文本` 间切换；Markdown 为 12 行 Textarea；富文本为异步加载编辑器；校验 `content_md` 去掉空 `<p><br></p>` 后非空，否则“标题必填/该字段为必填项”拦截 | 推荐 **Markdown**（可复现、可同步进 release ZIP 的 `README.md`）。内容建议：真实功能亮点、支持硬件/版本要求（ESP-Mosaico、Vibe Mode 0.2+）、安装/使用步骤、双语/离线说明、已知限制、开源许可/字体致谢、仓库链接。不要写未验证的兼容性/性能数据。 |
| `attach_software`（软件附件） | 软件附件；按钮“添加软件包”；提示“可以上传一个或多个文件。”；notice“若上传 .irisfw 附件，请基于 Vibe Mode v0.2 以上版本开发” | ✅ 必填（至少 1 个文件，`attachmentRequired: 请至少上传一个文件`） | 文件 input `multiple`，**无 accept 限制**；上传到 `/upload` `purpose=attachment`；列表可移除；显示文件名 | 手动路径上传 v2.7 的 `.irisfw`（可同时附源码包 zip/说明，但注意版本对应）。CLI 路径的 release ZIP 包含 `.irisfw`，上传草稿后应在网站检查“软件附件”是否正确显示当前 v2.7 `.irisfw`；若草稿缺失需补传或排查。**不要上传明文密钥/token/内部证据或超范围文件**。 |
| `attach_hardware` / `attach_general` | 硬件资料 / 附件 | — | 仅 Hardware/完整项目/社区帖子使用；当前 Software 表单不显示 | 不需要。 |
| `coop_consent` | 我同意加入“ESP-Mosaico 开发者共创计划”，并授权乐鑫在其官方平台展示我公开发布的项目及用户名/昵称、头像等。 | ✅ 必勾选（validator 不勾选报 `consentRequired`） | Switch/Checkbox，默认 false；是**提交审核**硬门槛 | 必须由用户本人在网站勾选；准备阶段可先向用户确认是否同意该授权文案。 |
| `content_consent` | 我已阅读并理解《项目上传及内容审核规则》，同意遵守该规则，并确认本次上传的项目及相关内容符合相应要求。 | ✅ 必勾选（`contentConsentRequired`） | 链接 `/legal/upload-rules`（新标签打开）；默认 false | 必须由用户本人勾选。提前检查内容不含敏感地图/领土争议、无侵权素材/未授权字体图片、无隐私/密钥。字体均为 OFL，仍需保留许可文本；品牌图标原创（见 evidence/brand/checks.json 原创性记录）。 |
| `allow_comments` | 允许评论 | ❌ 选填开关 | 默认 **true** | 默认即可；如不希望社区评论可手动关闭。 |
| `sync_to_community` | 发布通过后自动同步到社区（提示：审核通过后，将在“创作者故事”自动生成一条分享） | ❌ 选填开关 | 仅 Hardware/Software 显示；默认 **false** | 建议保持默认关闭，除非用户明确希望同步到社区“创作者故事”。 |
| 其他 | 难度 (`difficulty`)、开源协议 (`license`)、关联作品 (`related_project_id`)、标签 (`tags`)、版本号 | 当前 Software 表单**不渲染** | i18n 中仍存在 `license/difficulty` 等旧文案与后端常量（MIT/Apache-2.0/GPL-3.0/BSD-3-Clause/CC-BY-4.0 等），但 `switch (N)` 的 Software 字段数组只有 `[title, summary, category_id, github_url, attach_images, content, attach_software]`。 | **不要在发布表单里找许可证字段**；如平台需要开源信息，写在 README 的“来源与许可”并给仓库补 LICENSE。版本号不手填：由 `.irisfw` 的 `manifest.release` 决定（v2.7 必须真实升版本）。 |

表单底部动作按钮（当前代码）：
- **预览**：`K(x.getFieldsValue())` 打开“内容预览”模态框（标题/正文/图片等；未填内容时显示“暂无可预览内容，请先填写表单。”）。
- **保存草稿**：提交建草稿 `POST /projects` 或更新已有 `PATCH /projects/{public_id}`；仅要求有 title；成功提示“草稿已保存”，失败“保存失败”。
- **提交审核**：先 AntD 表单校验（标题/正文/分类/软件附件/两项同意），通过后同样保存项目并 `POST /projects/{public_id}/submit`；成功提示“已提交审核”并跳转 `/`；失败“提交失败”。已发布项目编辑模式会显示“正在编辑已发布的内容”“更新审核中”“更新被驳回”等提示，并提供“放弃本次更新”（`discard-revision`）。

**网站手动上传 `.irisfw` 与设备双语展示**：手动表单本身没有设备中文/英文名称、描述、图标字段；本地协议文档定义的新 release 设备展示需要 `device/zh-CN` 与 `device/en` 两个 `display.json`（含 64×64 图标、MIFF 字体）。用 CLI release ZIP 可显式控制并校验这些内容；若只走网站手动上传，网站/云端如何生成或沿用设备展示需在草稿中确认（本地文档未规定手动表单的设备展示来源，不要假设会自动翻译）。这也是建议使用 CLI 打包上传的主要理由。

---

## 4. Agent/CLI 发布包字段与材料清单

### 4.1 作者配置 `mosaico-ideas.json`（项目根/打包输入）

`schema: "mosaico-ideas/project-release/1"`（模板见 `...\skills\mosaico-ideas-upload\assets\mosaico-ideas.json`）：

| 字段 | 必填 | 限制/取值 | Token Dial v2.7 建议 |
| --- | --- | --- | --- |
| `project.title` | ✅ | 1–200 Unicode 字符 | `Token Dial · Agent Vane 配额罗盘`（或带 ESP-Mosaico 说明；≤200） |
| `project.content_type` | 选填 | `software`（默认）或 `hardware` | 显式 `software` |
| `project.category_id` | upload 必填 | 正整数，必须存在/启用/组匹配 | `30`（效率工具 Tools；`GET /api/v1/categories?group=software` 实取） |
| `project.boards` | 选填 | ≤2，唯一，`camera`/`ethernet`/`battery` | 若不加扩展模块可不填/空数组；不要声称没有的硬件能力 |
| `project.tags` | 选填 | ≤20 且唯一，每个 1–50 字符 | 可填真实标签如 `["token-dial","agent-vane","esp-mosaico","quota","desk-clock","bilingual"]`（注意网站手动表单未展示 tags，属 Agent 元数据） |
| `project.external_links` | 选填 | ≤10，唯一；对象含 `label`(1–120)、`url`(1–2048, `^https?://`)、`platform`(`github/oshwhub/makerworld/other`) | 至少 1 条：`{"label":"GitHub - Agent Vane","url":"https://github.com/Arothurk/Agent-Vane","platform":"github"}`；可选 release/文档链接；不要放未知/不可用 URL |
| `firmware` | ✅ | 相对路径，指向单个 `.irisfw`（也可 `--bundle` 覆盖） | v2.7 实际构建的 `build/token_dial-system-update.irisfw`（重建前不放旧 2.6 包发布） |
| `website.readme` | ✅ | 相对路径，非空 UTF-8 Markdown，≤100000 字符且 ≤400000 字节；本地引用必须声明 | 新建 v2.7 发布 README（建议 `website/readme.md` 或复用更新后的仓库 README），不要直接使用当前 78.6KB 的 v0.2 设计交付 README 作为最终发布说明 |
| `website.changelog` | 选填 | 相对路径，非空 Markdown ≤10000 字符且 ≤40000 字节；空则省略键 | 建议新增 `website/changelog.md`（v2.7 变更摘要 + v2.6 要点；≤10k 字符） |
| `website.covers` | 选填 | 数组 0–9 个相对路径；单帧 JPEG/PNG/GIF/WebP，1–4096 px，≤10 MiB；顺序展示；建议 16:9；仅图片（无视频） | 准备 3–5 张 `web/cover-01.png` 等：首张 16:9 品牌+设备实机主视觉；后续展示主表盘/Standby NIGHT DIAL/启动动画/设置或双语。保证 v2.7 实机截图真实。 |
| `website.resources` | 选填 | 0–100，相对路径；图片 ≤10 MiB/单帧/≤4096 px；其他 ≤20 MiB；**每一个都必须被 README/CHANGELOG 引用**（否则校验失败） | README 内嵌图片放 `web/resources/...` 并在列表声明；不要放未使用资源；路径仅 ASCII 相对路径（≤192 字节、≤4 段、段 ≤64、字符限 `A-Za-z0-9._-`、首字符字母数字） |
| `website.attachments` | 选填 | 0–20，可下载附件；图片 ≤10 MiB，其他 ≤20 MiB | 可选：使用说明/源码快照/许可证文本等；不要重复放 release ZIP 或敏感内部材料；注意 ZIP 总文件/大小上限（≤164 文件、≤100 MiB） |
| `device.default_locale` | ✅ | `zh-CN` 或 `en` | 建议 `zh-CN` |
| `device.presentations["zh-CN"]` | ✅ | 生成模式默认：`name`（非空 ≤128 UTF-8 字节）、`description`（≤512 字节，可空）、`font`（字体路径）、可选 `icon`（源图标路径） | 中文名建议 `Token Dial 配额罗盘`；中文描述 ~30–80 字（如“为 ESP-Mosaico 打造的 AI 编程配额与 Agent 状态桌面仪表，支持离线待机表盘、双语界面与语音/触控交互。”，需按实际功能核实）；字体 `assets/fonts/NotoSansSC-VF.ttf`（若打包器对变量字体兼容性有问题，需换静态 CJK 字体/预生成）；图标 `design/brand/icon-64.png`（或 `icon-512.png` 源图，打包器会归一化）。注意名称/描述必须放得进 328×84 / 416×176 像素区域。 |
| `device.presentations["en"]` | ✅ | 同上，必须显式提供，禁止用中文冒充英文 | 英文名建议 `Token Dial` 或 `Token Dial — Quota Compass`；英文描述按真实功能翻译（≤512 B）；字体可同用 CJK 字体或 `assets/fonts/Rajdhani-*.ttf`（需覆盖所有英文名称/描述字形）；图标同源。 |
| 禁止字段 | — | 不得提供 `categories`、`license`；不得提供账号 ID、`public_id`、APP ID、六位码、release_id、upload 版本号等 | 这些属于云端/非作者配置；旧配置里的 `categories`/`license` 必须移除。 |

生成模式 vs 预生成模式：每语言要么默认生成模式（给 name/description/font/可选 icon），要么 `{"mode":"prebuilt","display":"device/en/display.json"}` 并同目录放字体/图标；同一语言混用两种字段会被拒绝。生成模式会在打包时生成 `display.json`、MIFF 字形子集、归一化 64×64 图标；上传永不重建，修改后必须重新 `project package` 生成新 ZIP。

### 4.2 输出 release ZIP 根结构与硬限制

```text
release.zip
├── manifest.json          # schema mosaico-ideas/release/1，≤64 KiB，必须在 ZIP 根（不要 release/ 包装层）
├── README.md              # 必须且仅 1 个，≤100000 字符/≤400000 字节
├── CHANGELOG.md           # 可选 1 个，≤10000 字符/≤40000 字节
├── firmware/app.irisfw    # 单个普通应用 .irisfw，≤32 MiB；内部 manifest.release 决定版本
├── web/cover-01.png       # covers 0–9 张，单帧图 ≤10 MiB/1–4096 px
├── web/resources/...      # resources 0–100，必须被 README/CHANGELOG 引用
├── web/attachments/...    # attachments 0–20
└── device/
    ├── zh-CN/display.json + 字体 MIFF (+ icon.png 可选)
    └── en/display.json + 字体 MIFF (+ icon.png 可选)
```

打包/校验规则（详见 README.md 与 `ideas_release.py`）：
- ZIP：仅 STORED/DEFLATED；拒绝加密、multipart archive、ZIP64、重复/大小写冲突路径、绝对/`..`/反斜杠、符号链接/特殊文件、文件/目录前缀冲突；目录条目只能作已声明文件的父目录；不保留空目录；最大 ≤512 条目/≤100 MiB 原始/≤100 MiB 解压集合/≤164 普通文件；每个文件需 size 与 SHA-256 匹配且实际解码/校验。
- `manifest.json` 中每个文件只声明一次；ZIP 内不能有未声明文件、缓存、凭据、隐藏系统文件、额外 manifest；不要手工编辑冻结 ZIP；重试上传复用原 ZIP（重新压缩会改变 archive_sha256）。
- Markdown 中 HTML `<img>` 等嵌入资源必须本地打包且已在 `resources`/`covers` 声明，`srcset` 禁止，百分号编码/query/绝对路径禁止；普通外部 HTTP(S) 链接 `<a>` 允许；外部图片不会在渲染时抓取（嵌入必须本地）。`resources` 中未被引用会校验失败。
- 设备资源：每语言 display.json ≤32 KiB、display+fonts+icon ≤1 MiB，双语总计 ≤2 MiB；完整设备集合（含 firmware manifest 和组件）≤32 MiB/≤32 文件；字体为 1–2 个 MIFF（由生成器从 font 源生成并子集化，≤1 MiB/字体单文件上限 1 MiB）；名称 328×84 区域、描述 416×176 区域内像素不得溢出；图标必须是 64×64、bit_depth=8、color_type=6、interlace=0、非 APNG、≤65536 字节；无图标用空字符串（不要求占位 PNG）。
- `.irisfw` 内部：unsigned `esp-iris-system-update/0.2`；release 1–64 ASCII `[A-Za-z0-9][A-Za-z0-9._+-]*`；ESP32-S31/chip_id=32；flash ≤32 MiB 4096 倍数且匹配目标设备；组件 2–8 个，首个且唯一 partition_table @0x8000/4096/digest=target_layout_sha256；唯一 application @0x210000；其余 data only；flags 0；ABI2/layout5；禁止写入 bootloader/Vibe/sysmeta/identity/credentials/保护 NVS；拒绝签名 `manifest.sig`。普通应用资源分区镜像按显式声明打包，勿生成全 FF 镜像。
- 云端在发布时生成 `application.id/code`（六位码，可前导零）与 `release_id`，并生成设备根 `device-release/1`（含 `author` 显示名）。作者上传不留这些身份字段；`author` 由云端发布/管理端提供（本地测试发布 `--author`，默认 `Mosaico Test Account`；生产由账号/平台决定）。
- 版本唯一性：云端按 application + Iris `manifest.release` 防重复发布；已发布的 `2.6.0` 不能再次作为新发布版本上传（会 409 `VERSION_ALREADY_PUBLISHED`）；草稿同版本可反复 PATCH 替换。v2.7 必须修改**实际版本源**并重建 `.irisfw`，绝不手改 manifest。

### 4.3 上传与错误处理（CLI）

- 上传前必须有真实 `category_id`；CLI 对旧 ZIP 缺 category 会在发请求前拒绝。
- 上传请求：`POST /api/v1/agent/projects`（create）/`PATCH /api/v1/agent/projects/{public_id}`（update），Bearer token，multipart 单字段 `release`。
- 同步响应成功为 201/200，返回 `public_id`、`status: draft`，可能含 `app_number`（可为 null）、`title`、`draft_url`；`--json` 输出记录本地版本/`archive_sha256`。
- POST/PATCH **不自动重试**（服务端无幂等契约）：网络失败/响应丢失先查网站草稿列表，不要盲目重复创建；确需替换用 server `public_id` 显式 `--update` 并带 `--yes`。
- 失败处理：`401/403` 解决账号/权限；`invalid_release` 按返回 `path/reason/field` 修复源内容并重新 package/validate；`invalid_category` 重取分类、改 `category_id` 重新打包（不要自动换组/换 ID 重试）；`409 VERSION_ALREADY_PUBLISHED` 报告已发布版本并由作者升版本重建；`429/5xx` 等待并查网站，勿循环写请求。保留机器错误码/`request_id`/filtered 字段，不外泄凭据或原始服务 URL。

---

## 5. 预览、测试与审核检查清单

### 5.1 离线自检（发布前必须）

- [ ] 版本源实际更新到 v2.7（`version.txt`/CMake/sdkconfig/About 等按项目实际发布流程），通过 `mosaico.py game build` 或 IDF `system-update-bundle` 生成新 `.irisfw`；记录大小/SHA-256。
- [ ] 安装 host 依赖：Python 3.10+、`mosaico-tools/requirements-ideas.txt`、FreeType/libraqm；若用生成 display 需确认 CJK 字体生成成功。
- [ ] `python mosaico.py project package --project projects/token_dial --bundle <v27.irisfw> --output dist/token-dial-v2.7-release.zip` 成功；`dist` 放 workspace/证据目录，不入公开仓库。
- [ ] `python mosaico.py project validate dist/...zip --json` 返回 PASS；另核对 ZIP 原始大小 ≤100 MiB、文件数/条目数、根 manifest ≤64 KiB、文件路径 ASCII 规则。
- [ ] Host 行为验证：`python mosaico.py game sim --project projects/token_dial --headless --frames N` 等现有测试/截图；真机验证按发布证据要求另行完成（本轮不调用设备）。
- [ ] README/CHANGELOG 字符/字节限制、无 BOM、无 NUL、链接/资源引用全部命中声明；检查 README 不包含内部绝对路径、凭据、未授权内容/敏感地图。
- [ ] 封面图实际解码检查：单帧、尺寸 ≤4096、≤10 MiB、推荐 16:9；设备图标实际为 64×64 8-bit RGBA 非隔行非 APNG ≤64 KiB（可复核对 `design/brand/icon-64.png` 的 checks.json）。
- [ ] 中英文设备名称/描述放得进 328×84 / 416×176 区域（`validate` 检查字形像素边界）；两语言均有真实译名，不混用。
- [ ] 记录 release ZIP `archive_sha256`、大小、固件 `manifest.release`、`public_id`（上传后）；测试服务器（可选）：按 `testing.md` 起本地 HTTPS 测试服务器，创建测试草稿并显式 publish 测试 `app_number` 后做设备流程回归（需另授权设备操作；测试服务不等于生产验收）。

### 5.2 网站人工核对/审核检查清单

- [ ] 登录 mosaico.ai（用户完成 OTP/密码或 CLI 设备码授权）；在个人主页/草稿链接打开草稿。
- [ ] 检查标题、简介（≤500 字符）、分类=`效率工具`、GitHub 链接、开源头像/图片/视频顺序与封面（首张非视频图）、正文渲染、Markdown 中图片是否正常、软件附件是否确为 v2.7 `.irisfw`（且无旧 2.6/内部文件混入）。
- [ ] 核对正文/图片不含敏感地图/领土争议、侵权素材、隐私/密钥/未公开信息；字体 OFL 许可说明与仓库许可完整；README 功能/测试描述真实不虚构。
- [ ] 需要时保存草稿；最终由用户勾选“开发者共创计划”授权 + 《项目上传及内容审核规则》同意；选择“允许评论”（默认开）与“同步到社区”（默认关，按需）。
- [ ] 点“提交审核”；记录提交时间/状态（`pending`/待审核）；拒绝则按网站给出的具体拒绝原因修改后重新提交；审核通过后检查软件栏目公开页面、六位码与设备端 Vibe Mode 下载/预览（另需真机验证）。

---

## 6. Token Dial / Agent Vane 当前可复用材料与缺口

### 6.1 现状盘点（只读核对）

| 项目 | 现状 | 可用性判断 |
| --- | --- | --- |
| 公开仓库 | `D:\Mosaico\token_dial`，git 远端 `https://github.com/Arothurk/Agent-Vane`（来自 `evidence/release/github-push.json`，public，默认 `main`）；当前 HEAD 提交 `75ed2dd fix(bridge): stop terminal popups...` | 可作 `github_url` 与 README 外部链接。仓库根**无 LICENSE 文件**，仅 `assets/fonts/*OFL.txt`（Rajdhani/JetBrains Mono/Noto Sans SC）有 OFL 文本。README 自述 v0.2.0 设计交付包，且“发布前需按 Wave 0 做子集化与 Reserved Font Name 核对”（现已 v2.6，明显过时）。 |
| 固件工作区 | `D:\Mosaico\agent_vane_ws\projects\token_dial`，`version.txt` = `2.6.0`；有 `.git`、`components/app_game_runtime`、`main`、Host 工具等；当前未看到 `build/` 下 v2.7 产物、也无 `mosaico-ideas.json` 或 `website/`。 | 作为 v2.7 构建/打包项目；需升版本并构建新 `.irisfw`。 |
| 现有可复用 `.irisfw`（仅 v2.6） | `D:\Mosaico\token_dial\evidence\firmware\v2.6\build\token_dial-system-update.irisfw`，大小 1,572,158 B，实测 SHA-256 `0d8afa25818dd6c0243ccafc4ee0be47ce894d8e6151224b4cb0378f06f762c7`（与 `evidence/release/v2.6-boot-standby.json` 记录一致）；同证据记录 app 2,663,136 B、ELF 17,021,260 B、真机安装/回归证据。 | **不能作为 v2.7 新发布版本**（版本号仍是 2.6.0，云端会判重复）；仅作基线/回滚与对比。v2.7 需要重新构建并按 `bundle.md` 验证普通 Idea 约束。 |
| 设备图标 | `D:\Mosaico\token_dial\design\brand\icon-64.png`：64×64，2465 B；`evidence/brand/checks.json` 记录 bit_depth=8、color_type=6、RGBA、interlace=0、≤65536、pass=true，sha256 `f6d54a4c...03e1f7`；另有 `icon-512.png`、`mark-512.png`、`wordmark.png`、`preview-sheet.png` 可做封面/README 素材。 | **可直接复用**：生成模式的 `icon` 源或预生成 64×64 成品都满足硬约束；可两语言共用同一源图（生成器归一化）。保留 `evidence/brand/checks.json` 作为原创性/格式依据。 |
| 字体 | `assets/fonts/NotoSansSC-VF.ttf`（17,773,244 B，含 CJK；OFL）、`JetBrainsMono-Medium.ttf`、`Rajdhani-SemiBold/Bold.ttf` 及 OFL 文本。注意 Metro/字体源文件大小不受 release ZIP 直接限制（打包器只输出生成 MIFF 子集），但需 FreeType/libraqm 运行时生成成功；变量字体是否被当前生成器/libraqm 兼容需实际 `project package` 验证。 | 可用于中英文设备展示字体与品牌素材；需核对 OFL Reserved Font Name 与打包所需字体许可。 |
| 网站封面/截图素材 | `evidence/prototype-v2/*.png` 16 张，1440×900（约 330–370 KB，16:10 设计原型图，不是实机）；`evidence/firmware/v2.6/device/*.png` 与 `evidence/firmware/v2.6/final/*.png` 多为 480×480 实机/仿真截图（约 7–136 KB）；`device_contact.png` 960×720；`evidence/brand/preview-sheet.png` 1400×1190 品牌预览页；`evidence/prototype/` 另有旧版 1200×800/1440×900 图。 | **需要新做 v2.7 发布封面/截图**：旧实机图是 v2.6，且 480×480 方图不适合直接当 16:9 封面；prototype-v2 是设计稿不能冒充实机。可参考但应重新采集 v2.7 实机/模拟器画面并合成 16:9 封面（如 1600×900/1920×1080 PNG/WebP），保留品牌黑色/荧光绿视觉体系。若需视频，另录 MP4/WebM ≤50 MiB（网站表单支持；release ZIP covers 不支持视频）。 |
| README / CHANGELOG | 仓库 `README.md` 54,010 字符 / 78,596 字节（满足 manifest 上限但内容为 v0.2.0 设计交付；提到原型/设计系统/Wave 0 未验证事项，不适合作为 v2.7 商店页正文）；无 `CHANGELOG.md`。工作区项目 `README.md` 仍是 4.2 KB 脚手架模板；`docs/polish-v2.6.md` 等有版本记录；`evidence/release/v2.6-boot-standby.json` 有结构化 v2.6 说明与验证。 | **缺口**：准备新的 v2.7 网站 README（面向用户/开发者：项目定位、真实功能、硬件要求/Vibe Mode 0.2+、安装与发布方式、双语/离线行为、限制、开源许可；可保留简短设计背景链接）与 `CHANGELOG.md`（v2.7 + 历史摘要）。若 README 引用截图，需放到 `website/` 并在 `resources` 声明（或仅用外部 https 链接？注意渲染期图片必须本地打包，所以建议本地打包）。 |
| `mosaico-ideas.json` | 工作区项目与公开仓库均无（仅工具模板在 `...\skills\mosaico-ideas-upload\assets\mosaico-ideas.json`）。 | **核心缺口**：需为 v2.7 新建并填真实 `category_id=30`、title、tags/external_links、firmware 路径、website 路径、zh-CN/en 展示名/描述/字体/图标。 |
| 网站文案（标题/简介/正文） | 无专门发布文案；`docs/research-and-copy.md`、`docs/feature-settings-v2.md` 等可提炼真实功能；现成 README 过时。 | **缺口**：准备独立发布文案（中文为主；简介 ≤500 字符、正文 Markdown、可另附英文简介用于 README 或社区同步）。 |
| 发布账号/草稿/审核 | 未登录；无 `public_id`；无 draft_url；无历史发布记录（`evidence/release/*.json` 是 GitHub/固件发布记录，不是 mosaico.ai 发布记录）。 | **必须人工完成**：用户登录/授权、网站核对/勾选同意/提交审核；本轮不得尝试登录或填写。 |

### 6.2 明确的缺口/风险清单

1. **v2.7 固件尚未存在**：当前只有 v2.6；必须更新真实版本号、重新构建 `system-update-bundle`、保留构建/校验证据；不得用旧 2.6 包上传新发布（云端版本重复 409）。
2. **发布配置文件缺失**：无 `mosaico-ideas.json`、无 `website/` 打包目录、无 `device` 生成输入；按 `publishing.md` 从 schema 创建，确保不含 `categories`/`license`。
3. **素材真实性/尺寸**：现有 1440×900 为设计原型，480×480 为 v2.6 实机；v2.7 需要新的 16:9 封面与实机截图/可选视频；ZIP covers 与网站媒体限制不同（10 MiB/单帧/仅图 vs 50 MiB/可视频），需分别核对。
4. **README 过时**：当前仓库 README 是 v0.2.0 交付说明，篇幅 54k 字符会减小发布页可读性且包含已过时/未验证陈述（如 Wave 0 未验证）；必须替换/新写 v2.7 发布 README（同时仓库页面也建议更新，但本轮只读不动）。
5. **许可信息**：根仓库无 LICENSE；字体为 SIL OFL 1.1，但打包的字体子集/分发需遵守 OFL 与保留许可文本；发布 README 需保留字体致谢/许可说明；建议后续由用户决定是否补仓库 LICENSE（如 MIT/Apache-2.0）。
6. **CLI 生成依赖/字体兼容**：当前 host Python 是否已装 `requirements-ideas.txt`/FreeType/libraqm 未验证；`NotoSansSC-VF.ttf` 为可变字体，实际生成 MIFF 子集需试打包；若失败需换静态字体或预生成 display 资源。
7. **网站与 CLI 字段差异**：Agent manifest 有 tags/boards/external_links/device 双语展示，但没有 summary、difficulty、license、视频 cover；网站表单有 summary/github_url/图片视频/软件附件/同意勾选，但不显示 tags/device 展示/版本号。上传草稿后需在网站核对 summary、GitHub 链接、软件附件与封面展示是否映射正确；必要时在网站手工补齐/调整。
8. **提交边界**：CLI 只能创建/替换草稿；`submit`、两项同意勾选、审核与公开发布必须在网站由用户人工完成。`account login` 需浏览器授权，不要用猜测/缓存 token 绕过，也不要把 token 写入命令、日志或 ZIP。
9. **内容合规**：发布规则明确禁止敏感地图/领土争议、侵权内容、隐私/秘密信息；Token Dial 图片若含地图/第三方字体/品牌素材需确认原创或已获许可（brand checks 声称原创 mark；字体 OFL 保留文本）。
10. **审核/发布后验证**：审核通过后才有公开页面/六位码/设备可下载 release；本地测试服务器发布只用于集成验收，不代表生产发布；生产审核时长/具体通过标准页面未给出，只能以实际反馈/申诉渠道为准。

---

## 7. 建议的发布前步骤顺序（供主智能体执行材料准备）

**阶段 A — 离线材料（本轮之后主智能体可完成；不登录、不提交、不改公开仓库生产代码/设备）**
1. 确认 v2.7 版本变更已完成并在实际版本源、About/文档一致（当前为 2.6.0）；若未完成，先走固件发布流程（另行授权）。
2. 准备 `website/` 打包素材（建议放在工作区项目或独立暂存目录，最终配置按 `mosaico-ideas.json` 引用）：
   - `website/readme.md`：v2.7 面向用户/开发者 README；含功能、硬件/固件要求（ESP-Mosaico、Vibe Mode 0.2+、兼容版本）、安装/更新步骤、双语/离线 Standby 说明、已知限制、开源许可/字体致谢、GitHub 链接；控制在 ≤100000 字符/≤400000 字节（目标 5k–15k 字符、可读性优先）。
   - `website/changelog.md`：v2.7 变更摘要（≤10000 字符/≤40000 字节；可简述 v2.6 基线）。
   - `website/covers/`：3–5 张 16:9 单帧图（推荐 1600×900 或 1920×1080 PNG/WebP，每张 ≤10 MiB；首张主视觉含 Token Dial/Agent Vane 品牌与实机画面；避免直接使用旧 v0.2 原型图；不要地图/敏感内容）。
   - 可选 `website/resources/`（README 内嵌图，必须被引用并声明）与 `website/attachments/`（用户手册/许可证等）。
   - 若需要网站视频：单独准备 MP4/WebM ≤50 MiB（可选；不进 ZIP covers）。
3. 准备网站文案：标题（≤200）、简介（≤500 字符）、分类=`30 效率工具`、GitHub 链接=`https://github.com/Arothurk/Agent-Vane`、正文=readme.md、软件附件=v2.7 `.irisfw`；中英文设备展示名称/描述（名称 ≤128 UTF-8 B，描述 ≤512 B，字形放得进区域；中文/英文真实翻译）。
4. 新建 `mosaico-ideas.json`（应用根/打包项目内，`schema: mosaico-ideas/project-release/1`）：
   - `project`: `title`, `content_type: "software"`, `category_id: 30`, 真实 `tags`, `external_links`（GitHub）。
   - `firmware`: 指向已构建/待构建的 v2.7 `.irisfw`（或打包时 `--bundle`）。
   - `website`: readme/changelog/covers（+resources/attachments）。
   - `device`: default_locale `zh-CN`；zh-CN 与 en 都提供 `name`/`description`/`font`/`icon`，图标源 `design/brand/icon-64.png`，字体按生成兼容性选择（先试 `assets/fonts/NotoSansSC-VF.ttf`；失败换静态 CJK 字体）。
   - 移除/不添加 `categories`、`license`、账号/APP/版本身份字段。
5. 安装/确认 host 依赖（Python 3.10+、`requirements-ideas.txt`、FreeType/libraqm）；执行：
   ```powershell
   cd D:\Mosaico\agent_vane_ws
   python mosaico.py project package --project projects/token_dial --bundle <v2.7.irisfw路径> --output evidence/v27-agents/token-dial-v2.7-release.zip
   python mosaico.py project validate evidence/v27-agents/token-dial-v2.7-release.zip --json
   ```
   （输出路径可按主智能体约定放证据/暂存目录，不提交进公开仓库；若需改名保持 ASCII 无空格。）
6. 若校验失败：按 `details.path/reason/field` 修改**源文件**后重新 package（不要手改 ZIP/manifest）；记录成功 ZIP 的大小与 SHA-256、固件版本/大小/SHA-256。
7. 可选离线/本地测试：`game sim --headless`、现有 host 脚本、`testing.md` 本地测试服务器集成验收（不替代生产审核/硬件 endurance）；本轮不调用设备。

**阶段 B — 需要用户登录/授权/人工确认**
8. 用户确认已同意/愿意勾选“开发者合作计划”授权与《项目上传及内容审核规则》；确认发布文案/截图不包含敏感内容或未授权素材。
9. `python mosaico.py account status` 检查登录；未登录则由用户执行/参与 `python mosaico.py account login --open-browser`（浏览器输入授权码；不要把 token/凭据写入包或日志）。
10. 经用户明确同意后由主智能体执行（或用户手动）：
    ```powershell
    python mosaico.py project upload evidence/v27-agents/token-dial-v2.7-release.zip --create --yes --json
    ```
    记录 `public_id`、`status: draft`、`draft_url`（若有）、`app_number`（草稿可能 null）、本地版本/archive sha256。如响应丢失，先在网站“个人主页/草稿”核对，**不要自动重复 POST**；后续替换用 `--update PUBLIC_ID --yes --json`（metadata 整体替换，必须保留 category 等）。
11. 用户登录 `https://mosaico.ai/zh-hans/publish?type=software`（或草稿链接/个人主页）人工核对：标题、简介、分类 30、GitHub 链接、封面/图片/视频顺序、正文渲染、软件附件确为 v2.7 `.irisfw`；补齐 Agent manifest 中没有的字段（如 summary/视频）；需要时保存草稿。
12. 用户勾选两项同意，点“提交审核”；如被拒，按拒绝原因修复源材料→重新 package/validate→`--update PUBLIC_ID`→再提审；审核通过后验证公开页面、六位码与设备端体验（设备验证另行授权）。

---

## 8. 附：本次调研未触碰/未验证项

- 未调用任何 Mosaico 登录/OTP/设备码接口；未向 `/api/v1/projects`、`/agent/projects` 或 `/upload` 发起写请求；未提交审核。
- 未见账号 token 内容；未测试生产 `project upload` 响应、审核时长、生产服务器媒体数量上限、手动 `.irisfw` 上传后的设备展示生成细节（本地文档未定义，需以真实登录态/草稿为准）。
- 未修改 `D:\Mosaico\token_dial` 或 `D:\Mosaico\agent_vane_ws\projects\token_dial` 内任何文件；未构建新固件；未调用设备；仅写入本报告（及系统临时目录的抓取/分析临时文件）。
