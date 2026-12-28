# 智游中国 · 全国景点打卡与 AI 导游

在原来的“海丝智游·泉州”学生脚手架上升级的全国景点打卡项目：uni-app Vue 3 H5 用户端 + Vue 3 管理端 + Flask + MySQL。原有泉州景点、收藏、GPS 打卡、管理端与运营看板全部保留，并在其上增加全国景点、首页轮播、精选推荐、AI 工具调用、语音问答与地图导航。

> 当前这台电脑已经安装好 Node.js、MySQL、uv 并生成一键启动脚本：开机后双击桌面“启动智游中国”，或双击项目根目录的 `启动智游中国.cmd`，会自动启动 MySQL、后端和两个前端并打开浏览器；服务已在运行时再次双击会重启三个服务并重新读取 `.env`。下面的手动步骤供换电脑或重装时参考。

## 功能总览

- **全国景点数据**：53 个景点、34 个省级行政区（含港澳台）、107 条讲解词；保留原 10 个泉州景点及其关联数据；每个景点至少 2 条带来源讲解词，封面全部为本地 SVG。
- **用户端首页**：顶部 `swiper` 自动轮播（可暂停/播放）、精选推荐卡片区、搜索、省份 → 城市 → 类型选择器、推荐筛选。
- **用户端详情页**：OpenStreetMap 瓦片地图（无需 Key，带标记和缩放）、地址与坐标、高德/百度导航跳转、收藏、GPS 打卡、讲解词。
- **AI 导游**：Spark-X2.6-4B / OpenAI 兼容接口，流式 SSE 对话；5 个只读工具并按需检索全国景点；未支持 `tools` 时自动改用服务端关键词检索兜底；保留聊天日志、限流、设备身份与错误脱敏。
- **讯飞语音**：后端代理语音听写（ASR）与语音合成（TTS）；H5 录入 16kHz/16bit 单声道 PCM；AI 页面支持“语音提问 / 停止录音 / 朗读 / 停止朗读”；未配置语音密钥时优雅降级。
- **管理端**：景点新增/编辑/删除、省份城市与轮播字段、搜索筛选、讲解词、用户、打卡记录、AI 日志、运营看板。

## 快速开始

### 环境要求

- Node.js `22.12+`
- Python `3.11+`，使用 `uv` 管理依赖
- MySQL `8.0/8.4`，默认库名 `haisi_tour_student`，字符集 `utf8mb4`

### 1. 数据库与配置

```powershell
# 若老师已分配数据库和账号，跳过建库建用户，直接在 .env 填入即可
mysql -uroot -p -e "CREATE DATABASE IF NOT EXISTS haisi_tour_student DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;"
mysql -uroot -p -e "CREATE USER IF NOT EXISTS 'haisi'@'%' IDENTIFIED BY 'haisi_change_me'; GRANT ALL PRIVILEGES ON haisi_tour_student.* TO 'haisi'@'%'; FLUSH PRIVILEGES;"

Copy-Item apps/server/.env.example apps/server/.env
# 编辑 apps/server/.env，至少设置 DB_HOST/DB_PORT/DB_NAME/DB_USER/DB_PASSWORD
```

`.env.example` 已包含 Spark、OpenAI 兼容模型和讯飞语音的占位项。真实密钥只写在本地 `.env`（已被 `.gitignore` 排除），不要提交到 Git，也不要写进前端。

### 2. 后端、迁移与种子数据

```powershell
uv sync
uv run python apps/server/scripts/migrate.py up
uv run python apps/server/scripts/import_csv.py
uv run python apps/server/scripts/create_admin.py
uv run python apps/server/run.py          # 端口 5000
```

首次运行会依次执行 `0001_core.sql` 和 `0002_national_spots.sql`，再导入 53 个景点与 107 条讲解词。`import_csv.py` 是幂等的：已存在的景点按名称复用原 `id` 并更新种子字段，重复执行不会产生重复景点或讲解词，也不会动收藏/打卡/问答关联。

也可以使用 `uv run python apps/server/scripts/init_db.py` 一次完成建库、迁移和创建管理员（以 root 连接时）。

### 3. 启动两个前端

两个开发服务器分别常驻，建议开两个终端，在项目根目录执行：

```powershell
npm install
npm run dev:admin        # 管理端 http://127.0.0.1:5173
npm run dev:client       # 用户端 http://127.0.0.1:5174
```

