import assert from 'node:assert/strict'
import test from 'node:test'
import { wgs84ToGcj02 } from '../src/utils/map.js'
import { buildMapTiles, latToTileY, lngToTileX } from '../src/utils/tiles.js'

test('H5 OSM 瓦片仍用 WGS84 与三乘三网格', () => {
  const tiles = buildMapTiles(116.397026, 39.918058, 14, 'osm')
  assert.equal(tiles.length, 9)
  assert.ok(tiles.every((tile) => tile.src.startsWith('https://tile.openstreetmap.org/14/')))
  assert.ok(tiles.every((tile) => tile.key.startsWith('osm-14-')))
  const expectedX = Math.floor(lngToTileX(116.397026, 14))
  const expectedY = Math.floor(latToTileY(39.918058, 14))
  assert.ok(tiles.some((tile) => tile.src === `https://tile.openstreetmap.org/14/${expectedX}/${expectedY}.png`))
})

test('官方 App 高德瓦片使用 GCJ-02 坐标与主域名', () => {
  const lng = 116.397026
  const lat = 39.918058
  const [gcjLng, gcjLat] = wgs84ToGcj02(lng, lat)
  const tiles = buildMapTiles(lng, lat, 14, 'amap')
  assert.equal(tiles.length, 9)
  assert.ok(tiles.every((tile) => /^https:\/\/webrd0[1-4]\.is\.autonavi\.com\/appmaptile\?/.test(tile.src)))
  assert.ok(tiles.every((tile) => tile.key.startsWith('amap-14-')))
  const expectedX = Math.floor(lngToTileX(gcjLng, 14))
  const expectedY = Math.floor(latToTileY(gcjLat, 14))
  const center = tiles.find((tile) => tile.src.includes(`x=${expectedX}&y=${expectedY}&z=14`))
  assert.ok(center, '应按 GCJ-02 计算中心瓦片')
  assert.equal(center.style.left, `calc(50% + ${(expectedX - lngToTileX(gcjLng, 14)) * 256}px)`)
  assert.equal(center.style.top, `calc(50% + ${(expectedY - latToTileY(gcjLat, 14)) * 256}px)`)
})

test('瓦片经度环绕、无效坐标与纬度越界安全处理', () => {
  const wrapped = buildMapTiles(179.999, 0, 2, 'amap')
  assert.equal(wrapped.length, 9)
  assert.ok(wrapped.some((tile) => /[?&]x=0&/.test(tile.src)))
  assert.ok(wrapped.every((tile) => /[?&]x=\d+&/.test(tile.src)))
  assert.deepEqual(buildMapTiles(116, 90, 14, 'amap'), [])
  assert.deepEqual(buildMapTiles(116, 39, 1.5, 'osm'), [])
  assert.deepEqual(buildMapTiles('bad', 39, 14, 'osm'), [])
})
