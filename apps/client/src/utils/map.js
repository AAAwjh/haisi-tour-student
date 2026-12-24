/**
 * 地图与导航纯函数：WGS84 / GCJ-02 / BD-09 坐标转换、高德/百度跳转链接。
 *
 * 景点 CSV 坐标为 WGS84。高德使用 GCJ-02，百度使用 BD-09；
 * 直接拿 WGS84 坐标跳转会偏移数百米，所以所有第三方导航链接都先转换。
 */

const PI = Math.PI
const A = 6378245.0
const EE = 0.00669342162296594323
const X_PI = (PI * 3000.0) / 180.0

function isFiniteNumber(value) {
  return typeof value === 'number' && Number.isFinite(value)
}

/** 粗略判断是否在中国大陆范围外；范围外不做 GCJ-02 偏移。 */
export function outOfChina(lng, lat) {
  return lng < 72.004 || lng > 137.8347 || lat < 0.8293 || lat > 55.8271
}

function transformLat(x, y) {
  let ret =
    -100.0 +
    2.0 * x +
    3.0 * y +
    0.2 * y * y +
    0.1 * x * y +
    0.2 * Math.sqrt(Math.abs(x))
  ret +=
    ((20.0 * Math.sin(6.0 * x * PI) + 20.0 * Math.sin(2.0 * x * PI)) * 2.0) / 3.0
  ret +=
    ((20.0 * Math.sin(y * PI) + 40.0 * Math.sin((y / 3.0) * PI)) * 2.0) / 3.0
  ret +=
    ((160.0 * Math.sin((y / 12.0) * PI) + 320.0 * Math.sin((y * PI) / 30.0)) * 2.0) / 3.0
  return ret
}

function transformLng(x, y) {
  let ret =
    300.0 +
    x +
    2.0 * y +
    0.1 * x * x +
    0.1 * x * y +
    0.1 * Math.sqrt(Math.abs(x))
  ret +=
    ((20.0 * Math.sin(6.0 * x * PI) + 20.0 * Math.sin(2.0 * x * PI)) * 2.0) / 3.0
  ret +=
    ((20.0 * Math.sin(x * PI) + 40.0 * Math.sin((x / 3.0) * PI)) * 2.0) / 3.0
  ret +=
    ((150.0 * Math.sin((x / 12.0) * PI) + 300.0 * Math.sin((x / 30.0) * PI)) * 2.0) / 3.0
  return ret
}

/** WGS84 -> GCJ-02（高德/腾讯坐标）。 */
export function wgs84ToGcj02(lng, lat) {
  if (!isFiniteNumber(lng) || !isFiniteNumber(lat)) return [lng, lat]
  if (outOfChina(lng, lat)) return [lng, lat]
  let dLat = transformLat(lng - 105.0, lat - 35.0)
  let dLng = transformLng(lng - 105.0, lat - 35.0)
  const radLat = (lat / 180.0) * PI
  let magic = Math.sin(radLat)
  magic = 1 - EE * magic * magic
  const sqrtMagic = Math.sqrt(magic)
  dLat = (dLat * 180.0) / (((A * (1 - EE)) / (magic * sqrtMagic)) * PI)
  dLng = (dLng * 180.0) / ((A / sqrtMagic) * Math.cos(radLat) * PI)
  return [lng + dLng, lat + dLat]
}

/** GCJ-02 -> BD-09（百度坐标）。 */
export function gcj02ToBd09(lng, lat) {
  if (!isFiniteNumber(lng) || !isFiniteNumber(lat)) return [lng, lat]
  const z = Math.sqrt(lng * lng + lat * lat) + 0.00002 * Math.sin(lat * X_PI)
  const theta = Math.atan2(lat, lng) + 0.000003 * Math.cos(lng * X_PI)
  return [z * Math.cos(theta) + 0.0065, z * Math.sin(theta) + 0.006]
}

