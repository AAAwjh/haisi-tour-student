/**
 * 管理端请求函数集合。
 *
 * 职责：把后端接口包装成页面可直接 await 的函数，路径统一取自 @haisi/starter-contracts。
 * 依赖：../utils/request（Axios 实例，负责 token、统一响应与错误提示）、packages/contracts 的 API 常量。
 * 被谁依赖：stores/auth.js 与后续新增的页面。
 *
 * 扩展注意：新接口先确认后端路由，再把路径加进 packages/contracts 的 API，
 * 然后在这里补一个函数；返回值已经是后端 data 字段，页面不用再解一层。
 */
import { API } from '@haisi/starter-contracts'
import request from '../utils/request'

/**
 * 探测后端与数据库连通状态，用于起点页自检。
 * suppressError: 起点页自己渲染连接状态，不额外弹全局错误提示。
 * @returns {Promise<{ status: string, db: string, version: string }>}
 */
export function fetchHealth() {
  return request.get(API.health, { suppressError: true })
}

/**
 * 管理员登录。
 * @param {{ username: string, password: string }} data 登录表单
 * @returns {Promise<{ token: string, admin: object }>} 由 auth store 负责落地保存
 * @throws 凭证错误时 code 为 401；其余失败由 request 统一提示
 */
export function login(data) {
  return request.post(API.adminLogin, data)
}

/**
 * 拉取当前登录管理员资料，用于刷新页面后确认 token 仍然有效。
 * @returns {Promise<object>} 管理员信息
 */
export function fetchMe() {
  return request.get(API.adminMe)
}

/**
 * 通知后端结束会话。
 * suppressError: 退出时后端失败不该再弹一条错误，本地登录态仍会被清掉。
 * @returns {Promise<void>}
 */
export function logout() {
  return request.post(API.adminLogout, null, { suppressError: true })
}

/**
 * 修改当前管理员密码。
 * @param {{ current_password: string, new_password: string }} data 新旧密码
 * @returns {Promise<void>} 后端不会主动作废旧 token；前端清会话后重新登录
 */
export function changePassword(data) {
  return request.put(API.adminPassword, data)
}

/**
 * 景点管理列表（含下架），返回 { list, page, page_size, total }。
 * @param {{ page: number, page_size: number, keyword?: string, province?: string, city?: string, district?: string, category?: string, status?: number|string }} params
 */
export function fetchAdminSpots(params) {
  return request.get(API.adminSpots, { params })
}

/** 新增景点，返回 { id }。 */
export function createSpot(data) {
  return request.post(API.adminSpots, data)
}

/** 修改景点，返回 { id }。 */
export function updateSpot(id, data) {
  return request.put(`${API.adminSpots}/${id}`, data)
}

/** 删除景点；有关联数据时后端 409，关联计数在 error.data。 */
export function deleteSpot(id) {
  return request.delete(`${API.adminSpots}/${id}`)
}

/** 上下架：status 0|1。 */
export function changeSpotStatus(id, status) {
  return request.patch(`${API.adminSpots}/${id}/status`, { status })
}

/** 修改排序值。 */
export function changeSpotSort(id, sort_order) {
  return request.patch(`${API.adminSpots}/${id}/sort`, { sort_order })
}

/** 上传图片（multipart 字段 file），返回 { url, filename, size }。 */
export function uploadImage(file) {
  const form = new FormData()
  form.append('file', file)
  return request.post(API.adminUpload, form)
}

/** 讲解词管理列表（带 spot_name）。 */
export function fetchAdminGuides(params) {
  return request.get(API.adminGuides, { params })
}

/** 新增讲解词，返回 { id }。 */
export function createGuide(data) {
  return request.post(API.adminGuides, data)
}

/** 修改讲解词，返回 { id }。 */
export function updateGuide(id, data) {
  return request.put(`${API.adminGuides}/${id}`, data)
}

/** 删除讲解词。 */
export function deleteGuide(id) {
  return request.delete(`${API.adminGuides}/${id}`)
}

/** 管理端用户分页（昵称/设备号关键词、启停状态）。 */
export function fetchAdminUsers(params) {
  return request.get(API.adminUsers, { params })
}

/** 管理端启停用户：status 0|1。 */
export function changeUserStatus(id, status) {
  return request.patch(`${API.adminUsers}/${id}/status`, { status })
}

/** 管理端打卡记录分页（复用筛选条件）。 */
export function fetchAdminCheckins(params) {
  return request.get(API.adminCheckins, { params })
}

/** 导出打卡 CSV（Blob，页面配合 downloadResponse 保存）。 */
export function exportAdminCheckins(params) {
  return request.get(API.adminCheckinsExport, { params, responseType: 'blob' })
}

/** 管理端 AI 问答日志分页（支持景点、差评状态与关键词筛选）。 */
export function fetchAdminAiLogs(params) {
  return request.get(API.adminAiLogs, { params })
}

/** 管理端 AI 问答日志详情（含 provider、model 与 error_msg）。 */
export function fetchAdminAiLogDetail(id) {
  return request.get(`${API.adminAiLogs}/${id}`)
}

/** 标记/取消差评：isBad 为 true 或 false。 */
export function markAiLogBad(id, isBad) {
  return request.patch(`${API.adminAiLogs}/${id}/bad`, { is_bad: isBad })
}

/**
 * 管理端运营数据看板（只读聚合）。
 * suppressError: 页面用内联错误态承载失败提示，避免再弹一条全局 toast。
 * @returns {Promise<object>} { overview, checkin_trend, top_checkin_spots, top_favorite_spots, recent_checkins }
 */
export function fetchAdminDashboard() {
  return request.get(API.adminDashboard, { suppressError: true })
}
