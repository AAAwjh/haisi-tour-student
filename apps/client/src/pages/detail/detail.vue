<!--
  pages/detail/detail.vue：景点详情。

  职责：按 id 加载景点详情与讲解词；处理加载/错误/空讲解词状态。
  扩展：任务三的收藏按钮与登录态可挂在这里（详情接口已预留 is_favorite）。
-->
<template>
  <view class="detail-page">
    <view v-if="status === 'loading'" class="state-card">
      <text class="state-title">正在加载景点详情…</text>
    </view>

    <view v-else-if="status === 'error'" class="state-card">
      <text class="state-title">无法打开这个景点</text>
      <text class="state-desc">{{ errorMsg }}</text>
      <view class="home-button" @click="goHome">返回首页</view>
    </view>

    <view v-else-if="spot">
      <image v-if="spot.image" class="cover" :src="assetUrl(spot.image)" mode="aspectFill" />
      <view v-else class="cover placeholder">游</view>

      <view class="content">
        <view class="title-row">
          <text class="name">{{ spot.name }}</text>
          <text v-if="spot.is_recommend" class="badge">推荐</text>
        </view>
        <text class="meta">{{ spotLocationLabel }}</text>
        <text class="summary">{{ spot.summary }}</text>

        <view class="info-card">
          <view v-if="spot.address" class="info-row">
            <text class="label">地址</text>
            <text class="value">{{ spot.address }}</text>
          </view>
          <view v-if="spot.open_time" class="info-row">
            <text class="label">开放时间</text>
            <text class="value">{{ spot.open_time }}</text>
          </view>
          <view v-if="spot.ticket" class="info-row">
            <text class="label">门票</text>
            <text class="value">{{ spot.ticket }}</text>
          </view>
          <view class="info-row">
            <text class="label">坐标</text>
            <text class="value">{{ spot.lng }}, {{ spot.lat }}</text>
          </view>
          <view v-if="spotTags.length" class="tag-row">
            <text v-for="tag in spotTags" :key="tag" class="tag-chip">{{ tag }}</text>
          </view>
        </view>

        <view class="nav-card">
          <view class="nav-head">
            <text class="section-title">位置与导航</text>
            <text class="nav-hint">跳转至第三方地图</text>
          </view>
          <SpotMap :spot="spot" />
          <view class="nav-actions">
            <view class="nav-btn amap" @click="openNavigation('amap')">
              <text>高德地图导航</text>
            </view>
            <view class="nav-btn baidu" @click="openNavigation('baidu')">
              <text>百度地图导航</text>
            </view>
          </view>
          <text class="nav-copy" @click="copySpotInfo">复制地址与坐标备用</text>
        </view>

        <view class="actions-card">
          <view class="action-row">
            <view
              class="action-btn favorite"
              :class="{ active: spot.is_favorite, busy: favoriteBusy }"
              @click="toggleFavorite"
            >
              <text>{{ spot.is_favorite ? '已收藏' : '收藏景点' }}</text>
            </view>
            <view class="action-btn checkin" :class="{ busy: checkinBusy }" @click="checkinHere">
              <text>{{ checkinBusy ? '打卡中…' : '在此打卡' }}</text>
            </view>
          </view>
          <view class="mock-row">
            <text class="mock-link" @click="checkinAtSpot">定位不可用？用景点坐标模拟打卡（演示）</text>
          </view>
          <text v-if="geoHint" class="geo-hint">{{ geoHint }}</text>
          <view class="ai-link" @click="openAi">
            <text>问 AI 导游 →</text>
          </view>
          <view class="mine-link" @click="openMine">
            <text>我的打卡与收藏 →</text>
          </view>
        </view>

        <view v-if="spot.description" class="section">
          <text class="section-title">详细介绍</text>
          <text class="body-text">{{ spot.description }}</text>
        </view>

        <view class="section">
          <text class="section-title">讲解词</text>
          <text v-if="spot.guides.length === 0" class="empty">暂无讲解词</text>
          <view v-for="guide in spot.guides" :key="guide.id" class="guide-card">
            <text class="guide-title">{{ guide.title }}</text>
            <text class="guide-content">{{ guide.content }}</text>
            <text v-if="guide.source" class="guide-source">来源：{{ guide.source }}</text>
          </view>
        </view>
      </view>
    </view>
  </view>
</template>

