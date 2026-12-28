# uni-app 官方 App 云打包与使用说明

## 1. 交付安装包（推荐）

| 项目 | 内容 |
|---|---|
| 安装包 | [智游中国-官方App.apk](../release/智游中国-官方App.apk) |
| 大小 / SHA-256 | 20,092,883 字节（约 19.2 MiB） / `C448E0570EFC0750D5F84450FCA65F58B6A5FBB2BE0617169A2E968EB02635B3` |
| 应用名称 / 包名 | 智游中国 / `com.zhiguo.tour` |
| 版本 | versionName `1.0.0`，versionCode `100` |
| DCloud AppID | `__UNI__C830F9F` |
| 系统要求 | Android 8.0 及以上（minSdk 26，targetSdk 34，APK 编译 SDK 36） |
| 架构 | `arm64-v8a`、`armeabi-v7a` |
| 签名 | 自有调试证书，APK Signature Scheme v2、v3 验证通过 |
| 当前 APK 构建方式 | 完整官方云打包运行时基座（HBuilderX 5.34 / uni-app 编译器 5.34）＋本地最新 App 资源替换 `www` 后同证书重签；详见 7.4、7.8、7.9 |

这是把现有 uni-app 用户端按**官方 App 路线**编译的安装包，是当前首选安装包；当前文件为第七版（地图修复见第二版，第三版修正原生录音格式与后端解码，第四版修复 App WebView 缺少 TextDecoder 导致 AI 回答卡在“正在思考”，第五版修复 App 无 WebView Audio 导致“朗读”不可用，第六版优化首页搜索结果优先展示，第七版将默认后端指向已部署的云服务器并避免旧本地地址缓存覆盖）的“官方运行时基座 + 最新本地 App 资源”重签版，不是一次新的完整云端整包（原因与核验见 7.4、7.5、7.6、7.7、7.8、7.9）。之前的 [智游中国-android.apk](../release/智游中国-android.apk) 是自建轻量 WebView 壳，保留作备用和对比。

**可以直接覆盖安装轻量壳版**：两个 APK 的包名都是 `com.zhiguo.tour`，且使用同一张本地证书（证书指纹一致），官方版 versionCode 100 高于轻量壳的 1，安卓会按应用升级处理。若之前装过其他签名的同名包，则需要先卸载旧包再安装。

> 这里使用的是本地生成的调试/自用签名证书，不是应用商店发布证书，也不是 DCloud 公共测试证书。个人安装、课程演示可以用；上架应用商店前应改用正式发布证书，并补齐隐私合规、应用备案/软著等资料。

## 2. 安装与首次连接

1. 在电脑双击桌面“启动智游中国”，保持三个服务窗口和 MySQL 运行。
2. 若还没有放行过防火墙，双击项目根目录的 [允许手机访问.cmd](../允许手机访问.cmd)，在 UAC 弹窗点“是”；脚本只放行本地子网 TCP 5000。当前机器上规则已存在并已启用时无需重复执行。
3. 手机和电脑连接同一个 WiFi / 手机热点。把 [智游中国-官方App.apk](../release/智游中国-官方App.apk) 发送到手机，允许“安装未知应用”后安装。
4. 打开“智游中国”。第七版默认连接已部署的云服务器 `http://220.160.33.94:8080`，不需要先改地址；服务在线时首次打开即可显示首页。若想临时切回局域网电脑后端，可在“我的 → 后端服务器”里改成 `http://电脑IP:5000`，保存并重启。
5. 首次进入需要定位或语音的页面时，允许定位、麦克风权限。定位用于附近景点和核对打卡，麦克风用于 AI 语音提问。

### 电脑 IP 变化后怎么改地址

官方版在 App 内保留了后端地址设置，不需要重新打包：

1. 电脑执行 `ipconfig`，找到当前 WLAN 的 IPv4 地址，例如 `192.168.1.10`。
2. 在 App 首页右上角点“我的”，进入“我的”页面。
3. 页面顶部会出现“后端服务器”卡片，点右侧“修改”，输入 `http://新的电脑IP:5000`，点“保存并重启”。
4. App 会自动重启，并重新用新地址请求接口和加载 `/static/scenes/` 图片。地址输入错误时会提示格式不正确；只保存协议、主机和端口，路径会被忽略。

如果首页因为地址不对而加载失败，仍然可以从首页右上角进入“我的”，在顶部服务器卡片修正地址；这个设置入口不依赖“我的”页面接口加载成功。

## 3. 相比轻量壳版的改进

- 使用 DCloud 官方 uni-app App 运行时和标准应用入口，由 HBuilderX 官方云端打包，不再依赖 `apps/mobile-android/` 中手写的 WebView、资产拦截和权限桥接代码。
- Android 桌面图标已换成“智游中国·游”品牌图标（48/72/96/144/192 五个密度），由云端打包写入；之前未配置图标时的绿色 H 默认图标已替换。
- 官方版页面仍是自带的 uni-app WebView 渲染，不会把 Vue 页面变成原生 UI；接口、业务页面和 53 张场景图与 H5 共用同一套源码。
- 保留了 App 内服务器地址修改能力；普通桌面 H5 不显示服务器卡片，仍通过 `/api` 代理和相对 `/static/...` 图片地址工作，原有使用方式不变。
- 高德/百度/OSM 导航在官方 App 内通过 `plus.runtime.openURL` 交给系统浏览器或地图 App；其它环境继续使用原有的浏览器打开/复制链接兜底。

## 4. 配置与源码改动

### 官方 App 工程