验证：

- `http://127.0.0.1:5000/api/health` 返回 `"db": "ok"`；
- 管理端默认账号 `admin / Admin@123456`（或 `admin2 / Admin2@123456`，登录后先改密）；
- 用户端首页能加载轮播、推荐和全国景点；详情页能看到地图与导航按钮。

## 模型与语音配置

### Spark-X2.6-4B（推荐）

在 `apps/server/.env` 填：

```dotenv
SPARK_API_PASSWORD=<星辰 MaaS 模型页复制的 API Key>
SPARK_MODEL=spark-x2.6-4b
SPARK_ENDPOINT=https://maas-api.cn-huabei-1.xf-yun.com/v2/chat/completions
```

- `SPARK_API_PASSWORD` 一旦填写就优先切换到 Spark，并忽略原来的 `AI_API_*` 三键；
- 这是模型页的 **Bearer API Key**，不是讯飞控制台的 `APIKey`/`APISecret`；
- 请求会发送 `max_completion_tokens` 并设置 `"thinking": {"type": "disabled"}`；
- 没有填写时可以继续用其他 OpenAI 兼容服务：

```dotenv
AI_API_URL=https://<服务商>/v1/chat/completions
AI_API_KEY=<服务商 API Key>
AI_MODEL=<模型名>
```

### 讯飞语音

```dotenv
IFLYTEK_APP_ID=<应用 AppID>
IFLYTEK_API_KEY=<应用 APIKey>
IFLYTEK_API_SECRET=<应用 APISecret>
IFLYTEK_TTS_VOICE=xiaoyan
```

- `IFLYTEK_APP_ID`、`IFLYTEK_API_KEY`、`IFLYTEK_API_SECRET` 三项必须来自同一个讯飞应用；
- 语音听写使用 `wss://iat-api.xfyun.cn/v2/iat`，语音合成使用 `wss://tts-api.xfyun.cn/v2/tts`，均由后端签名并代理，密钥不出服务端；
- 未配置时语音按钮会提示“尚未配置”，文字问答不受影响；
- 免费额度领取与开通步骤见课程提供的 `D:\讯飞免费额度领取.txt`。

## 全国景点数据与迁移

- 数据文件：`data/scenic_spots.csv`、`data/guide_texts.csv`；
- 生成脚本：`scripts/generate_national_seed.py`（修改新增景点列表后运行 `python scripts/generate_national_seed.py`，再执行导入）；
- 迁移 `db/migrations/0002_national_spots.sql` 为 `scenic_spot` 增加 `province`、`city`、`tags`、`is_banner`，并回填已有泉州景点的省市；不修改 `0001_core.sql`；
- 当前数据：53 个景点、34 个省级行政区、41 个推荐、7 个轮播、107 条讲解词；
- 坐标按 WGS84 存储；高德/百度跳转前分别转换为 GCJ-02 / BD-09，转换代码见 `apps/client/src/utils/map.js`。

