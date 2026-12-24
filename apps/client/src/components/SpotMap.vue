<!--
  SpotMap.vue：景点位置地图（无需 Key 的 OpenStreetMap 瓦片）。

  用轻量瓦片拼图实现，不依赖第三方地图 SDK 或 iframe：
  - 以景点 WGS84 坐标为中心加载 3×3 张 OSM 瓦片并放置标记；
  - 支持放大/缩小，瓦片全部失败或超时时自动降级为地址/坐标卡片；
  - 地址与坐标始终展示，地图加载不阻塞详情页其他内容。
-->
<template>
  <view class="map-card">
    <view v-if="spot && coordinates" class="tile-map">
      <template v-if="mapState !== 'unavailable'">
        <image
          v-for="tile in tiles"
          :key="tile.key"
          class="map-tile"
          :src="tile.src"
          :style="tile.style"
          mode="scaleToFill"
          @load="onTileLoad(tile.key)"
          @error="onTileError(tile.key)"
        />
        <view class="map-marker" :title="spot.name">
          <view class="marker-label">{{ spot.name }}</view>
          <view class="marker-pin"><view class="marker-dot" /></view>
        </view>
        <view class="zoom-controls">
          <text class="zoom-btn" @click.stop="changeZoom(1)">＋</text>
          <text class="zoom-btn" @click.stop="changeZoom(-1)">－</text>
        </view>
      </template>
      <view v-if="mapState === 'loading'" class="map-overlay">
        <text>正在加载地图…</text>
      </view>
      <view v-else-if="mapState === 'unavailable'" class="map-fallback">
        <text class="fallback-title">地图暂时无法加载</text>
        <text class="fallback-desc">已展示景点地址和坐标，可不依赖地图直接使用导航跳转。</text>
        <view class="retry-map" @click="startLoading">
          <text>重新加载地图</text>
        </view>
      </view>
    </view>
    <view v-else class="map-fallback">
      <text class="fallback-title">暂无位置信息</text>
      <text class="fallback-desc">该景点缺少有效坐标，暂时无法显示地图。</text>
    </view>

    <view class="map-meta">
      <view class="meta-row">
        <text class="meta-label">地址</text>
        <text class="meta-value">{{ spot?.address || '暂无地址' }}</text>
      </view>
      <view class="meta-row">
        <text class="meta-label">坐标</text>
        <text class="meta-value">{{ coordinateText }}</text>
      </view>
      <view class="map-footer">
        <text class="map-source">{{ mapAttribution }}</text>
        <text class="map-link" @click="openOsmPage">在网页地图中打开 →</text>
      </view>
    </view>
  </view>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { buildOsmPageUrl } from '../utils/map'
import {
  AMAP_ATTRIBUTION,
  OSM_ATTRIBUTION,
  buildMapTiles
} from '../utils/tiles'

const DEFAULT_ZOOM = 14
const MIN_ZOOM = 11
const MAX_ZOOM = 17

// #ifdef APP-PLUS
const mapProvider = 'amap'
const mapAttribution = AMAP_ATTRIBUTION
// #endif
// #ifndef APP-PLUS
const mapProvider = 'osm'
const mapAttribution = OSM_ATTRIBUTION
// #endif

const props = defineProps({
  spot: {
    type: Object,
    default: null
  }
})

const zoom = ref(DEFAULT_ZOOM)
const mapState = ref('loading') // loading | ready | unavailable
let loadAttempt = 0
let currentKeys = []
let loadedKeys = new Set()
let failedKeys = new Set()
let loadTimer = null

const coordinates = computed(() => {
  const lng = Number(props.spot?.lng)
  const lat = Number(props.spot?.lat)
  if (!Number.isFinite(lng) || !Number.isFinite(lat)) return null
  if (lat < -85 || lat > 85) return null
  return { lng, lat }
})

const coordinateText = computed(() => {
  const point = coordinates.value
  return point ? `${point.lng.toFixed(6)}, ${point.lat.toFixed(6)}` : '暂无坐标'
})

const tiles = computed(() => {
  const point = coordinates.value
  if (!point) return []
  return buildMapTiles(point.lng, point.lat, zoom.value, mapProvider)
})

const osmPageUrl = computed(() => (props.spot ? buildOsmPageUrl(props.spot) : ''))

function startLoading() {
  loadAttempt += 1
  const attempt = loadAttempt
  loadedKeys = new Set()
  failedKeys = new Set()
  currentKeys = tiles.value.map((tile) => tile.key)
  mapState.value = 'loading'
  if (loadTimer) clearTimeout(loadTimer)
  loadTimer = setTimeout(() => {
    if (attempt === loadAttempt && loadedKeys.size === 0) {
      mapState.value = 'unavailable'
    }
    loadTimer = null
  }, 7000)
}

function onTileLoad(key) {
  if (!currentKeys.includes(key)) return
  loadedKeys.add(key)
  if (mapState.value === 'loading') {
    mapState.value = 'ready'
    if (loadTimer) {
      clearTimeout(loadTimer)
      loadTimer = null
    }
  }
}