- [manifest.json](../apps/client/src/manifest.json)：由 HBuilderX 获取并写入 AppID `__UNI__C830F9F`；补充 `app-plus` 配置：Geolocation、Record 模块，竖屏方向，Android 包名/最低与目标 API、`arm64-v8a` 与 `armeabi-v7a`、应用图标路径、定位/麦克风权限，关闭 uni 统计。权限配置写了最小必要集合，但 DCloud 官方运行时库自身仍会合并一些基础权限（包括存储/媒体、电话状态、安装包、网络/Wi-Fi 状态及厂商角标等），它们不是本项目业务主动申请的权限；严格权限最小化需要进一步做原生离线工程或发布前合规处理。
- [unpackage/res/icons/](../apps/client/unpackage/res/icons)：官方 App 的 5 个 Android 图标 PNG，来自同一套品牌图标。
- [package.json](../apps/client/package.json)：新增与现有编译器完全同版本的 `@dcloudio/uni-app-plus@3.0.0-5030420261029002` 和 `build:app` 脚本；`package-lock.json` 已同步。

### 运行时后端地址与页面适配

- [runtime.js](../apps/client/src/utils/runtime.js)：
  - 普通 H5 仍优先用 `?server=...` 参数或相对路径 `/api`；
  - 官方 App 分支（`#ifdef APP-PLUS`）读取 `uni.getStorageSync('zhiguo_mobile_server_v2')`，无记录时使用默认 `http://220.160.33.94:8080`；第七版切换到 v2 存储键，避免旧版曾保存的局域网地址覆盖云服务器默认值。`assetUrl` 自动把 `/static/...` 拼成后端绝对地址；
  - `saveAppServerBase` 只接受 http/https origin，并写入本地存储。
- [mine.vue](../apps/client/src/pages/mine/mine.vue)：仅在 App 平台显示“后端服务器”卡片；点击用 `uni.showModal({ editable: true })` 编辑，保存成功后调用 `plus.runtime.restart()`，不改普通 H5 页面。
- [detail.vue](../apps/client/src/pages/detail/detail.vue)、[SpotMap.vue](../apps/client/src/components/SpotMap.vue)：App 平台用 `plus.runtime.openURL` 打开外部地图/OSM 页面；H5 保持 `window.open`；定位失败文案补充了 App 定位权限说明。
- 地图/语音的真机修复见第 7 节：App 地图改用 GCJ-02 纠偏后的高德瓦片；AI 语音改用 App 原生录音并结合原生上传；后端解码 MP3/AMR-WB，并兼容 WAV/PCM。
- [apps/server/.env](../apps/server/.env)：`CORS_ORIGINS` 增加 `null`，兼容官方 App 的本地 `file://` 页面在 H5 `fetch`（AI 语音文件上传）时的来源；`HOST` 保持 `0.0.0.0`，局域网访问和白名单没有放开成 `*`。
- 官方运行时已实测 APK 的 `usesCleartextTraffic=true`、`debuggable=false`，可以访问局域网 HTTP 后端。运行时源码已打进官方 APK，并核对包含默认后端地址、本地存储键、设置入口与 App 专用地图打开逻辑。

## 5. 重新构建官方 App

前置：桌面 HBuilderX 5.34 已登录 DCloud 账号；项目根已安装 Node 依赖并有 Android 自定义签名证书。当前机器已为项目获取 AppID，并把 `apps/client` 导入 HBuilderX。

```powershell
# 1) 安装/更新依赖（包含新增的 uni-app App 编译器）
npm install

# 2) 本地先验证 App 编译
npm run build:app -w @haisi/starter-client
```

由于本仓库是 npm workspaces，`@dcloudio/*` 主要被提升到根目录 `node_modules`，而 HBuilderX 查找本地编译器时要求存在 `apps/client/node_modules/@dcloudio/...`。当前已在本机建立 `apps/client/node_modules/@dcloudio` 到根目录 `node_modules/@dcloudio` 的目录联接；换机器或重新安装依赖后如 HBuilderX 报“node_modules 缺少编译器模块”，先重建这个联接：

```powershell
$clientDeps = 'apps\client\node_modules\@dcloudio'
$rootDeps = (Resolve-Path 'node_modules\@dcloudio').Path
if (-not (Test-Path -LiteralPath $clientDeps)) {
  New-Item -ItemType Junction -Path $clientDeps -Target $rootDeps | Out-Null
}
```

然后在 HBuilderX 中打开已导入的 `client` 项目，选择“发行 → 原生 App-云打包”，平台选 Android，使用自有证书（当前打包使用 [debug.keystore](../apps/mobile-android/debug.keystore)，别名 `androiddebugkey`），包名 `com.zhiguo.tour`；或使用已登录的 HBuilderX CLI `cli pack --project client ...` 提交。DCloud 首次云打包通常还要排队数分钟；下载成功后覆盖保存为 `release/智游中国-官方App.apk`。

**不要重新获取/修改 AppID**：`__UNI__C830F9F` 已绑定当前 DCloud 账号和项目；另外，部分代码使用 `#ifdef APP-PLUS` 条件编译，修改后务必同时跑 `npm run build:client` 和 `npm run build:app -w @haisi/starter-client`。

## 6. 已验证与未验证

