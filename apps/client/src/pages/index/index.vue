<!--
  pages/index/index.vue：用户端景点首页。

  职责：搜索、区域/类型/推荐筛选、分页加载真实景点、进入详情。
  状态：loading（首屏）/ready/error；追加加载用 loadingMore。
  请求：全部走 src/api/spots.js → utils/request.js，自动带 X-Device-Id。
-->
<template>
  <view class="page">
    <view class="hero">
      <view class="brand-mark">海</view>
      <view class="ai-entry" @click="openAi">AI 导游</view>
      <view class="me-entry" @click="openMine">我的</view>
      <text class="eyebrow">MARITIME SILK ROAD · QUANZHOU</text>
      <text class="title">海丝智游 · 泉州</text>
      <text class="lead">循着宋元海洋商贸的足迹，认识泉州的世界遗产点。</text>
    </view>

    <view class="search-row">
      <input
        v-model="keyword"
        class="search-input"
        placeholder="搜索景点名称 / 简介"
        placeholder-class="search-placeholder"
        confirm-type="search"
        @confirm="onSearch"
      />
      <view class="search-button" @click="onSearch">搜索</view>
    </view>

    <view class="filters">
      <view class="filter-line">
        <text class="filter-label">类型</text>
        <view class="chips">
          <view class="chip" :class="{ active: selectedCategory === '' }" @click="selectCategory('')">全部</view>
          <view
            v-for="category in filters.categories"
            :key="category"
            class="chip"
            :class="{ active: selectedCategory === category }"
            @click="selectCategory(category)"
          >
            {{ category }}
          </view>
        </view>
      </view>
      <view class="filter-line">
        <text class="filter-label">区域</text>
        <view class="chips">
          <view class="chip" :class="{ active: selectedDistrict === '' }" @click="selectDistrict('')">全部</view>
          <view
            v-for="district in filters.districts"
            :key="district"
            class="chip"
            :class="{ active: selectedDistrict === district }"
            @click="selectDistrict(district)"
          >
            {{ district }}
          </view>
        </view>
      </view>
      <view class="filter-line">
        <text class="filter-label">推荐</text>
        <view class="chips">
          <view class="chip" :class="{ active: !onlyRecommend }" @click="setRecommend(false)">不限</view>
          <view class="chip" :class="{ active: onlyRecommend }" @click="setRecommend(true)">只看推荐</view>
        </view>
      </view>
    </view>

    <view v-if="status === 'loading'" class="state-card">
      <text class="state-title">正在加载海丝景点…</text>
      <text class="state-desc">首次加载会稍慢，请稍候。</text>
    </view>

    <view v-else-if="status === 'error'" class="state-card">
      <text class="state-title">景点加载失败</text>
      <text class="state-desc">{{ errorMsg }}</text>
      <view class="retry-button" @click="load()">重新加载</view>
    </view>

    <view v-else-if="list.length === 0" class="state-card">
      <text class="state-title">没有找到符合条件的景点</text>
      <text class="state-desc">换一个关键词，或清空筛选条件再试试。</text>
      <view class="retry-button" @click="resetFilters">清空筛选</view>
    </view>

    <view v-else class="list-wrap">
      <view class="result-line">
        <text class="result-count">共 {{ total }} 个景点</text>
        <text class="result-hint">按排序值展示</text>
      </view>

      <view v-for="item in list" :key="item.id" class="spot-card" @click="openDetail(item)">
        <image v-if="item.image" class="spot-cover" :src="item.image" mode="aspectFill" />
        <view v-else class="spot-cover placeholder">海</view>
        <view class="spot-info">
          <view class="spot-title-row">
            <text class="spot-name">{{ item.name }}</text>
            <text v-if="item.is_recommend" class="badge">推荐</text>
          </view>
          <text class="spot-meta">{{ item.district }} · {{ item.category }}</text>
          <text class="spot-summary">{{ item.summary }}</text>
          <text class="spot-more">查看详情 →</text>
        </view>
      </view>

      <view class="list-footer">
        <text v-if="loadingMore" class="footer-text">正在加载更多…</text>
        <view v-else-if="hasMore" class="load-more" @click="loadMore">加载更多</view>
        <text v-else class="footer-text">已经到底了</text>
      </view>
    </view>
  </view>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { onReachBottom } from '@dcloudio/uni-app'
