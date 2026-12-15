import { API } from '@haisi/starter-contracts'
import { del, get, post, put } from '../utils/request'

/** 当前设备游客资料（首次访问自动建号）。加载失败由页面渲染错误态。 */
export function fetchMe(options = {}) {
  return get(API.me, null, { showError: false, ...options })
}

/** 修改昵称/头像；后端忽略 status 等非白名单字段。 */
export function updateMe(data, options = {}) {
  return put(API.me, data, options)
}

/** 我的收藏分页。 */
export function fetchFavorites(params = {}, options = {}) {
  return get(API.favorites, params, { showError: false, ...options })
}

/** 收藏景点（幂等，重复调用库内仍只有 1 行）。 */
export function addFavorite(spotId, options = {}) {
  return post(API.favorites, { spot_id: spotId }, options)
}

/** 取消收藏（幂等）。 */
export function removeFavorite(spotId, options = {}) {
  return del(`${API.favorites}/${spotId}`, null, options)
}

/** 查询某景点收藏状态。 */
export function fetchFavoriteStatus(spotId, options = {}) {
  return get(API.favoriteStatus, { spot_id: spotId }, { showError: false, ...options })
}

/** 提交 GPS 打卡；distance/radius 由后端重算，页面不传。 */
export function createCheckin(payload, options = {}) {
  return post(API.checkins, payload, options)
}

/** 我的打卡分页（时间倒序）。 */
export function fetchMyCheckins(params = {}, options = {}) {
  return get(API.checkinsMine, params, { showError: false, ...options })
}