- 当前 APK 为 20,092,883 字节；`aapt2` 核对包名、版本号 100、minSdk 26、targetSdk 34、应用名“智游中国”、ABI `arm64-v8a`/`armeabi-v7a`、桌面图标为自定义品牌图标、启动 Activity 与权限清单；`apksigner verify` v2/v3 通过，签名证书 SHA-256 为 `407753D50D7C5A446A8DA231A88E3798EF3B6A15A35E3167E0EBE081944C659C`（与原官方版/轻量壳版相同，可覆盖安装）。重签时 apksigner 清理了旧基座遗留的 3 个 v1 签名条目（并非当前有效签名方案）；当前 APK 以 v2/v3 验证通过。
- APK 内 `assets/apps/__UNI__C830F9F/www/app-service.js`（73,020 字节）已核对包含第二版地图 `"amap"`/`webrd0`、原生 `getRecorderManager`、第三版原生参数 `format:"mp3"`（`duration:3e4,sampleRate:16e3`）、`uni.uploadFile`、第四版 UTF-8 兜底 `String.fromCodePoint` / `AI 回答解析失败` / `AI 回答启动失败`、第五版 App 原生播放 `createInnerAudioContext` / `delivery:"url"` / `音频播放失败，请稍后重试或直接阅读文字。`、第六版首页结果优先布局标记 `results-first` / `搜索结果` / `正在搜索景点`、第七版云服务器默认入口 `http://220.160.33.94:8080` 与 `zhiguo_mobile_server_v2`（旧局域网默认 `http://10.192.38.116:5000` 不再作为默认值）、服务器地址与设置入口；`www` 下 21 个文件与 `apps/client/dist/build/app` 逐字节一致；其中 `pages/index/index.css`（9,163 字节）包含 `.results-first`、`.featured-section`、`.results-section` 与 `order:1`；资源 manifest 的模块包含 `Geolocation`、`Record`、`UniNView`。`usesCleartextTraffic=true`、`debuggable=false`。
- 后端 `pytest` 78 passed；客户端 JS 29 passed（新增第七版默认云服务器地址断言）；`ruff check`、`npm run build:client`、`npm run build:app -w @haisi/starter-client`、`git diff --check` 通过；普通 H5 `http://127.0.0.1:5174/` 渲染检查通过，H5 详情页仍加载 OSM 瓦片且不包含 App 专用的“后端服务器”卡片；从 `null` 和安卓壳来源发起 CORS 预检均返回 200 并匹配来源，局域网 `/api/spots` 返回 53 条、图片为新场景图。公网部署端到端 18 项验收（含 AI SSE 与 TTS 临时音频 URL）全部通过，见 `docs/12-云服务器接入与部署记录.md`。
- **当前第七版尚未在真机/安卓模拟器上由开发侧直接安装运行；前几版真机结论保留如下**：当前机器没有连接的 Android 设备或模拟器；真机用户依次反馈了第二版录音格式错误、第三版 `TextDecoder is not defined`，均已修复；第四版 AI 回答已正常显示，但点击“朗读”提示“当前浏览器不支持音频播放，请直接阅读文字回答。”，据此发布第五版改用 App 原生音频播放器。高德瓦片显示、MP3 录音识别、AI 回答与原生朗读仍需手机端复测验收；第六版首页“默认顺序 / 提交搜索后结果优先 / 清空筛选恢复默认”与第七版首次启动直连云服务器还需在手机上实际确认，H5 移动视口自动化验收见 7.8、7.9。
- 官方版没有完成应用商店上架、隐私合规配置、正式发布签名、App 备案/软著等流程；这些属于发布阶段工作，不影响当前局域网自用安装。

## 7. 第二版真机问题修复（地图与语音）

用户在官方 App 真机上发现两处问题并截图确认：

- 详情页地图区域一直显示“正在加载地图…”，没有底图；
- AI 导游页即使用户已经允许麦克风/录音权限，点击“语音提问”仍报“当前浏览器不支持录音，请使用最新版 Chrome/Edge 并允许麦克风权限”。

两个根因和对应修复如下：

### 7.1 详情页地图：App 改用大陆可访问底图，校正坐标并修状态机

- 根因：`SpotMap.vue` 原来只用手机端 `<image>` 加载 `tile.openstreetmap.org` 的 3×3 远程 PNG；该域名在部分大陆移动网络不可达，且原状态机依赖 `image` 的 load/error 回调、没有区分切换景点/缩放后的旧事件。
- **App 专用底图**：新增 [tiles.js](../apps/client/src/utils/tiles.js)，通过条件编译（`#ifdef APP-PLUS`）让官方 App 选择 `amap`：`https://webrd01..04.is.autonavi.com/appmaptile?...style=8` 的公开栅格瓦片，不依赖地图 SDK Key。`SpotMap.vue` 先调用现有 `wgs84ToGcj02` 将景点原始 WGS84 坐标纠偏为 GCJ-02 再计算瓦片和 marker，避免底图偏移；不使用地图 SDK 密钥、不修改景点坐标/数据库。
- 该方案是无需地图 Key、国内网络可直接访问的瓦片降级方案，不等同于正式高德/腾讯地图 SDK 授权；若后续需要原生 `<map>` 或上架，请申请自己的地图 SDK Key 并在 manifest/开发者中心配置，不要把 Key 写进仓库。当前不伪造/不写死任何 Key。
- **H5 不变**：普通 H5 仍选择 `osm`，继续用 `tile.openstreetmap.org` 和 WGS84 坐标。
- **状态机**：`SpotMap.vue` 每次开始加载记录 attempt、当前瓦片 key 集合；旧瓦片事件被忽略；同次加载 7 秒内无任何瓦片成功即切 `unavailable`，全部瓦片 error 也会提前降级；首张瓦片 load 即进入 ready。降级卡片保留地址/坐标和“重新加载地图”按钮；瓦片卡片底图标注随来源显示“地图数据 © 高德地图”或 OpenStreetMap，保留“在网页地图中打开”、高德/百度导航。
- 9 张高德瓦片已从本机实际请求均返回 HTTP 200（768×768 预览可辨识故宫博物院周边路网）；`mapTiles.test.mjs` 覆盖 H5 OSM、App AMap/GCJ-02、经度环绕、无效坐标与缩放。

### 7.2 AI 语音：App 原生录音 + 原生上传，后端解码 MP3/AMR-WB 并兼容 WAV/PCM