import { fetchSpotFilters, fetchSpots } from '../../api/spots'

const PAGE_SIZE = 5

const status = ref('loading') // loading | ready | error
const errorMsg = ref('')
const list = ref([])
const total = ref(0)
const page = ref(1)
const hasMore = ref(false)
const loadingMore = ref(false)

const keyword = ref('')
const selectedCategory = ref('')
const selectedDistrict = ref('')
const onlyRecommend = ref(false)
const filters = ref({ categories: [], districts: [] })

let reqSeq = 0

function buildParams() {
  const params = { page: page.value, page_size: PAGE_SIZE }
  const trimmed = keyword.value.trim()
  if (trimmed) params.keyword = trimmed
  if (selectedCategory.value) params.category = selectedCategory.value
  if (selectedDistrict.value) params.district = selectedDistrict.value
  if (onlyRecommend.value) params.recommend = 1
  return params
}

async function load(reset = true) {
  if (reset) {
    page.value = 1
    status.value = 'loading'
    errorMsg.value = ''
    list.value = []
    loadingMore.value = false
  }
  const current = ++reqSeq
  if (!reset) loadingMore.value = true
  try {
    const res = await fetchSpots(buildParams())
    if (current !== reqSeq) return
    const rows = res.list || []
    list.value = reset ? rows : list.value.concat(rows)
    total.value = res.total || 0
    hasMore.value = list.value.length < total.value
    status.value = 'ready'
  } catch (err) {
    if (current !== reqSeq) return
    if (reset) {
      errorMsg.value = err?.message || '加载失败'
      status.value = 'error'
    } else {
      page.value = Math.max(1, page.value - 1)
      uni.showToast({ title: err?.message || '加载失败', icon: 'none' })
    }
  } finally {
    if (current === reqSeq) loadingMore.value = false
  }
}

async function loadFilters() {
  try {
    const res = await fetchSpotFilters()
    filters.value = {
      categories: res?.categories || [],
      districts: res?.districts || []
    }
  } catch {
    // 筛选候选失败时，列表仍可用；用户可重进页面重试
  }
}

function onSearch() {
  load()
}

function selectCategory(category) {
  if (selectedCategory.value === category) return
  selectedCategory.value = category
  load()
}

function selectDistrict(district) {
  if (selectedDistrict.value === district) return
  selectedDistrict.value = district
  load()
}

function setRecommend(value) {
  if (onlyRecommend.value === value) return
  onlyRecommend.value = value
  load()
}

function resetFilters() {
  keyword.value = ''
  selectedCategory.value = ''
  selectedDistrict.value = ''
  onlyRecommend.value = false
  load()
}

async function loadMore() {
  if (!hasMore.value || loadingMore.value || status.value !== 'ready') return
  page.value += 1
  await load(false)
}

function openDetail(item) {
  uni.navigateTo({ url: `/pages/detail/detail?id=${item.id}` })
}

function openMine() {
  uni.navigateTo({ url: '/pages/mine/mine' })
}

function openAi() {
  uni.navigateTo({ url: '/pages/ai/ai' })
}

onReachBottom(() => {
  loadMore()
})

onMounted(() => {
  loadFilters()
  load()
})
</script>

<style scoped>
.page {
  min-height: 100vh;
  padding: 56px 18px 48px;
  box-sizing: border-box;
  background:
    radial-gradient(circle at 50% 0%, rgba(42, 157, 143, 0.16), transparent 46%),
    #f7f3ea;
}

.hero {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
}

.me-entry,
.ai-entry {
  position: absolute;
  top: 8px;
  padding: 7px 15px;
  border-radius: 999px;
  font-size: 13px;
  box-shadow: 0 6px 20px rgba(11, 60, 93, 0.06);
}

.me-entry {
  right: 0;
  background: #ffffff;
  color: #0b3c5d;
}

.ai-entry {
  right: 70px;
  background: #2a9d8f;
  color: #ffffff;
}

.brand-mark {
  width: 54px;
  height: 54px;
  line-height: 54px;
  text-align: center;
  border-radius: 16px;
  background: #0b3c5d;
  color: #f7f3ea;
  font-family: "Songti SC", "STSong", serif;
  font-size: 26px;
}

.eyebrow {
  margin-top: 18px;
  color: #2a9d8f;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.12em;
}

