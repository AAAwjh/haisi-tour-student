import assert from 'node:assert/strict'
import test from 'node:test'
import {
  bd09ToGcj02,
  buildAmapNavigationUrl,
  buildBaiduNavigationUrl,
  buildOsmEmbedUrl,
  gcj02ToBd09,
  outOfChina,
  wgs84ToBd09,
  wgs84ToGcj02
} from '../src/utils/map.js'

const forbiddenCity = {
  name: '故宫博物院',
  province: '北京市',
  city: '北京市',
  lng: 116.397026,
  lat: 39.918058
}

test('WGS84 转 GCJ-02：北京故宫得到接近高德坐标的偏移结果', () => {
  const [lng, lat] = wgs84ToGcj02(116.397026, 39.918058)
  assert.ok(Math.abs(lng - 116.403271) < 0.00001, `lng=${lng}`)
  assert.ok(Math.abs(lat - 39.919462) < 0.00001, `lat=${lat}`)
})

test('GCJ-02 与 BD-09 往返转换误差小于 1e-6 度', () => {
  const [bdLng, bdLat] = gcj02ToBd09(116.403271, 39.919462)
  const [gcjLng, gcjLat] = bd09ToGcj02(bdLng, bdLat)
  assert.ok(Math.abs(gcjLng - 116.403271) < 1e-6)
  assert.ok(Math.abs(gcjLat - 39.919462) < 1e-6)
})

test('WGS84 转 BD-09 叠加了两次偏移并识别境外坐标', () => {
  const [bdLng, bdLat] = wgs84ToBd09(116.397026, 39.918058)
  assert.ok(bdLng > 116.403271 && bdLat > 39.919462)
  assert.deepEqual(wgs84ToGcj02(139.691706, 35.689487), [139.691706, 35.689487])
  assert.equal(outOfChina(139.691706, 35.689487), true)
})

test('导航链接使用转换后的坐标并包含目的地名称', () => {
  const amap = buildAmapNavigationUrl(forbiddenCity)
  const baidu = buildBaiduNavigationUrl(forbiddenCity)
  assert.match(amap, /^https:\/\/uri\.amap\.com\/navigation\?/)
  assert.match(amap, /coordinate=gaode/)
  assert.match(amap, /116\.403271%2C39\.919462/)
  assert.match(amap, /%E6%95%85%E5%AE%AB/)
  assert.match(baidu, /^https:\/\/api\.map\.baidu\.com\/direction\?/)
  assert.match(baidu, /coord_type=bd09ll/)
  assert.match(baidu, /mode=walking/)
  assert.ok(baidu.includes(encodeURIComponent('latlng:')))
  assert.ok(baidu.includes(encodeURIComponent('故宫博物院')))
})

test('OpenStreetMap 内嵌链接包含 bbox 与 marker', () => {
  const url = buildOsmEmbedUrl(forbiddenCity)
  assert.match(url, /openstreetmap\.org\/export\/embed\.html/)
  assert.ok(url.includes('marker=39.918058%2C116.397026'))
  assert.ok(url.includes('bbox='))
})