- 根因：`apps/client/src/utils/recorder.js` 的既有录音只调用浏览器 `navigator.mediaDevices.getUserMedia` 与 WebAudio；官方 App 的原生 WebView 并不保证提供这套 H5 API，所以即使系统已授权录音权限仍会抛“当前浏览器不支持录音…”。
- **App 原生录音**：保留 `createWebPcmRecorder`（原 H5 WebAudio 逻辑）不动；新增 `createAppPcmRecorder` 与运行时选择 `createPcmRecorder`：`plus.os` + `uni.getRecorderManager` 可用时走原生录音。第二版曾请求 `format: 'PCM'`，真机回传格式错误后按官方运行时字节码定位（详见 7.5），第三版改为参数 `duration: 30000`、`sampleRate: 16000`、`format: 'mp3'`，由 DCloud HighGradeRecorder/LAME 编码。由于 `uni.getRecorderManager` 单例事件只有一套回调，封装了会话路由/取消等待，支持 `start()`、异步 `stop()`、`cancel()`；原生到 30 秒自动停止时触发 `onLimit`，`stop()` 可立即取得 `{ tempFilePath, size? }`，并处理快速连点、取消后重试、onError、页面卸载。
- **权限**：Android 通过 `plus.android.requestPermissions(['android.permission.RECORD_AUDIO'])` 确认授权结果（`granted` 精确包含该权限才通过）；未授权/被永久拒绝时给出中文权限提示并引导到系统设置，不再提示 Chrome/Edge。保留 manifest 的 Record 模块与 RECORD_AUDIO 权限。
- **AI 页面**：`apps/client/src/pages/ai/ai.vue` 的 `startRecording`/`stopRecording` 增加启动锁、异步 `await recorder.stop()`、识别中状态贯穿停止和上传，防止等待原生回调/上传期间再次开始录音；取消错误静默清理；识别成功仍回填输入并复用原发送逻辑。H5 的 getUserMedia/WebAudio 路径保持不变。
- **App 原生上传**：新增 [asrUpload.js](../apps/client/src/utils/asrUpload.js)（纯函数便于 Node 测试）；`api/ai.js` 的 `recognizeSpeech` 在收到 `{ tempFilePath }` 时走 `uni.uploadFile`：`POST {BASE_URL}/api/speech/asr`，字段 `audio`，`filePath` 为原生临时文件，带 `X-Device-Id`（复用 `getDeviceId()`）与 `Accept: application/json`，不手设 multipart boundary；解析后端 `{code,message,data}`，保留后端真实错误。H5 仍传 Blob 走原 `fetch + FormData`。
- **后端归一**：`apps/server/app/speech.py` 新增 `normalize_asr_pcm`：H5 raw PCM 原样返回；若原生录音输出 WAV，则校验 RIFF/WAVE 的 `fmt ` 与 `data` 块，仅接受 PCM(format=1)、单声道、16000Hz、16bit，剥掉头后返回裸 PCM；对 DCloud Android 实际产出的 MP3（MPEG 帧或 ID3）、AMR-WB/AMR-NB（`#!AMR-WB\n`/`#!AMR\n`，以及 3GP/MP4 `ftyp` 容器）用 PyAV（FFmpeg）解码并重采样为 16kHz 单声道 s16le。`apps/server/app/api/speech.py` 不再盲信 multipart MIME，而按实际文件头/长度校验；同时继续执行最大 30 秒/最短 320 字节和每设备限流。这样 H5 raw PCM、App MP3、旧第二版 AMR-WB、WAV 都走同一讯飞 iat 接口，后端不调用/伪造任何模型输出。
- **新增测试**：`apps/client/tests/mapTiles.test.mjs`（3）、`recorder.test.mjs` 增加 App 原生会话/权限测试（4）、`apps/client/tests/asrUpload.test.mjs`（3）；`apps/server/tests/test_speech_units.py` 增加 WAV 归一、错误格式拒绝、WAV 上传剥头、MP3/AMR 解码、MP3 上传解码、损坏压缩格式 415 等测试，第三版后端新增 2 条（共 14 条后端新用例），并新增小型原生 MP3 样本 `apps/server/tests/fixtures/voice_16k.mp3`。

### 7.3 第二版至第七版验证情况

- `npm run test:client`：28 passed；`uv run pytest -q`：78 passed；`uv run ruff check apps/server/app apps/server/scripts apps/server/tests labs`：通过；`npm run build:client`、`npm run build:app -w @haisi/starter-client`、`npm run build`、`git diff --check`：通过。
- 编译产物核对：`apps/client/dist/build/app/app-service.js` 中有 `"amap"` 选择、高德瓦片域名、原生 `getRecorderManager`/`uni.uploadFile` 路径；`apps/client/dist/build/h5` 中 App 专用上传路径不存在（H5 仍走 OSM + WebAudio/fetch）。H5 详情页 `http://127.0.0.1:5174/#/pages/detail/detail?id=11` 无头 Chrome DOM 确认 18 处 OSM 瓦片引用、OSM 标注、不是高德标注，且不处于 loading/fallback。第六版另对 H5 首页手机视口（390px）做了 18 项自动化检查（默认/搜索/空结果/筛选/清空/加载更多/下拉刷新状态保留/无横向溢出/无运行时错误），全部通过，详见 7.8。
- 当前（第七版）APK 沿用“官方运行时基座 + 本地最新 App 资源 + 同一调试证书重签”的方式生成（云打包尝试经过与未完成项见 7.4），仍使用包名 `com.zhiguo.tour`、AppID `__UNI__C830F9F`、同一调试证书和 versionCode 100；覆盖旧版即可。最终大小、SHA-256 与 APK 内嵌检查见第 6 节，第六版与第七版变更及验证见 7.8、7.9。
- **仍需真机验证**：本次没有可用安卓设备由开发侧直接连接，手机端第二版触发录音格式错误（已由第三版修正），第三版触发 `TextDecoder is not defined`（已由第四版修正），第四版朗读提示不支持音频播放（已由第五版修正）。请重点复测：① 安装第六版后进入 AI 页，先发送问题确认回答正常、不再出现 `TextDecoder is not defined`（第四版已确认回答可显示）；② 点击回答下方“朗读”，确认变为“停止朗读”并能从手机扬声器听到 MP3，再点一次应停止；③ 第三版的原生 MP3 录音提问仍可识别并发送；④ 详情页高德底图加载与缩放、首页/我的/后端服务器地址、H5 桌面地图与文字 AI 无回归；⑤ 首页首次进入为“精选推荐→全国景点”，点击搜索/切换筛选后结果紧邻筛选卡、精选推荐移到底部，清空筛选恢复默认。若 App 内置请求不提供分块回调，回答会在服务端整段完成后显示，这是当前 App 端兼容路径；若仍有问题，反馈当时版本、操作与底部提示。