## 接口速查

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/spots` | 上架景点分页；支持 `keyword`、`province`、`city`、`district`、`category`、`recommend`、`banner` |
| GET | `/api/spots/banners?limit=8` | 首页轮播；`is_banner=1` 优先，不足 5 个用推荐景点补齐 |
| GET | `/api/spots/filters` | `categories`、`districts`、`provinces`、`cities`、`regions` |
| GET | `/api/spots/<id>` | 景点详情（含 `guides`、`is_favorite`、`province`、`city`、`tags`、`is_banner`） |
| GET | `/api/spots/<id>/guides` | 讲解词分页 |
| GET | `/api/ai/welcome?spot_id=` | AI 欢迎语与快捷问题 |
| POST | `/api/ai/chat` | AI 流式问答（SSE） |
| POST | `/api/speech/asr` | 语音听写代理；multipart 字段 `audio`，16kHz/16bit 单声道 raw PCM，最长 30 秒 |
| POST | `/api/speech/tts` | 语音合成代理；JSON `{text}`，最多 500 字，返回 MP3 base64 |
| GET/POST/PUT/DELETE | `/api/admin/spots...` | 管理端景点管理；表单已支持省份、城市、标签、轮播 |

AI SSE 事件：

```text
event: meta   {"conversation_id","provider","model","spot_id"}
event: tool   {"name","label","status":"call|done|error|fallback","round","fallback"}
event: delta  {"content"}
event: done   {"log_id","conversation_id","provider","model","tools","fallback"}
event: error  {"code","message"}
```

AI 工具（只读、白名单）：`search_spots`、`recommend_spots`、`get_spot_detail`、`get_spot_guides`、`nearby_spots`。工具调用最多 4 轮；上游若以 HTTP 400/422 拒绝 `tools`，第一轮自动改用服务端关键词检索并发出 `server_retrieval` 的 `fallback` 事件，不会伪造工具调用。更详细说明见 [`docs/05-全国景点与AI导游升级.md`](docs/05-全国景点与AI导游升级.md)。

## 测试与构建

```powershell
uv run pytest -q
uv run ruff check apps/server/app apps/server/scripts apps/server/tests labs
npm run test:client
npm run build
```

- Python 测试覆盖工具注册与参数校验、AI 工具调用循环、tools 不支持时的检索兜底、Spark 请求口径、语音签名/分帧/降级、全国种子数据、景点筛选与管理 CRUD 等；
- JS 测试使用 Node 内置测试运行器，覆盖坐标转换、高德/百度跳转 URL、OSM 地图链接、PCM 重采样与 16bit 编码；
- 构建包含管理端和用户端 H5 两个产物 (`apps/admin/dist`、`apps/client/dist`)。

## 安卓手机安装包

推荐使用 uni-app 官方 App 路线安装包：[`release/智游中国-官方App.apk`](release/智游中国-官方App.apk)（约 19.2 MiB，Android 8.0+，versionCode 100，含品牌图标、官方运行时和 App 内“我的 → 后端服务器”地址修改；AppID `__UNI__C830F9F`）。第二版已修复官方 App 真机的高德瓦片地图与原生语音录音/上传；第三版按真机反馈修正原生录音格式并让后端支持 MP3/AMR-WB 解码；第四版修复 App WebView 缺少 TextDecoder 导致 AI 回答停在“正在思考”；第五版改用 App 原生音频播放器并使后端提供短期朗读音频 URL；第六版优化首页搜索/筛选后的结果展示顺序（结果紧跟筛选卡下方，精选推荐移至结果之后，默认顺序保持不变，输入未提交不重排）；第七版将默认后端指向云服务器 `http://220.160.33.94:8080`，并避免旧版保存的局域网地址覆盖默认值。请安装第七版。该修复版由官方运行时基座加本地最新 App 资源同证书重签（云打包与复测情况见文档 7.4–7.9）。此前自建轻量 WebView 壳 [`release/智游中国-android.apk`](release/智游中国-android.apk) 保留作备用。

第七版官方 App 默认连接已部署的云服务器 `http://220.160.33.94:8080`，手机无需与电脑同一 WiFi；云服务器在线时直接打开即可。如需临时切回局域网电脑后端，在“我的”页面顶部“后端服务器”卡片填写 `http://电脑IP:5000`，保存并重启；纯 H5 直接访问云服务器 `http://220.160.33.94:8080/`。官方 App 的构建与配置说明见 [`docs/09-uni-app官方App云打包与使用说明.md`](docs/09-uni-app官方App云打包与使用说明.md)，云服务器部署见 [`docs/12-云服务器接入与部署记录.md`](docs/12-云服务器接入与部署记录.md)，轻量壳说明见 [`docs/08-安卓客户端打包与连接说明.md`](docs/08-安卓客户端打包与连接说明.md)。

重新打包：

```powershell
npm run build:client
powershell.exe -NoProfile -ExecutionPolicy Bypass -File apps\mobile-android\build.ps1
```

官方 uni-app App 的本地编译与云打包重新构建步骤见 [`docs/09-uni-app官方App云打包与使用说明.md`](docs/09-uni-app官方App云打包与使用说明.md)。

## 目录速查

