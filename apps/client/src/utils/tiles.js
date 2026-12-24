/**
 * 景点详情地图瓦片纯函数。
 *
 * H5 保持 OpenStreetMap + WGS84；官方 App 使用大陆可访问的高德公开栅格瓦片，
 * 并先将景点 WGS84 坐标转为 GCJ-02，否则 marker 与底图会偏移数百米。
 */

import { wgs84ToGcj02 } from './map.js'

export const OSM_ATTRIBUTION = '地图数据 © OpenStreetMap 贡献者'
export const AMAP_ATTRIBUTION = '地图数据 © 高德地图'

const TILE_SIZE = 256
const MIN_ZOOM = 0
const MAX_ZOOM = 19

/** 经度转瓦片横坐标（可带小数，用于居中偏移）。 */
export function lngToTileX(lng, zoom) {
  return ((lng + 180) / 360) * 2 ** zoom
}

/** 纬度转瓦片纵坐标（可带小数，用于居中偏移）。 */
export function latToTileY(lat, zoom) {
  const rad = (lat * Math.PI) / 180
  return ((1 - Math.log(Math.tan(rad) + 1 / Math.cos(rad)) / Math.PI) / 2) * 2 ** zoom
}

/**
 * 生成以景点为中心的 3×3 瓦片。
 * @param {number} lng 景点经度（原始 WGS84）
 * @param {number} lat 景点纬度（原始 WGS84）
 * @param {number} zoom 缩放级别
 * @param {'osm'|'amap'} provider 底图提供方
 * @returns {{key: string, src: string, style: {left: string, top: string}}[]}
 */
export function buildMapTiles(lng, lat, zoom, provider = 'osm') {
  const inputLng = Number(lng)
  const inputLat = Number(lat)
  const zoomValue = Number(zoom)
  if (
    !Number.isFinite(inputLng) ||
    !Number.isFinite(inputLat) ||
    inputLat < -85 ||
    inputLat > 85 ||
    !Number.isInteger(zoomValue) ||
    zoomValue < MIN_ZOOM ||
    zoomValue > MAX_ZOOM
  ) {
    return []
  }
  const isAmap = provider === 'amap'
  const [workLng, workLat] = isAmap ? wgs84ToGcj02(inputLng, inputLat) : [inputLng, inputLat]
  const count = 2 ** zoomValue
  const tileX = lngToTileX(workLng, zoomValue)
  const tileY = latToTileY(workLat, zoomValue)
  const centerX = Math.floor(tileX)
  const centerY = Math.floor(tileY)
  const list = []
  for (let dy = -1; dy <= 1; dy += 1) {
    for (let dx = -1; dx <= 1; dx += 1) {
      const x = (((centerX + dx) % count) + count) % count
      const y = centerY + dy
      if (y < 0 || y >= count) continue
      const hostIndex = (Math.abs(x + y) % 4) + 1
      const src = isAmap
        ? `https://webrd0${hostIndex}.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=8&x=${x}&y=${y}&z=${zoomValue}`
        : `https://tile.openstreetmap.org/${zoomValue}/${x}/${y}.png`
      list.push({
        key: `${provider}-${zoomValue}-${x}-${y}`,
        src,
        style: {
          left: `calc(50% + ${(x - tileX) * TILE_SIZE}px)`,
          top: `calc(50% + ${(y - tileY) * TILE_SIZE}px)`
        }
      })
    }
  }
  return list
}