### 7.4 第二版云打包尝试与最终 APK 生成方式（必须知悉）

- 修复代码后确实向 HBuilderX 5.34 / DCloud 云打包提交了任务，但当时处于晚间高峰：传统队列先后显示 202 位（预计 34 分钟）、250 位（预计 48 分钟）。首次排队任务因等待超时被取消；随后使用 `safemode=true`（安心打包）等待约 45 分钟后成功返回一个下载链接。
- **该云打包返回文件未采用**：核对发现它只有 800 个 ZIP 条目，`assets/apps/__UNI__C830F9F/www/` 里只有 `manifest.json`，缺少 `app-service.js`、页面 CSS、框架脚本等全部 App 资源，且签名证书变为另一张（证书 SHA-256 `b01d0618…`，不是原包的 `407753d5…`），既无法正常运行也无法覆盖升级。这是云打包/安心打包流程返回的异常结果，不能当作修复版交付；已丢弃，临时云任务也已取消。没有把该异常结果写成成功或放进 release。
- 为不让修复继续卡在 48 分钟队列里，最终交付的 [智游中国-官方App.apk](../release/智游中国-官方App.apk) 由以下可核验步骤构成：
  1. 取之前由 HBuilderX / DCloud 正常云打包成功、内容完整的官方 App 运行时整包作为基座（原生 Dex、SDK、AndroidManifest、品牌图标、权限与模块均不变）。
  2. 在项目根运行 `npm run build:app -w @haisi/starter-client` 得到最新的本地 App 编译产物 `apps/client/dist/build/app/`（21 个文件，69,360 字节的 `app-service.js` 含本轮地图/语音修复）。
  3. 将该目录的 21 个文件完整替换进基座 APK 的 `assets/apps/__UNI__C830F9F/www/`；用与基座相同的 [debug.keystore](../apps/mobile-android/debug.keystore)（别名 `androiddebugkey`）对整包重新 v2/v3 签名并 zipalign。核对签名证书 SHA-256 为 `407753…`（与旧版相同），`www` 文件逐字节等于本地编译产物，APK 可正常校验签名与包元数据。
- 因此：**代码修复、本地 App 编译、资源替换和签名完成并验证；要求的“修复后重新云打包整包”未在本次完成**（安心打包结果异常且高峰队列过长）。如果后续必须由云端重新生成整包，请等队列空闲后用第 5 节方式重新打包；预期产出的资源与当前本地编译一致。若你要马上在手机上测试修复，使用当前 release 目录中这份已重签的 `智游中国-官方App.apk` 即可。

### 7.5 第三版真机复测反馈：原生录音实际是 AMR-WB/MP3，不是 raw PCM

- 用户安装第二版后复测：AI 页不再出现浏览器 getUserMedia 的旧错误（用户同时附上了旧版截图说明原始现象），而是收到后端 `415` 文案 **“录音格式不受支持，请重新录音”**。旧截图里的“当前浏览器不支持录音，请使用最新版 Chrome/Edge…”属于尚未升级的旧版包，第二版/第三版已改走原生录音，不再显示该浏览器提示。
- **定位过程（不依赖猜测）**：从正常云打包基座 APK 反编译 DCloud 运行时 `io.dcloud.feature.audio` 类核对：
  - `AudioRecorderMgr.startRecorder` 仅在 `format` 为 `mp3`/`aac` 时走 `HighGradeRecorder`（内置 LAME/AAC 编码）；`format='PCM'` 或 `wav` 会落入旧 `AudioRecorder`，使用 Android `MediaRecorder`。
  - `AudioRecorder` 构造器只按采样率选择输出：`16000Hz` → `setOutputFormat(4)`/`setAudioEncoder(2)`，即 `AMR_WB`；`8000Hz` → `RAW_AMR/AMR_NB`；`44100Hz` → `THREE_GPP/AAC`；且文件名仍按请求的 `format` 后缀（所以可能看到 `.PCM` 扩展名但内容其实是 `#!AMR-WB\n`）。第二版请求 `format:'PCM', sampleRate:16000` 因此产出 AMR-WB；旧后端 `normalize_asr_pcm` 把所有 `#!AMR` 当不支持的压缩格式拒绝，正是该 415 的来源。
- **第三版代码修正**：
  - App 端 `recorder.js` 原生录音请求改为 `format: 'mp3'`、`sampleRate: 16000`、`duration: 30000`；使用 DCloud 支持的内置 HighGradeRecorder/LAME 路径。新 `app-service.js` 中已确认参数为 `{duration:3e4,sampleRate:16e3,format:"mp3"}`，不再有 `format:"PCM"`。
  - 后端 [speech.py](../apps/server/app/speech.py) 使用 PyAV/FFmpeg 解码：MP3（原始帧或带 ID3）、AMR-WB/AMR-NB（raw header）、3GP/MP4 `ftyp` 音频统一解码并重采样到 16kHz/单声道/s16le；WAV 继续校验后剥头，H5 raw PCM 原样通过；损坏/非法压缩数据仍返回 415 可读提示。新增依赖 `av>=17.1.0`，已同步 `pyproject.toml`、`uv.lock`、`apps/server/requirements.txt`（按 Python 版本选择 17.1.0/18.1.1/19.1.0 wheels）。
  - **已停掉并重启后端服务**使 PyAV 解码生效；第二版 App 仍安装在手机上时，它发出的 AMR-WB 现在也应能被识别，可先直接重试语音；第三版 APK 供需要 MP3 原生路径或重新安装时使用。
