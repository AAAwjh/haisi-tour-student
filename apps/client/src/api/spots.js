import { API } from '@haisi/starter-contracts'
import { get } from '../utils/request'

/** 公开景点列表：page/page_size/keyword/province/city/district/category/recommend。 */
export function fetchSpots(params = {}) {
  return get(API.spots, params, { showError: false })
}

/** 首页轮播：推荐的上架景点列表。 */
export function fetchSpotBanners() {
  return get(API.spotBanners, null, { showError: false })
}

/** 筛选栏候选：{ categories, districts, provinces, cities, regions }。 */
export function fetchSpotFilters() {
  return get(API.spotFilters, null, { showError: false })
}

/** 景点详情：含 guides 与 is_favorite。 */
export function fetchSpotDetail(id) {
  return get(`${API.spots}/${id}`, null, { showError: false })
}

/** 景点讲解词分页（详情页已直接带 guides，这里留给后续独立讲解词页）。 */
export function fetchSpotGuides(id, params = {}) {
  return get(`${API.spots}/${id}/guides`, params, { showError: false })
}
