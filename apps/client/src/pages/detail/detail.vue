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
      <image v-if="spot.image" class="cover" :src="spot.image" mode="aspectFill" />
      <view v-else class="cover placeholder">海</view>

      <view class="content">
        <view class="title-row">
          <text class="name">{{ spot.name }}</text>
          <text v-if="spot.is_recommend" class="badge">推荐</text>
        </view>
        <text class="meta">{{ spot.district }} · {{ spot.category }}</text>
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
import { ref } from 'vue'
import { onLoad } from '@dcloudio/uni-app'
import { fetchSpotDetail } from '../../api/spots'

const spot = ref(null)
const status = ref('loading')
const errorMsg = ref('')

let spotId = null

async function load() {
  if (!Number.isInteger(spotId) || spotId <= 0) {
    errorMsg.value = '缺少正确的景点编号'
    status.value = 'error'
    return
  }
  status.value = 'loading'
  errorMsg.value = ''
  try {
    const res = await fetchSpotDetail(spotId)
    spot.value = { ...res, guides: res?.guides || [] }
    status.value = 'ready'
    if (res?.name) {
      uni.setNavigationBarTitle({ title: res.name })
    }
  } catch (err) {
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

onLoad((options) => {
  spotId = Number(options?.id)
  load()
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