- **第三版验证**：新增原生 MP3 测试音 fixture（16kHz/单声道/32kbps，0.15 秒，4032 解码样本 = 8064 字节 PCM）和 FFmpeg FATE `seed-12k65.awb` 实测：3GP AMR-WB 解码为 327680 字节（10.24 秒）；提取其 audio packets 后加 `#!AMR-WB\n` 的 raw AMR-WB 同样解码为 327680 字节且非零。`pytest` 77 passed、客户端 JS 21 passed、构建与 `git diff --check` 通过；第三版当时 release APK 大小 20,158,618 字节，SHA-256 `76D60FE90FC1375D54CE1507D0D0F29C3B0499C931005A04D0C3871B656DDFE7`，签名证书仍为 `407753…`，APK 内嵌 `www` 与当时最新本地 App 构建一致。第三版没有重新发起云打包，仍采用 7.4 所述本地资源替换 + 原证书重签方式。

### 7.6 第四版真机复测反馈：App WebView 缺少 TextDecoder，AI 回答停在“正在思考”

- 用户安装第三版后反馈：语音已能识别并发出问题，但 AI 回答气泡一直显示“正在思考…”，同时弹出/显示 `TextDecoder is not defined`。旧第二版的浏览器录音提示不再出现。
- **根因**：`apps/client/src/utils/stream.js` 的 `createSseParser` 在启动时直接 `new TextDecoder('utf-8')`，`apps/client/src/api/ai.js` 的 `decodeChunk` 也直接使用 `new TextDecoder()`。官方 App 的 WebView 没有全局 `TextDecoder`，`streamAiChat` 在发出请求前/解析响应时抛异常，导致 `streaming` 停留在 true、按钮一直显示停止且没有助手回答。官方 `uni.request` 文档的 `enableChunked` 标注为微信小程序能力；App 端即使没有 `onChunkReceived`，完整 SSE 响应到达 `success` 后也会由同一个解析器处理。
- **第四版修正**：
  - 新增 `apps/client/src/utils/utf8.js`：优先原生 `TextDecoder`，不存在或不可构造时用纯 JS 流式 UTF-8 解码。兜底兼容跨网络块被拆开的三/四字节汉字与 emoji、UTF-8 BOM 去除、非法/截断序列替换为 U+FFFD、flush；同时提供 `ArrayBuffer`/视图/跨 realm 兼容的 `toUint8Array` 与整段 `decodeUtf8`。
  - `stream.js` 与 `api/ai.js` 改走该兼容层；`streamAiChat` 的 `success` 与 `onChunkReceived` 解析加异常边界：解析失败会 `finish(RequestError('AI 回答解析失败，请稍后重试'))` 并 abort，保证 UI 退出“正在思考”，不再卡死；`ai.vue` 对 `streamAiChat` 同步启动异常也恢复气泡/输入状态并显示“AI 回答启动失败，请稍后重试”。
  - H5 有原生 `TextDecoder` 时仍走原生快速路径；普通 H5 的流式分块回调不变。官方 App 若不支持分块回调，则整段回答在请求完成后一次解析显示。
- **第四版验证**：新增 `apps/client/tests/utf8.test.mjs` 5 条用例（原生与纯 JS 逐字节拆包的中文/emoji、BOM/非法/截断、全局无 TextDecoder 的 `decodeUtf8`、无 TextDecoder 的 SSE 任意 5 字节切块/CRLF、字符串块/噪声帧），客户端 JS `26 passed`；后端 `77 passed`，`ruff`、H5/App 构建、完整 `npm run build`、`git diff --check` 通过。第四版当时 APK 内嵌 `app-service.js`（71,342 字节）已确认含 UTF-8 兜底 `String.fromCodePoint`、`typeof TextDecoder` 保护、`AI 回答解析失败`/`AI 回答启动失败` 文案；第四版当时大小 20,158,618 字节，SHA-256 `6838EA30D65280A3D6B1ED8CCB3A663516B3A4CABE1EAEE807AC3E1B5239F20A`，签名证书仍为 `407753…`，包名/versionCode/模块不变；仍采用 7.4 的官方运行时基座 + 最新本地资源替换 + 同证书重签方式，未重新云打包。

### 7.7 第五版真机复测反馈：App WebView 没有 Audio，朗读按钮改用原生播放器