<script setup>
import { computed, ref } from 'vue'
import { onLoad, onPullDownRefresh } from '@dcloudio/uni-app'
import { fetchSpotDetail } from '../../api/spots'
import { assetUrl } from '../../utils/runtime'
import { addFavorite, createCheckin, removeFavorite } from '../../api/user'
import SpotMap from '../../components/SpotMap.vue'
import { buildAmapNavigationUrl, buildBaiduNavigationUrl } from '../../utils/map'

const spot = ref(null)
const status = ref('loading')
const errorMsg = ref('')
const favoriteBusy = ref(false)
const checkinBusy = ref(false)
const geoHint = ref('')

let spotId = null
let detailSeq = 0

const spotLocationLabel = computed(() => {
  if (!spot.value) return ''
  return [spot.value.province, spot.value.city, spot.value.category].filter(Boolean).join(' · ')
})

const spotTags = computed(() => {
  const raw = spot.value?.tags || ''
  return String(raw)
    .split(',')
    .map((item) => item.trim())
    .filter(Boolean)
    .slice(0, 6)
})

function copyText(text) {
  if (!text) return
  uni.setClipboardData({
    data: text,
    success() {
      uni.showToast({ title: '已复制到剪贴板', icon: 'none' })
    },
    fail() {
      uni.showToast({ title: '复制失败，请长按手动复制', icon: 'none' })
    }
  })
}

function openNavigation(provider) {
  if (!spot.value) return
  const url =
    provider === 'amap'
      ? buildAmapNavigationUrl(spot.value, 'walk')
      : buildBaiduNavigationUrl(spot.value, 'walking')
  if (!url) {
    uni.showToast({ title: '坐标无效，无法生成导航链接', icon: 'none' })
    return
  }
  let opened = false
  // #ifdef APP-PLUS
  plus.runtime.openURL(url)
  opened = true
  // #endif
  // #ifndef APP-PLUS
  if (typeof window !== 'undefined') {
    if (window.ZhiguoNative && typeof window.ZhiguoNative.openExternal === 'function') {
      // 安卓壳内通过系统浏览器/地图 App 打开，避免 WebView 把 window.open 当弹窗拦截。
      opened = !!window.ZhiguoNative.openExternal(url)
    } else {
      const win = window.open(url, '_blank', 'noopener,noreferrer')
      opened = !!win
    }
  }
  // #endif
  if (opened) {
    uni.showToast({ title: '正在打开地图…', icon: 'none' })
    return
  }
  copyText(url)
  uni.showModal({
    title: '导航链接已复制',
    content: '浏览器阻止了自动打开，链接已复制，可粘贴到浏览器访问。',
    showCancel: false
  })
}

function copySpotInfo() {
  if (!spot.value) return
  copyText(
    `${spot.value.name} ${spot.value.address || ''}（${spot.value.lng}, ${spot.value.lat}）`
  )
}

async function load({ silent = false } = {}) {
  if (!Number.isInteger(spotId) || spotId <= 0) {
    errorMsg.value = '缺少正确的景点编号'
    status.value = 'error'
    return
  }
  const current = ++detailSeq
  if (!silent || !spot.value) {
    status.value = 'loading'
    errorMsg.value = ''
  }
  try {
    const res = await fetchSpotDetail(spotId)
    if (current !== detailSeq) return
    spot.value = { ...res, guides: res?.guides || [] }
    status.value = 'ready'
    errorMsg.value = ''
    if (res?.name) {
      uni.setNavigationBarTitle({ title: res.name })
    }
  } catch (err) {
    if (current !== detailSeq) return
    if (silent && spot.value) {
      // 下拉刷新失败时保留旧详情、收藏和打卡状态，只提示错误。
      const message =
        err?.statusCode === 404 || err?.code === 404
          ? '景点不存在或已下架'
          : '刷新失败，请稍后重试'
      uni.showToast({ title: message, icon: 'none' })
      return
    }
    if (err?.statusCode === 404 || err?.code === 404) {
      errorMsg.value = '景点不存在或已下架'
    } else {
      errorMsg.value = err?.message || '加载失败，请稍后重试'
    }
    status.value = 'error'
  }
}

function goHome() {
  uni.reLaunch({ url: '/pages/index/index' })
}

function openMine() {
  uni.navigateTo({ url: '/pages/mine/mine' })
}

function openAi() {
  if (!spot.value) return
  uni.navigateTo({ url: `/pages/ai/ai?spot_id=${spot.value.id}` })
}