function onTileError(key) {
  if (!currentKeys.includes(key)) return
  failedKeys.add(key)
  if (loadedKeys.size === 0 && failedKeys.size >= currentKeys.length) {
    mapState.value = 'unavailable'
    if (loadTimer) {
      clearTimeout(loadTimer)
      loadTimer = null
    }
  }
}

function changeZoom(delta) {
  const next = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, zoom.value + delta))
  if (next === zoom.value) return
  zoom.value = next
}

function openOsmPage() {
  if (!osmPageUrl.value) return
  // #ifdef APP-PLUS
  plus.runtime.openURL(osmPageUrl.value)
  // #endif
  // #ifndef APP-PLUS
  if (typeof window === 'undefined') return
  window.open(osmPageUrl.value, '_blank', 'noopener,noreferrer')
  // #endif
}

onMounted(startLoading)
watch(
  () => props.spot?.id,
  () => {
    zoom.value = DEFAULT_ZOOM
    startLoading()
  }
)
watch(zoom, startLoading)
onBeforeUnmount(() => {
  loadAttempt += 1
  if (loadTimer) clearTimeout(loadTimer)
})
</script>

<style scoped>
.map-card {
  overflow: hidden;
  margin-top: 16px;
  border-radius: 16px;
  background: #ffffff;
  box-shadow: 0 6px 22px rgba(11, 60, 93, 0.05);
}

.tile-map {
  position: relative;
  width: 100%;
  height: 220px;
  overflow: hidden;
  background: #dfeae8;
}

.map-tile {
  position: absolute;
  display: block;
  width: 256px;
  height: 256px;
  max-width: none;
}

.map-marker {
  position: absolute;
  top: 50%;
  left: 50%;
  z-index: 2;
  display: flex;
  flex-direction: column;
  align-items: center;
  transform: translate(-50%, -100%);
  pointer-events: none;
}

.marker-label {
  max-width: 160px;
  overflow: hidden;
  padding: 3px 8px;
  border-radius: 8px 8px 8px 0;
  background: rgba(11, 60, 93, 0.9);
  color: #ffffff;
  font-size: 11px;
  line-height: 1.4;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.marker-pin {
  width: 24px;
  height: 24px;
  margin-top: 2px;
  border: 3px solid #ffffff;
  border-radius: 50% 50% 50% 0;
  background: #e76f51;
  box-shadow: 0 4px 10px rgba(11, 60, 93, 0.28);
  transform: rotate(-45deg);
}

.marker-dot {
  width: 6px;
  height: 6px;
  margin: 6px auto 0;
  border-radius: 50%;
  background: #ffffff;
}

.zoom-controls {
  position: absolute;
  top: 10px;
  right: 10px;
  z-index: 3;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  border-radius: 9px;
  background: rgba(255, 255, 255, 0.92);
  box-shadow: 0 3px 12px rgba(11, 60, 93, 0.18);
}

.zoom-btn {
  width: 30px;
  height: 30px;
  color: #0b3c5d;
  font-size: 20px;
  font-weight: 600;
  line-height: 30px;
  text-align: center;
}

.zoom-btn + .zoom-btn {
  border-top: 1px solid #e8ece9;
}

.map-overlay {
  position: absolute;
  inset: 0;
  z-index: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  background: rgba(242, 246, 244, 0.86);
  color: #6b7d89;
  font-size: 13px;
}

.map-fallback {
  display: flex;
  min-height: 128px;
  height: 100%;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  box-sizing: border-box;
  padding: 18px;
  background:
    radial-gradient(circle at 25% 25%, rgba(42, 157, 143, 0.18), transparent 45%),
    #f2f6f4;
  color: #6b7d89;
  font-size: 13px;
  text-align: center;
}

.fallback-title {
  color: #0b3c5d;
  font-size: 15px;
  font-weight: 700;
}

.fallback-desc {
  margin-top: 6px;
  font-size: 12px;
  line-height: 1.6;
}

.retry-map {
  margin-top: 10px;
  padding: 4px 12px;
  border: 1px solid rgba(42, 157, 143, 0.55);
  border-radius: 12px;
  color: #1d7f79;
  font-size: 12px;
  font-weight: 600;
}

.map-meta {
  padding: 12px 14px 13px;
}

.meta-row {
  display: flex;
  gap: 10px;
  padding: 4px 0;
}

.meta-label {
  flex-shrink: 0;
  width: 34px;
  color: #98a3ae;
  font-size: 12px;
}

.meta-value {
  flex: 1;
  color: #40505f;
  font-size: 12px;
  line-height: 1.55;
  word-break: break-all;
}

.map-footer {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 8px;
  margin-top: 7px;
  padding-top: 8px;
  border-top: 1px solid #f0eee7;
}

.map-source {
  color: #a0aab4;
  font-size: 10px;
}

.map-link {
  color: #2a9d8f;
  font-size: 11px;
  font-weight: 600;
}
</style>