- 用户安装第四版后反馈：AI 回答已能完整显示且不再卡在“正在思考”，但回答下方点击“朗读”后，页面底部提示 **“当前浏览器不支持音频播放，请直接阅读文字回答。”**。
- **根因**：`ai.vue` 的 `toggleSpeak` 只在 `typeof Audio === 'undefined'` 时直接提示不支持；官方 App 的 WebView 即使已有正常 UI/TextDecoder 兜底，也不保证暴露 HTML5 `Audio` 构造器，且原 H5 分支用 `new Audio(data:audio/mpeg;base64,...)` 依赖浏览器解码 data URL。后台 `/api/speech/tts` 实际已合成成功返回 base64，问题在 App 端播放能力，不是讯飞 TTS 不可用。
- **第五版修正**：
  - 后端 [api/speech.py](../apps/server/app/api/speech.py)：POST `/api/speech/tts` 新增可选 `delivery` 字段，默认 `base64`（H5 原样不变）；`delivery: "url"` 时把已合成 MP3 暂存进程内存 `_TTS_AUDIO_CACHE`，用 `secrets.token_urlsafe(24)` 生成随机 token，TTL 300 秒、最多 64 条，返回 `{audio_url: "/speech/tts/audio/<token>.mp3", mime: "audio/mpeg"}`。新增 GET `/api/speech/tts/audio/<token>.mp3` 返回 `audio/mpeg` 字节，供不能自定义请求头的原生播放器读取；随机 token 不可枚举且 5 分钟过期，不暴露账号凭据/Key/场景密钥，过期/非法 token 返回 404 “语音文件已过期，请重新朗读”。`delivery` 非法值返回 400。后端已重启加载该路由。
  - 客户端 `api/ai.js` 新增 `synthesizeSpeechForApp(text)`（POST JSON `{text, delivery:"url"}`，把相对 `audio_url` 用 `BASE_URL` 拼成 App 后端绝对地址）；`utils/tts.js` 的 `resolveTtsAudioUrl` 处理 `/api` 前缀与斜杠，避免重复或丢失 `/api`。
  - `ai.vue` 的 `toggleSpeak` 通过 `#ifdef APP-PLUS` 选择原生路径：调用 `uni.createInnerAudioContext()`（官方 App 运行时内部即 `plus.audio.createPlayer`），设置 `src` 为上述 MP3 URL 并 `play()`；监听 `onPlay/onEnded/onError`，20 秒启动超时，失败给出中文提示，`stopSpeaking` 调用 `stop()/destroy()`，重播/结束/离开页面均释放；用 `speechSeq` 防止切换朗读或停止后的旧异步回调再次启动播放。H5 分支仍保留 `Audio(data:base64)` 播放。App 不再走 `typeof Audio === 'undefined'` 直接拒绝，H5 的“浏览器不支持音频播放”提示不变。
- **第五版验证**：后端新增 `test_tts_url_delivery_serves_temporary_mp3_for_app_player`（默认 base64 不变、`delivery:"url"` 只返回 audio_url、GET 无需设备头返回同一 MP3/audio/mpeg/max-age、错误 token 404、非法 delivery 400 且不调用合成）；客户端新增 `ttsAudio.test.mjs` 2 条 URL 拼接用例。最终回归：客户端 JS `28 passed`、后端 `78 passed`、`ruff`、H5/App 构建、完整 `npm run build`、`git diff --check` 均通过。第五版当时 APK 内嵌 `app-service.js`（72,508 字节）已确认含 `createInnerAudioContext`、`delivery:"url"`、`audio_url` 与音频失败文案；`www` 21 个文件与第五版当时本地构建一致。第五版 APK 大小 20,158,618 字节，SHA-256 `CB712963764B9701FBA3E5CB6B07D04B5486739F9FFCD421DFF7DD954B02273A`，包名 `com.zhiguo.tour`、AppID `__UNI__C830F9F`、versionCode 100、签名证书 `407753…` 均不变；仍采用 7.4 的官方运行时基座 + 最新本地资源替换 + 同证书重签方式，未重新云打包。
- **仍需真机确认**：开发侧无安卓设备直接试听，但后端 URL 返回、客户端 URL 拼接、App 编译产物已覆盖；请安装最新第七版后点“朗读”，确认扬声器实际出声、再次点击可停止。第四版已在手机上确认 AI 回答显示正常；朗读能力自第五版引入并保留到第七版（第四版内的旧分支仍会直接提示不支持音频播放）。

### 7.8 第六版首页搜索结果展示顺序优化

- **体验问题**：用户端首页搜索或筛选后，列表仍位于“精选推荐”之后，用户必须滑过多张推荐卡片才能看到结果；要求搜索/筛选生效时结果紧跟筛选卡下方，精选推荐整块移到结果之后，默认首页仍保持“精选推荐 → 全国景点”。
- **第六版修改（仅前端首页，无后端/API/数据库改动）**：
  - 修改 [apps/client/src/pages/index/index.vue](../apps/client/src/pages/index/index.vue)：将输入框草稿 `keyword` 与已提交查询 `effectiveKeyword` 分开，只有点击“搜索”或键盘搜索才更新已提交关键词；`buildParams` 使用 `effectiveKeyword`，仅在输入框打字不会触发重排。
  - 新增 `isResultMode`，由已提交关键词、省份、城市、类型、`onlyRecommend` 决定；搜索结果区与精选推荐分别包在 `.results-section`、`.featured-section`，外层 `.content-sections.results-first` 使用 flex `order` 做真实视觉顺序切换，默认顺序不变。
  - 结果模式下标题/Kicker 显示“搜索结果 / SEARCH RESULTS”，空态、加载态、失败重试、分页都留在结果区；加载文案为“正在搜索景点…”。清空筛选同时清空输入框草稿、已提交关键词和全部筛选项；`quickRecommend` 清空两处关键词；下拉刷新继续使用已提交条件并保持结果优先布局。
  - 结果模式禁用整页 `onReachBottom` 自动翻页，避免用户滑到底部精选推荐时把下一页结果插到上方引发跳屏；结果列表内“加载更多”按钮仍可用。默认模式仍保留触底自动分页。