```text
apps/
  admin/                    Vue 3 管理端（Vite + Element Plus）
  mobile-android/           安卓 WebView 打包壳（H5 内嵌、运行时服务器地址、权限桥接）
  client/                   uni-app Vue 3 H5 用户端
    src/components/SpotMap.vue   OSM 瓦片地图与降级卡片
    src/utils/map.js             坐标转换与地图跳转 URL
    src/utils/recorder.js        H5 PCM 录音
    tests/                       Node 单元测试
  server/                   Flask 后端
    app/ai/tools.py              AI 只读工具注册与参数校验
    app/ai/gateway.py            流式文本/工具调用网关
    app/ai/prompts.py            全国 AI 导游提示词
    app/speech.py                讯飞 ASR/TTS 代理
    app/api/speech.py            语音接口
    scripts/import_csv.py        幂等导入
    scripts/migrate.py           迁移命令
data/                       全国景点、讲解词种子 CSV
db/migrations/              0001 核心表、0002 全国景点字段
docs/                       任务说明、开发指南、交付手册、升级说明
scripts/generate_national_seed.py  全国种子数据与 SVG 封面生成器
```

## 已有文档

- [`docs/10-智游中国产品需求说明书.md`](docs/10-智游中国产品需求说明书.md)：学习任务提交版产品需求说明书（PRD），含产品背景与目标、用户角色、范围与里程碑、功能/非功能需求、数据与接口约束、验收标准、风险与待确认事项；同目录提供 DOCX/PDF 提交版。
- [`docs/11-云服务器选购与部署提示词.md`](docs/11-云服务器选购与部署提示词.md)：云服务器活动比价、新人/续费限制与可复制的低成本部署提示词。
- [`docs/12-云服务器接入与部署记录.md`](docs/12-云服务器接入与部署记录.md)：2026-12-21 已接入的云服务器拓扑、访问入口、验证结果、安全提醒与常用运维命令（不含任何密码或密钥）。
- [`docs/13-三人答辩分工与常见问答手册.docx`](docs/13-三人答辩分工与常见问答手册.docx)：三人答辩准备文档（简洁口语版），含开场介绍、项目速记、三个人的分工话术、19 个简单问答、6 步演示流程、救场话术与易错点；同目录提供 PDF 打印版。
- [`docs/14-三人答辩全功能问答手册-V2.docx`](docs/14-三人答辩全功能问答手册-V2.docx)：答辩手册 V2（全功能基础问答版），在三人分工话术基础上把每个功能拆成简单问答，共 10 个模块、60 题（轮播/搜索筛选/详情/地图导航/收藏打卡/设备身份/我的/AI 工具与流式/语音/管理端/数据库与迁移/部署安全测试等）；同目录提供 PDF 打印版。
- [`docs/15-三人答辩全功能问答手册-V3详解版.docx`](docs/15-三人答辩全功能问答手册-V3详解版.docx)：答辩手册 V3（全功能详解版），在 V2 的 60 道问答基础上，每题增加“展开讲清楚”段落，补充操作流程、判断依据、数据变化和异常降级说明；内容仍保持基础口语，不涉及深奥算法或源码细节。同目录提供 29 页 PDF 版本。
- [`docs/16-三人答辩全功能问答手册-V4完整话术版.docx`](docs/16-三人答辩全功能问答手册-V4完整话术版.docx)：答辩手册 V4（完整话术版），把三个人各自负责的功能直接写进本人的标准回答，并保留 60 道全功能问答（每题含“简短回答 + 展开讲清楚”）、演示流程、救场话术和附录；同目录提供 29 页 PDF 版本。
- [`docs/17-三人答辩全功能问答手册-V5岗位专问版.docx`](docs/17-三人答辩全功能问答手册-V5岗位专问版.docx)：答辩手册 V5（岗位专问版），在每个人的标准回答下面按本人负责的功能增加岗位基础追问：后端（汪嘉豪）22 题、管理端与测试文档（游文强）20 题、用户端（蔡霄鹏）25 题，共 67 题；另保留 60 道通用功能问答、演示流程和附录。同目录提供 40 页 PDF 版本。
- [`docs/18-学习任务项目概要说明书.docx`](docs/18-学习任务项目概要说明书.docx)：学习任务提交版项目概要，含项目背景与目标、学习目标与五阶段任务完成情况、功能与业务规则、总体架构图与技术栈、7 张表、部署拓扑、测试验收、团队分工、项目特色与学习收获、不足与改进、主要交付物；同目录提供 13 页 PDF 版本。
- [`docs/19-everyday-ai提示词导读.md`](docs/19-everyday-ai提示词导读.md)：参考 [milechazi/everyday-ai](https://github.com/milechazi/everyday-ai)（随身匣 PocketShield AI）真实代码整理的提示词入门导读，拆解系统提示词、动态上下文拼装、JSON 输出约束、隐私与提示词注入防护、本地兜底，并对照“智游中国”的 AI 导游说明如何看懂和借鉴。
- [`docs/20-AI导游对话模块详细设计文档.docx`](docs/20-AI导游对话模块详细设计文档.docx)：项目详细设计文档（课程交付版，35 页，另有同名 PDF），选取“AI 导游对话模块”，按模块结构、接口/数据/上下文、UML 行为与状态、异常降级与安全、测试验收、部署权衡展开；含 5 张依据当前源码手绘的 UML 图（类图 1 张、时序图 1 张、活动图 2 张、层次状态机图 1 张），第 6 章为横向排版图册，其余章节纵向排版；源图位于 `docs/images/design-ai-*.png`。
- [`docs/21-智游中国项目使用说明书.docx`](docs/21-智游中国项目使用说明书.docx)：项目使用说明书（课程交付版，28 页，另有同名 PDF），覆盖用户端 H5、官方 Android App、管理端的各项功能、交互操作与异常排查；含 18 张实际运行界面截图、封面组合图与操作路径框，源图位于 `docs/images/manual/`。
- [`docs/22-智游中国期末答辩.pptx`](docs/22-智游中国期末答辩.pptx)：期末答辩最终版演示文稿（16 页，另有同名 PDF），含项目概览、架构、用户端体验、AI 工具与语音、管理端、工程契约、质量回归、部署文档、团队 Git 证据与总结；16 页均附演讲者备注。
- [`docs/23-期末提交材料清单.md`](docs/23-期末提交材料清单.md)：期末提交材料与四类文档的对照索引、最终验收快照（2026-12-28：pytest 78 项、客户端 JS 34 项、ruff 与双端构建通过）与 Git 标签入口。
- [`docs/24-演示视频脚本与制作说明.md`](docs/24-演示视频脚本与制作说明.md)：期末演示视频的分镜、画面操作、逐句旁白/字幕、制作方法与真实性说明；成片为 `release/智游中国-演示视频.mp4`（03:57，1920×1080，24 fps，中文旁白与同步字幕；含 5 段实机录屏与 3 张信息卡），封面为 `release/智游中国-演示视频封面.jpg`。
- [`docs/01-任务与接口速查.md`](docs/01-任务与接口速查.md)：原脚手架的任务清单、表结构与接口约定；
- [`docs/02-开发实战指南.md`](docs/02-开发实战指南.md)：接口与前端开发范例；
- [`docs/03-排错与自测.md`](docs/03-排错与自测.md)：报错排查与自测清单；
- [`docs/04-交付手册.md`](docs/04-交付手册.md)：交付文档模板；
- [`docs/05-全国景点与AI导游升级.md`](docs/05-全国景点与AI导游升级.md)：本次全国版升级细节。
- [`docs/06-新手启动与配置教程.md`](docs/06-新手启动与配置教程.md)：从零开始装库、填 `.env`、领 Spark/讯飞 Key、启动并逐项验收。
- [`docs/07-景点场景图来源与授权.md`](docs/07-景点场景图来源与授权.md)：53 个景点实景图来源与授权。
- [`docs/08-安卓客户端打包与连接说明.md`](docs/08-安卓客户端打包与连接说明.md)：安卓 APK 安装、手机连接后端、防火墙放行与重新打包。
- [`docs/09-uni-app官方App云打包与使用说明.md`](docs/09-uni-app官方App云打包与使用说明.md)：uni-app 官方 App 云打包、品牌图标、App 内服务器地址设置及重新构建。

## 注意事项

1. 不修改已执行的 `db/migrations/0001_core.sql`；需要新增结构时使用后续迁移；
2. 不把数据库密码、`JWT_SECRET`、模型 Key、讯飞语音密钥写进前端或提交到 Git；
3. 不删除脚手架自带的 `/api/health` 与管理员认证接口；
4. 不提交 `.env`、`node_modules`、`.venv`、`dist` 与 `uploads/` 下的实测文件；
5. 景点开放时间、票价等动态信息统一以景区公告为准，AI 不会在资料不足时编造；
6. 未配置讯飞语音密钥时，语音功能会提示未配置并保留文字问答；配置后可验证实际 TTS/ASR。