/** BD-09 -> GCJ-02（百度坐标还原为高德坐标）。 */
export function bd09ToGcj02(lng, lat) {
  if (!isFiniteNumber(lng) || !isFiniteNumber(lat)) return [lng, lat]
  const x = lng - 0.0065
  const y = lat - 0.006
  const z = Math.sqrt(x * x + y * y) - 0.00002 * Math.sin(y * X_PI)
  const theta = Math.atan2(y, x) - 0.000003 * Math.cos(x * X_PI)
  return [z * Math.cos(theta), z * Math.sin(theta)]
}

/** WGS84 -> BD-09。 */
export function wgs84ToBd09(lng, lat) {
  const [gcjLng, gcjLat] = wgs84ToGcj02(lng, lat)
  return gcj02ToBd09(gcjLng, gcjLat)
}

function buildQuery(params) {
  return Object.keys(params)
    .map((key) => `${key}=${encodeURIComponent(params[key])}`)
    .join('&')
}

function coordinates(spot) {
  const lng = Number(spot?.lng)
  const lat = Number(spot?.lat)
  if (!Number.isFinite(lng) || !Number.isFinite(lat)) return null
  return { lng, lat }
}

/**
 * 高德地图跳转：mode=walk 步行，drive 驾车。
 * coordinate=gaode 告诉高德传入的是 GCJ-02 坐标。
 */
export function buildAmapNavigationUrl(spot, mode = 'walk') {
  const point = coordinates(spot)
  if (!point) return ''
  const [gcjLng, gcjLat] = wgs84ToGcj02(point.lng, point.lat)
  return (
    'https://uri.amap.com/navigation?' +
    buildQuery({
      to: `${gcjLng.toFixed(6)},${gcjLat.toFixed(6)},${spot.name || '目的地'}`,
      mode,
      policy: 1,
      coordinate: 'gaode',
      callnative: 1,
      src: 'zhiguo-tour'
    })
  )
}

/** 高德地图标点页，用于只想打开地图看看位置时。 */
export function buildAmapMarkerUrl(spot) {
  const point = coordinates(spot)
  if (!point) return ''
  const [gcjLng, gcjLat] = wgs84ToGcj02(point.lng, point.lat)
  return (
    'https://uri.amap.com/marker?' +
    buildQuery({
      position: `${gcjLng.toFixed(6)},${gcjLat.toFixed(6)}`,
      name: spot.name || '目的地',
      coordinate: 'gaode',
      callnative: 1,
      src: 'zhiguo-tour'
    })
  )
}

/**
 * 百度地图跳转：mode=walking 步行，driving 驾车。
 * coord_type=bd09ll 明确传入 BD-09 坐标；region 传城市提高检索准确度。
 */
export function buildBaiduNavigationUrl(spot, mode = 'walking') {
  const point = coordinates(spot)
  if (!point) return ''
  const [bdLng, bdLat] = wgs84ToBd09(point.lng, point.lat)
  const destination = `latlng:${bdLat.toFixed(6)},${bdLng.toFixed(6)}|name:${spot.name || '目的地'}`
  return (
    'https://api.map.baidu.com/direction?' +
    buildQuery({
      destination,
      mode,
      region: spot.city || spot.province || '',
      output: 'html',
      coord_type: 'bd09ll',
      src: 'zhiguo-tour'
    })
  )
}

/** OpenStreetMap 内嵌地图（WGS84，无需 Key）。 */
export function buildOsmEmbedUrl(spot) {
  const point = coordinates(spot)
  if (!point) return ''
  const deltaLng = 0.018
  const deltaLat = 0.012
  const bbox = [
    point.lng - deltaLng,
    point.lat - deltaLat,
    point.lng + deltaLng,
    point.lat + deltaLat
  ].join(',')
  return (
    'https://www.openstreetmap.org/export/embed.html?' +
    buildQuery({ bbox, layer: 'mapnik', marker: `${point.lat},${point.lng}` })
  )
}

/** OpenStreetMap 网站上的标准地图链接。 */
export function buildOsmPageUrl(spot) {
  const point = coordinates(spot)
  if (!point) return ''
  return (
    'https://www.openstreetmap.org/?' +
    buildQuery({ mlat: point.lat, mlon: point.lng }) +
    `#map=14/${point.lat}/${point.lng}`
  )
}
