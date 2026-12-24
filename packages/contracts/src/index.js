/**
 * 管理端与用户端共用的接口路径常量；服务端按同一路径提供接口，不导入本包。
 *
 * 这里的值都是后端 /api 前缀之后的相对路径：管理端 request.js 以 /api 为 baseURL，
 * 用户端 request.js 也按同样约定拼接。新增接口时在这里加常量，两端引用同一个名字；
 * 不要修改已有常量的含义。
 */
export const API = {
  // GET /api/health：健康检查。管理端起点页（WelcomeView）与用户端起点页均用它探测后端与数据库状态。
  health: '/health',
  // POST /api/admin/login：管理员登录并获取 JWT。使用端：管理端 src/api/index.js 的登录请求。
  adminLogin: '/admin/login',
  // GET /api/admin/me：取当前登录管理员。使用端：管理端 src/api/index.js，用于校验登录态与读取账号信息。
  adminMe: '/admin/me',
  // POST /api/admin/logout：退出登录。使用端：管理端 src/api/index.js 的退出请求。
  adminLogout: '/admin/logout',
  // PUT /api/admin/me/password：修改当前管理员密码。使用端：管理端 src/api/index.js 的改密请求。
  adminPassword: '/admin/me/password',
  // GET /api/spots：公开景点列表；详情/讲解词用 `${API.spots}/${id}` 拼接。
  spots: '/spots',
  // GET /api/spots/banners：首页轮播景点（后台轮播标记优先，推荐景点补足）。
  spotBanners: '/spots/banners',
  // GET /api/spots/filters：用户端筛选栏的省份/城市/类型/区域候选。
  spotFilters: '/spots/filters',
  // GET/POST /api/admin/spots：管理端景点列表与新增；动态路径由管理端 api 拼接。
  adminSpots: '/admin/spots',
  // GET/POST /api/admin/guides：管理端讲解词列表与新增。
  adminGuides: '/admin/guides',
  // POST /api/admin/upload：管理端图片上传（multipart 字段 file）。
  adminUpload: '/admin/upload',
  // GET/PUT /api/me：当前设备游客资料；首次访问后端会自动建号。
  me: '/me',
  // GET/POST /api/favorites：我的收藏与收藏；DELETE 用 `${API.favorites}/${spot_id}`。
  favorites: '/favorites',
  // GET /api/favorites/status?spot_id=：查询某个景点是否已收藏。
  favoriteStatus: '/favorites/status',
  // POST /api/checkins：GPS 打卡；GET /api/checkins/mine 见 checkinsMine。
  checkins: '/checkins',
  // GET /api/checkins/mine：我的打卡分页。
  checkinsMine: '/checkins/mine',
  // GET /api/admin/users、PATCH `${API.adminUsers}/${id}/status`：用户管理与启停。
  adminUsers: '/admin/users',
  // GET /api/admin/checkins：管理端打卡筛选分页。
  adminCheckins: '/admin/checkins',
  // GET /api/admin/checkins/export：管理端打卡 CSV 导出（复用筛选、不分页）。
  adminCheckinsExport: '/admin/checkins/export',
  // GET /api/ai/welcome?spot_id=：AI 导游欢迎语与快捷问题。
  aiWelcome: '/ai/welcome',
  // POST /api/ai/chat：AI 导游流式问答（SSE）。
  aiChat: '/ai/chat',
  // POST /api/speech/tts：讯飞语音合成代理，返回 MP3 base64。
  speechTts: '/speech/tts',
  // POST /api/speech/asr：讯飞语音听写代理，上传 PCM 录音。
  speechAsr: '/speech/asr',
  // GET /api/admin/ai-logs：管理端 AI 问答日志；详情/差评用 `${API.adminAiLogs}/${id}...` 拼接。
  adminAiLogs: '/admin/ai-logs',
  // GET /api/admin/dashboard：管理端运营看板（只读聚合，含总览、趋势与排行）。
  adminDashboard: '/admin/dashboard'
}