- **验证结果**：
  - `npm run test:client`：28 passed；`uv run pytest -q`：78 passed；`uv run ruff check apps/server/app apps/server/scripts apps/server/tests labs`：All checks passed；`npm run build:client`、`npm run build:app -w @haisi/starter-client`、`git diff --check`：通过。
  - H5 实测（本地服务 `http://127.0.0.1:5174/`、无头 Chrome 390×844 移动视口）：**18 项检查全部通过**。默认时“精选推荐”在“全国景点”之前；只输入“山”不提交不重排；提交后 25 个结果的标题紧跟筛选卡，首屏 8 条，精选推荐位于结果列表与分页之后；标题切换“搜索结果”、加载/空态（搜索 `zzzzzz`）位于筛选卡下；只看推荐、查看全部推荐、清空筛选、从空态清空均正常；结果模式触底不自动追加、点击“加载更多”从 8 条增至 16 条；刷新后仍保留已提交关键词、结果数 25 与结果优先布局；默认模式触底自动分页仍生效；无横向溢出（scrollWidth=390）与运行时错误。
  - App 编译产物：`app-service.js` 由 72,508 增至 **73,017 字节**，`pages/index/index.css` 由 8,863 增至 **9,163 字节**，其余 19 个 `www` 文件逐字节未变；APK 内嵌文件与 `apps/client/dist/build/app` 的 21 个文件逐字节一致，资源内已确认包含 `results-first`、`搜索结果`、`正在搜索景点` 与 `.results-section`/`.featured-section` 的 `order:1/2` 样式。
  - 第六版 APK 仍以第五版完整官方运行时为基座，只替换 `assets/apps/__UNI__C830F9F/www/` 的 21 个本地构建文件，使用同一 [debug.keystore](../apps/mobile-android/debug.keystore)（别名 `androiddebugkey`）重签并 `zipalign -p 4`。重签后 `aapt2 dump badging` 与第五版输出逐行一致（包名 `com.zhiguo.tour`、versionCode 100、versionName 1.0.0、minSdk 26、targetSdk 34、应用名/图标/ABI/权限不变）；`apksigner verify` 的 v2、v3 均通过，签名证书 SHA-256 仍为 `407753D5…9C659C`；`zipalign -c -p 4` 通过。非 `www` 的业务条目（Manifest、DEX、资源、原生库等）逐字节未变；旧基座遗留的 3 个 v1 签名条目（`META-INF/ANDROIDD.RSA`、`ANDROIDD.SF`、`MANIFEST.MF`）由 apksigner 清理，当前包以 v2/v3 签名，适用于 minSdk 26。新 APK 大小 **20,092,883 字节**，SHA-256 `793EFDEC03F6834915CA6045CEF51CF29E2DAD8A2E75DAF1CAF798C9457E7FC1`，可直接覆盖安装第五版（同包名、同证书、versionCode 相同 100）。
- **仍需真机确认**：开发侧没有连接 Android 设备/模拟器，第六版只完成 H5 浏览器实测、App 编译产物与 APK 静态/签名校验，尚未在手机上实际安装走查；请安装第六版后在首页验证默认顺序、输入不提交不重排、提交搜索后结果紧跟筛选卡、精选推荐在结果后、清空筛选恢复默认，并同时复测第五版遗留的朗读/录音/地图在真机上的表现。

### 7.9 第七版：默认后端指向云服务器并重新打包

- **背景**：云服务器已部署完成，公网入口为 `http://220.160.33.94:8080`。第六版默认后端仍是局域网 `http://10.192.38.116:5000`，且旧版本地存储键可能保留局域网地址，手机离开电脑 WiFi 后需要手动修改后端服务器地址。
- **第七版修改**：
  - [apps/client/src/utils/runtime.js](../apps/client/src/utils/runtime.js)：`DEFAULT_APP_SERVER` 改为已部署云服务器 `http://220.160.33.94:8080`；存储键切换为 `zhiguo_mobile_server_v2`，避免旧版保存的局域网地址覆盖新的云服务器默认值。用户在“我的 → 后端服务器”里保存的自定义地址（新键）仍然有效；普通 H5 继续使用相对 `/api`、`/static` 路径，不受默认值影响。
  - [apps/client/tests/runtime.test.mjs](../apps/client/tests/runtime.test.mjs)：新增“官方 App 默认后端指向已部署的云服务器 H5/API 入口”断言。
  - 未改后端、API、数据库、首页布局或 Android 图标/权限；`versionCode 100 / versionName 1.0.0` 与包名 `com.zhiguo.tour` 保持不变。
- **验证结果**：
  - `npm run test:client`：**29 passed**（原 28 项 + 默认云服务器地址 1 项）；`npm run build:client`、`npm run build:app -w @haisi/starter-client`、`git diff --check` 通过。后端未改，沿用本轮已执行的 `pytest` 78 passed、`ruff check` 通过及公网 18 项端到端验收。
  - 以第六版 APK 为基座重签（同一 [debug.keystore](../apps/mobile-android/debug.keystore)、同一证书）：仅替换 `www` 下 21 个文件；其中仅 `app-service.js` 变化（73,017 → **73,020 字节，+3 字节**），包含 `http://220.160.33.94:8080`、`zhiguo_mobile_server_v2`，不再包含旧默认 `http://10.192.38.116:5000`；其余 20 个 `www` 文件及全部非 `www` 条目（Manifest、DEX、资源、原生库等）逐字节不变；`www` 与最新 `apps/client/dist/build/app` 一致。
  - `aapt2 dump badging` 与第六版逐行一致（包名、versionCode 100、versionName 1.0.0、minSdk 26、targetSdk 34、应用名/图标/ABI/权限均不变）；`apksigner verify` v2/v3 通过，签名证书 SHA-256 仍为 `407753D5…9C659C`；`zipalign -c -p 4` 通过。新 APK 大小 **20,092,883 字节**，SHA-256 `C448E0570EFC0750D5F84450FCA65F58B6A5FBB2BE0617169A2E968EB02635B3`。
  - 第七版已上传到云服务器 `http://220.160.33.94:8080/download/zhiguo-v7.apk`，远端 `sha256sum` 与本地一致；第六版 `zhiguo-v6.apk` 保留供回滚。本地 `release/智游中国-官方App.apk` 同步更新为第七版。
- **仍需真机确认**：当前无 Android 设备/模拟器连接，第七版未在手机上实际安装运行；请覆盖安装后在云服务器在线时首次打开 App，确认无需改地址即可加载首页；若此前已保存过自定义地址，仍可在“我的 → 后端服务器”改回 `http://220.160.33.94:8080`。旧版遗留的朗读/录音/地图真机复测项仍建议一并验证。