async function toggleFavorite() {
  if (!spot.value || favoriteBusy.value) return
  favoriteBusy.value = true
  try {
    if (spot.value.is_favorite) {
      await removeFavorite(spot.value.id)
      spot.value.is_favorite = false
      uni.showToast({ title: '已取消收藏', icon: 'none' })
    } else {
      await addFavorite(spot.value.id)
      spot.value.is_favorite = true
      uni.showToast({ title: '已收藏', icon: 'success' })
    }
  } catch {
    // request.js 已按后端 message 提示（含停用 403）
  } finally {
    favoriteBusy.value = false
  }
}

function checkinHere() {
  if (!spot.value || checkinBusy.value) return
  geoHint.value = '正在获取当前位置…'
  uni.getLocation({
    type: 'wgs84',
    success(res) {
      submitCheckin(res.latitude, res.longitude)
    },
    fail() {
      geoHint.value = '定位失败：请允许定位权限（H5 还需 localhost/HTTPS）；可点击上方“用景点坐标模拟打卡”。'
    }
  })
}

function checkinAtSpot() {
  if (!spot.value || checkinBusy.value) return
  submitCheckin(Number(spot.value.lat), Number(spot.value.lng))
}

async function submitCheckin(lat, lng) {
  if (!spot.value || checkinBusy.value) return
  if (!Number.isFinite(lat) || !Number.isFinite(lng)) {
    geoHint.value = '当前位置坐标无效，请改用景点坐标模拟打卡。'
    return
  }
  checkinBusy.value = true
  try {
    const res = await createCheckin(
      { spot_id: spot.value.id, lat, lng },
      { showError: false }
    )
    geoHint.value = `打卡成功：距离景点 ${res.distance_m} 米（半径 ${res.radius_m} 米）`
    uni.showModal({
      title: '打卡成功',
      content: `距离景点 ${res.distance_m} 米，打卡半径 ${res.radius_m} 米。`,
      showCancel: false
    })
  } catch (err) {
    if (err?.code === 400 && err?.data?.within_radius === false) {
      geoHint.value = err.message
      uni.showModal({
        title: '超出打卡半径',
        content: err.message,
        showCancel: false
      })
    } else if (err?.code === 403) {
      geoHint.value = err?.message || '账号已被停用'
      uni.showToast({ title: '账号已停用', icon: 'none' })
    } else {
      geoHint.value = err?.message || '打卡失败，请稍后重试'
      uni.showToast({ title: geoHint.value, icon: 'none' })
    }
  } finally {
    checkinBusy.value = false
  }
}

onLoad((options) => {
  spotId = Number(options?.id)
  load()
})

onPullDownRefresh(async () => {
  try {
    await load({ silent: !!spot.value })
  } finally {
    uni.stopPullDownRefresh()
  }
})
</script>

<style scoped>
.detail-page {
  min-height: 100vh;
  padding-bottom: 40px;
  background: #f7f3ea;
}

.cover {
  display: block;
  width: 100%;
  height: 240px;
  background: #e4edf0;
}

.cover.placeholder {
  display: flex;
  align-items: center;
  justify-content: center;
  color: #0b3c5d;
  font-family: "Songti SC", serif;
  font-size: 56px;
}

.content {
  padding: 18px 18px 0;
}

.title-row {
  display: flex;
  align-items: center;
  gap: 10px;
}

.name {
  color: #0b3c5d;
  font-family: "Songti SC", "STSong", serif;
  font-size: 26px;
  font-weight: 700;
}

.badge {
  padding: 3px 9px;
  border-radius: 999px;
  background: #fff0e8;
  color: #c9563c;
  font-size: 11px;
}

.meta {
  display: block;
  margin-top: 8px;
  color: #2a9d8f;
  font-size: 13px;
}

.summary {
  display: block;
  margin-top: 12px;
  color: #4b5563;
  font-size: 14px;
  line-height: 1.8;
}

.info-card {
  margin-top: 18px;
  padding: 6px 14px;
  border-radius: 14px;
  background: #ffffff;
  box-shadow: 0 6px 22px rgba(11, 60, 93, 0.05);
}

.info-row {
  display: flex;
  gap: 12px;
  padding: 10px 0;
  border-bottom: 1px solid #f0eee7;
}

.info-row:last-child {
  border-bottom: none;
}

.tag-row {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  padding: 10px 0 12px;
  border-top: 1px solid #f0eee7;
}