.title {
  margin-top: 8px;
  color: #0b3c5d;
  font-family: "Songti SC", "STSong", serif;
  font-size: 30px;
  font-weight: 700;
}

.lead {
  margin-top: 10px;
  color: #6b7280;
  font-size: 14px;
  line-height: 1.7;
}

.search-row {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 20px;
}

.search-input {
  flex: 1;
  height: 42px;
  padding: 0 14px;
  box-sizing: border-box;
  border-radius: 12px;
  background: #ffffff;
  color: #1f2d3d;
  font-size: 14px;
  box-shadow: 0 6px 24px rgba(11, 60, 93, 0.06);
}

.search-placeholder {
  color: #9aa5b1;
}

.search-button {
  height: 42px;
  line-height: 42px;
  padding: 0 18px;
  border-radius: 12px;
  background: #0b3c5d;
  color: #ffffff;
  font-size: 14px;
}

.filters {
  margin-top: 14px;
  padding: 12px 14px;
  border-radius: 16px;
  background: #ffffff;
  box-shadow: 0 6px 24px rgba(11, 60, 93, 0.05);
}

.filter-line {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  margin-top: 10px;
}

.filter-line:first-child {
  margin-top: 0;
}

.filter-label {
  flex-shrink: 0;
  width: 32px;
  padding-top: 5px;
  color: #8a95a3;
  font-size: 12px;
}

.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.chip {
  padding: 5px 11px;
  border-radius: 999px;
  background: #eef2f1;
  color: #52606d;
  font-size: 12px;
  line-height: 1.4;
}

.chip.active {
  background: #0b3c5d;
  color: #ffffff;
}

.state-card {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  margin-top: 18px;
  padding: 20px;
  border-radius: 16px;
  background: #ffffff;
  box-shadow: 0 6px 24px rgba(11, 60, 93, 0.05);
}

.state-title {
  color: #0b3c5d;
  font-size: 16px;
  font-weight: 700;
}

.state-desc {
  margin-top: 8px;
  color: #6b7280;
  font-size: 13px;
  line-height: 1.6;
}

.retry-button {
  margin-top: 14px;
  padding: 8px 16px;
  border-radius: 10px;
  background: #2a9d8f;
  color: #ffffff;
  font-size: 13px;
}

.list-wrap {
  margin-top: 14px;
}

.result-line {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 2px;
}

.result-count {
  color: #0b3c5d;
  font-size: 14px;
  font-weight: 700;
}

.result-hint {
  color: #98a3ae;
  font-size: 12px;
}

.spot-card {
  display: flex;
  gap: 12px;
  margin-top: 12px;
  padding: 12px;
  border-radius: 16px;
  background: #ffffff;
  box-shadow: 0 8px 26px rgba(11, 60, 93, 0.06);
}

.spot-cover {
  flex-shrink: 0;
  width: 112px;
  height: 104px;
  border-radius: 12px;
  background: #e4edf0;
}

.spot-cover.placeholder {
  display: flex;
  align-items: center;
  justify-content: center;
  color: #0b3c5d;
  font-family: "Songti SC", serif;
  font-size: 28px;
}

.spot-info {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
}

.spot-title-row {
  display: flex;
  align-items: center;
  gap: 8px;
}

.spot-name {
  color: #0b3c5d;
  font-size: 17px;
  font-weight: 700;
}

.badge {
  padding: 2px 7px;
  border-radius: 999px;
  background: #fff0e8;
  color: #c9563c;
  font-size: 10px;
}

.spot-meta {
  margin-top: 5px;
  color: #2a9d8f;
  font-size: 12px;
}

.spot-summary {
  margin-top: 6px;
  overflow: hidden;
  color: #6b7280;
  font-size: 12px;
  line-height: 1.6;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.spot-more {
  margin-top: 8px;
  color: #e76f51;
  font-size: 12px;
}

.list-footer {
  display: flex;
  justify-content: center;
  padding: 18px 0 4px;
}

.load-more {
  padding: 9px 22px;
  border-radius: 999px;
  background: #ffffff;
  color: #0b3c5d;
  font-size: 13px;
  box-shadow: 0 6px 20px rgba(11, 60, 93, 0.06);
}

.footer-text {
  color: #98a3ae;
  font-size: 12px;
}
</style>