.tag-chip {
  padding: 4px 9px;
  border-radius: 999px;
  background: #eef5f3;
  color: #277a70;
  font-size: 11px;
}

.nav-card {
  margin-top: 18px;
}

.nav-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 10px;
}

.nav-hint {
  color: #98a3ae;
  font-size: 11px;
}

.nav-actions {
  display: flex;
  gap: 10px;
  margin-top: 12px;
}

.nav-btn {
  flex: 1;
  padding: 11px 8px;
  border-radius: 12px;
  color: #ffffff;
  font-size: 13px;
  font-weight: 600;
  text-align: center;
}

.nav-btn.amap {
  background: #0b7cc1;
}

.nav-btn.baidu {
  background: #2d6cdf;
}

.nav-copy {
  display: block;
  margin-top: 10px;
  color: #8a95a3;
  font-size: 12px;
  text-align: center;
  text-decoration: underline;
}

.actions-card {
  margin-top: 16px;
  padding: 14px;
  border-radius: 14px;
  background: #ffffff;
  box-shadow: 0 6px 22px rgba(11, 60, 93, 0.05);
}

.action-row {
  display: flex;
  gap: 10px;
}

.action-btn {
  flex: 1;
  padding: 10px 0;
  border-radius: 11px;
  font-size: 14px;
  font-weight: 600;
  text-align: center;
}

.action-btn.favorite {
  background: #eef2f1;
  color: #0b3c5d;
}

.action-btn.favorite.active {
  background: #fff0e8;
  color: #c9563c;
}

.action-btn.checkin {
  background: #2a9d8f;
  color: #ffffff;
}

.action-btn.busy {
  opacity: 0.6;
}

.mock-row {
  margin-top: 10px;
}

.mock-link {
  color: #e76f51;
  font-size: 12px;
  line-height: 1.6;
}

.geo-hint {
  display: block;
  margin-top: 10px;
  padding: 9px 11px;
  border-radius: 9px;
  background: #fff8e6;
  color: #8a5a00;
  font-size: 12px;
  line-height: 1.7;
}

.ai-link {
  margin-top: 12px;
  padding-top: 11px;
  border-top: 1px solid #f0eee7;
  color: #2a9d8f;
  font-size: 13px;
  font-weight: 600;
}

.mine-link {
  margin-top: 12px;
  padding-top: 11px;
  border-top: 1px solid #f0eee7;
  color: #0b3c5d;
  font-size: 13px;
  font-weight: 600;
}

.label {
  flex-shrink: 0;
  width: 58px;
  color: #8a95a3;
  font-size: 12px;
}

.value {
  flex: 1;
  color: #3f4b59;
  font-size: 13px;
  line-height: 1.6;
}

.section {
  margin-top: 22px;
}

.section-title {
  display: block;
  color: #0b3c5d;
  font-family: "Songti SC", "STSong", serif;
  font-size: 18px;
  font-weight: 700;
}

.body-text {
  display: block;
  margin-top: 10px;
  color: #4b5563;
  font-size: 14px;
  line-height: 1.85;
  white-space: pre-wrap;
}

.empty {
  display: block;
  margin-top: 10px;
  color: #8a95a3;
  font-size: 13px;
}

.guide-card {
  margin-top: 12px;
  padding: 14px;
  border-radius: 14px;
  background: #ffffff;
  box-shadow: 0 6px 22px rgba(11, 60, 93, 0.05);
}

.guide-title {
  display: block;
  color: #0b3c5d;
  font-size: 15px;
  font-weight: 700;
}

.guide-content {
  display: block;
  margin-top: 8px;
  color: #4b5563;
  font-size: 13px;
  line-height: 1.8;
}

.guide-source {
  display: block;
  margin-top: 10px;
  color: #9aa5b1;
  font-size: 11px;
}

.state-card {
  margin: 18px;
  padding: 22px;
  border-radius: 16px;
  background: #ffffff;
  box-shadow: 0 6px 24px rgba(11, 60, 93, 0.05);
}

.state-title {
  display: block;
  color: #0b3c5d;
  font-size: 16px;
  font-weight: 700;
}

.state-desc {
  display: block;
  margin-top: 8px;
  color: #6b7280;
  font-size: 13px;
  line-height: 1.6;
}

.home-button {
  margin-top: 14px;
  padding: 8px 16px;
  border-radius: 10px;
  background: #2a9d8f;
  color: #ffffff;
  font-size: 13px;
  text-align: center;
  width: fit-content;
}
</style>
