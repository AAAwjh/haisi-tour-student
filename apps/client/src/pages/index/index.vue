<!--
  pages/index/index.vue：全国景点首页。

  职责：顶部轮播、精选推荐、全国景点搜索与省份/城市/类型/推荐筛选、分页加载。
  数据：/api/spots/banners、/api/spots/filters、/api/spots。
-->
<template>
  <view class="page">
    <view class="hero">
      <view class="hero-top">
        <view class="brand">
          <view class="brand-mark">游</view>
          <view class="brand-copy">
            <text class="eyebrow">CHINA TRAVEL CHECK-IN</text>
            <text class="title">智游中国</text>
          </view>
        </view>
        <view class="hero-actions">
          <view class="ai-entry" @click="openAi">AI 导游</view>
          <view class="me-entry" @click="openMine">我的</view>
        </view>
      </view>
      <text class="lead">从泉州海丝古迹到全国名胜，发现值得打卡的中国风景。</text>
    </view>

    <view class="banner-wrap">
      <view v-if="bannerStatus === 'loading'" class="banner-skeleton">
        <text>正在加载精选轮播…</text>
      </view>
      <view v-else-if="banners.length" class="banner-stage">
        <swiper
          class="banner-swiper"
          :indicator-dots="true"
          :autoplay="bannerAutoplay"
          :circular="true"
          :interval="4500"
          :duration="550"
          :current="bannerCurrent"
          indicator-color="rgba(255,255,255,0.45)"
          indicator-active-color="#ffffff"
          @change="onBannerChange"
        >
          <swiper-item v-for="banner in banners" :key="banner.id">
            <view class="banner-item" @click="openDetail(banner)">
              <image
                v-if="banner.image && !brokenCovers[bannerKey(banner)]"
                class="banner-image"
                :src="assetUrl(banner.image)"
                mode="aspectFill"
                @error="markBroken(bannerKey(banner))"
              />
              <view v-else class="banner-image banner-placeholder">智游中国</view>
              <view class="banner-mask" />
              <view class="banner-copy">
                <text class="banner-tag">精选推荐</text>
                <text class="banner-name">{{ banner.name }}</text>
                <text class="banner-sub">{{ banner.province }} · {{ banner.city }} · {{ banner.category }}</text>
              </view>
            </view>
          </swiper-item>
        </swiper>
        <view class="banner-play" @click.stop="toggleBannerPlay">
          <text>{{ bannerAutoplay ? '暂停' : '播放' }}</text>
        </view>
      </view>
      <view v-else class="banner-fallback">
        <text class="fallback-title">{{ bannerError ? '轮播暂时不可用' : '发现中国之美' }}</text>
        <text class="fallback-desc">{{ bannerError ? '请稍后刷新页面重试。' : '更多精选目的地正在整理中。' }}</text>
      </view>
    </view>

    <view class="search-row">
      <input
        v-model="keyword"
        class="search-input"
        placeholder="搜索景点名称 / 省市 / 简介 / 地址"
        placeholder-class="search-placeholder"
        confirm-type="search"
        @confirm="onSearch"
      />
      <view class="search-button" @click="onSearch">搜索</view>
    </view>

    <view class="filters">
      <view class="filter-pickers">
        <picker :range="provinceOptions" :value="provinceIndex" @change="onProvinceChange">
          <view class="picker-box">
            <text class="picker-label">省份</text>
            <text class="picker-value">{{ selectedProvince || '全部省份' }}</text>
            <text class="picker-arrow">▾</text>
          </view>
        </picker>
        <picker
          :range="cityOptions"
          :value="cityIndex"
          :disabled="!selectedProvince"
          @change="onCityChange"
        >
          <view class="picker-box" :class="{ disabled: !selectedProvince }">
            <text class="picker-label">城市</text>
            <text class="picker-value">{{ selectedCity || (selectedProvince ? '全部城市' : '先选省份') }}</text>
            <text class="picker-arrow">▾</text>
          </view>
        </picker>
        <picker :range="categoryOptions" :value="categoryIndex" @change="onCategoryChange">
          <view class="picker-box">
            <text class="picker-label">类型</text>
            <text class="picker-value">{{ selectedCategory || '全部类型' }}</text>
            <text class="picker-arrow">▾</text>
          </view>
        </picker>
      </view>
      <view class="recommend-row">
        <text class="filter-label">推荐</text>
        <view class="chips">
          <view class="chip" :class="{ active: !onlyRecommend }" @click="setRecommend(false)">不限</view>
          <view class="chip" :class="{ active: onlyRecommend }" @click="setRecommend(true)">只看推荐</view>
        </view>
        <text v-if="isResultMode" class="reset-link" @click="resetFilters">清空筛选</text>
      </view>
    </view>

    <view class="content-sections" :class="{ 'results-first': isResultMode }">
      <view class="featured-section">
        <view class="section-head">
          <view>
            <text class="section-kicker">EDITOR'S PICKS</text>
            <text class="section-title">精选推荐</text>
          </view>
          <text class="section-more" @click="quickRecommend">查看全部推荐 →</text>
        </view>

        <view v-if="recommendStatus === 'loading'" class="recommend-placeholder">
          <text>正在挑选值得出发的景点…</text>
        </view>
        <view v-else-if="recommendations.length === 0" class="recommend-placeholder">
          <text>{{ recommendError ? '推荐加载失败，可继续浏览下方景点列表。' : '暂无推荐景点，先看看全部景点吧。' }}</text>
        </view>
        <view v-else class="recommend-grid">
          <view
            v-for="item in recommendations"
            :key="`rec-${item.id}`"
            class="rec-card"
            @click="openDetail(item)"
          >
            <view class="rec-cover-wrap">
              <image
                v-if="item.image && !brokenCovers[`rec-${item.id}`]"
                class="rec-cover"
                  :src="assetUrl(item.image)"
                mode="aspectFill"
                @error="markBroken(`rec-${item.id}`)"
              />
              <view v-else class="rec-cover rec-placeholder">游</view>
              <text class="rec-category">{{ item.category }}</text>
            </view>
            <view class="rec-body">
              <text class="rec-name">{{ item.name }}</text>
              <text class="rec-meta">{{ item.province }} · {{ item.city }}</text>
              <text class="rec-summary">{{ item.summary }}</text>
            </view>
          </view>
        </view>
      </view>

      <view class="results-section">
        <view class="section-head list-head">
          <view>
            <text class="section-kicker">{{ isResultMode ? 'SEARCH RESULTS' : 'EXPLORE CHINA' }}</text>
            <text class="section-title">{{ isResultMode ? '搜索结果' : '全国景点' }}</text>
          </view>
          <text v-if="status === 'ready'" class="result-count">共 {{ total }} 个景点</text>
        </view>

        <view v-if="status === 'loading'" class="state-card">
          <text class="state-title">{{ isResultMode ? '正在搜索景点…' : '正在加载全国景点…' }}</text>
          <text class="state-desc">{{ isResultMode ? '正在按条件筛选，请稍候。' : '首次加载会稍慢，请稍候。' }}</text>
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
          <view v-for="item in list" :key="item.id" class="spot-card" @click="openDetail(item)">
            <image
              v-if="item.image && !brokenCovers[`list-${item.id}`]"
              class="spot-cover"
                :src="assetUrl(item.image)"
              mode="aspectFill"
              @error="markBroken(`list-${item.id}`)"
            />
            <view v-else class="spot-cover placeholder">游</view>
            <view class="spot-info">
              <view class="spot-title-row">
                <text class="spot-name">{{ item.name }}</text>
                <text v-if="item.is_recommend" class="badge">推荐</text>
              </view>
              <text class="spot-meta">{{ item.province }} · {{ item.city }} · {{ item.category }}</text>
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
    </view>
  </view>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { onPullDownRefresh, onReachBottom } from '@dcloudio/uni-app'
import { fetchSpotBanners, fetchSpotFilters, fetchSpots } from '../../api/spots'
import { assetUrl } from '../../utils/runtime'

const PAGE_SIZE = 8

const status = ref('loading') // loading | ready | error
const errorMsg = ref('')
const list = ref([])
const total = ref(0)
const page = ref(1)
const hasMore = ref(false)
const loadingMore = ref(false)

const bannerStatus = ref('loading') // loading | ready | error
const banners = ref([])
const bannerError = ref('')
const bannerAutoplay = ref(true)
const bannerCurrent = ref(0)

const recommendStatus = ref('loading') // loading | ready | error
const recommendations = ref([])
const recommendError = ref('')
const brokenCovers = ref({})

const keyword = ref('')
// 输入框里的 keyword 是草稿；只有点击搜索/键盘回车提交后才更新 effectiveKeyword。
const effectiveKeyword = ref('')
const selectedProvince = ref('')
const selectedCity = ref('')
const selectedCategory = ref('')
const onlyRecommend = ref(false)
const filters = ref({ categories: [], provinces: [], regions: [] })

let reqSeq = 0
let isRefreshing = false

const provinceOptions = computed(() => ['全部省份', ...(filters.value.provinces || [])])
const provinceIndex = computed(() => {
  if (!selectedProvince.value) return 0
  const index = provinceOptions.value.indexOf(selectedProvince.value)
  return index < 0 ? 0 : index
})

const cityOptions = computed(() => {
  if (!selectedProvince.value) return ['全部城市']
  const region = (filters.value.regions || []).find(
    (item) => item.province === selectedProvince.value
  )
  return ['全部城市', ...((region && region.cities) || [])]
})
const cityIndex = computed(() => {
  if (!selectedCity.value) return 0
  const index = cityOptions.value.indexOf(selectedCity.value)
  return index < 0 ? 0 : index
})

const categoryOptions = computed(() => ['全部类型', ...(filters.value.categories || [])])
const categoryIndex = computed(() => {
  if (!selectedCategory.value) return 0
  const index = categoryOptions.value.indexOf(selectedCategory.value)
  return index < 0 ? 0 : index
})

const isResultMode = computed(
  () =>
    !!effectiveKeyword.value ||
    !!selectedProvince.value ||
    !!selectedCity.value ||
    !!selectedCategory.value ||
    onlyRecommend.value
)

function bannerKey(item) {
  return `banner-${item.id}`
}

function markBroken(key) {
  if (brokenCovers.value[key]) return
  brokenCovers.value = { ...brokenCovers.value, [key]: true }
}

function buildParams(pageNumber = page.value) {
  const params = { page: pageNumber, page_size: PAGE_SIZE }
  if (effectiveKeyword.value) params.keyword = effectiveKeyword.value
  if (selectedProvince.value) params.province = selectedProvince.value
  if (selectedCity.value) params.city = selectedCity.value
  if (selectedCategory.value) params.category = selectedCategory.value
  if (onlyRecommend.value) params.recommend = 1
  return params
}

async function load() {
  page.value = 1
  status.value = 'loading'
  errorMsg.value = ''
  list.value = []
  loadingMore.value = false
  const current = ++reqSeq
  try {
    const res = await fetchSpots(buildParams(1))
    if (current !== reqSeq) return
    const rows = res.list || []
    list.value = rows
    total.value = res.total || 0
    hasMore.value = list.value.length < total.value
    status.value = 'ready'
  } catch (err) {
    if (current !== reqSeq) return
    errorMsg.value = err?.message || '加载失败'
    status.value = 'error'
  }
}

async function loadFilters() {
  try {
    const res = await fetchSpotFilters()
    filters.value = {
      categories: res?.categories || [],
      provinces: res?.provinces || [],
      regions: res?.regions || []
    }
  } catch {
    // 筛选候选失败时列表仍可用；默认展示全部景点
  }
}

function applyBanners(res) {
  const rows = Array.isArray(res?.list) ? res.list : []
  const currentId = banners.value[bannerCurrent.value]?.id
  banners.value = rows
  bannerStatus.value = 'ready'
  bannerError.value = ''
  if (currentId !== undefined) {
    const index = rows.findIndex((item) => item?.id === currentId)
    bannerCurrent.value = index >= 0 ? index : 0
  } else {
    bannerCurrent.value = 0
  }
}

async function loadBanners() {
  bannerStatus.value = 'loading'
  bannerError.value = ''
  try {
    applyBanners(await fetchSpotBanners())
  } catch (err) {
    banners.value = []
    bannerError.value = err?.message || '加载失败'
    bannerStatus.value = 'error'
  }
}

function applyRecommendations(res) {
  recommendations.value = Array.isArray(res?.list) ? res.list : []
  recommendStatus.value = 'ready'
  recommendError.value = ''
}

async function loadRecommendations() {
  recommendStatus.value = 'loading'
  recommendError.value = ''
  try {
    applyRecommendations(await fetchSpots({ recommend: 1, page: 1, page_size: 6 }))
  } catch (err) {
    recommendations.value = []
    recommendError.value = err?.message || '加载失败'
    recommendStatus.value = 'error'
  }
}

async function refreshPage() {
  if (isRefreshing) return
  isRefreshing = true
  // 先让还在途中的列表请求（包括触底加载）失效，刷新期间不提交新的触底请求。
  const listToken = ++reqSeq
  loadingMore.value = false
  let failed = false
  try {
    const [filtersResult, bannersResult, recommendsResult, listResult] = await Promise.allSettled([
      fetchSpotFilters(),
      fetchSpotBanners(),
      fetchSpots({ recommend: 1, page: 1, page_size: 6 }),
      fetchSpots(buildParams(1))
    ])

    if (filtersResult.status === 'fulfilled') {
      const res = filtersResult.value
      filters.value = {
        categories: res?.categories || [],
        provinces: res?.provinces || [],
        regions: res?.regions || []
      }
    } else {
      failed = true
    }

    if (bannersResult.status === 'fulfilled') {
      applyBanners(bannersResult.value)
    } else {
      failed = true
      if (banners.value.length === 0 && bannerStatus.value === 'loading') {
        bannerError.value = bannersResult.reason?.message || '加载失败'
        bannerStatus.value = 'error'
      }
    }

    if (recommendsResult.status === 'fulfilled') {
      applyRecommendations(recommendsResult.value)
    } else {
      failed = true
      if (recommendations.value.length === 0 && recommendStatus.value === 'loading') {
        recommendError.value = recommendsResult.reason?.message || '加载失败'
        recommendStatus.value = 'error'
      }
    }

    if (listResult.status === 'fulfilled') {
      // 如果刷新期间用户又改了筛选，旧请求结果直接丢弃。
      if (listToken === reqSeq) {
        const res = listResult.value
        const rows = res?.list || []
        list.value = rows
        total.value = res?.total || 0
        page.value = 1
        hasMore.value = list.value.length < total.value
        status.value = 'ready'
        errorMsg.value = ''
      }
    } else if (listToken === reqSeq) {
      failed = true
      // 已有内容或空结果状态一律保留；只在首次加载被中断时落到错误态。
      if (list.value.length === 0 && status.value === 'loading') {
        errorMsg.value = listResult.reason?.message || '刷新失败，请稍后重试'
        status.value = 'error'
      }
    }
  } catch {
    failed = true
    if (listToken === reqSeq && list.value.length === 0 && status.value === 'loading') {
      errorMsg.value = '刷新失败，请稍后重试'
      status.value = 'error'
    }
  } finally {
    isRefreshing = false
    uni.stopPullDownRefresh()
    if (failed) {
      uni.showToast({ title: '刷新失败，请稍后重试', icon: 'none' })
    }
  }
}

function onBannerChange(event) {
  bannerCurrent.value = Number(event?.detail?.current || 0)
}

function toggleBannerPlay() {
  bannerAutoplay.value = !bannerAutoplay.value
}

function onSearch() {
  const trimmed = keyword.value.trim()
  keyword.value = trimmed
  effectiveKeyword.value = trimmed
  load()
}

function onProvinceChange(event) {
  const index = Number(event?.detail?.value || 0)
  const province = index > 0 ? provinceOptions.value[index] : ''
  if (selectedProvince.value === province) return
  selectedProvince.value = province
  selectedCity.value = ''
  load()
}

function onCityChange(event) {
  if (!selectedProvince.value) return
  const index = Number(event?.detail?.value || 0)
  const city = index > 0 ? cityOptions.value[index] : ''
  if (selectedCity.value === city) return
  selectedCity.value = city
  load()
}

function onCategoryChange(event) {
  const index = Number(event?.detail?.value || 0)
  const category = index > 0 ? categoryOptions.value[index] : ''
  if (selectedCategory.value === category) return
  selectedCategory.value = category
  load()
}

function setRecommend(value) {
  if (onlyRecommend.value === value) return
  onlyRecommend.value = value
  load()
}

function quickRecommend() {
  onlyRecommend.value = true
  keyword.value = ''
  effectiveKeyword.value = ''
  selectedProvince.value = ''
  selectedCity.value = ''
  selectedCategory.value = ''
  load()
}

function resetFilters() {
  keyword.value = ''
  effectiveKeyword.value = ''
  selectedProvince.value = ''
  selectedCity.value = ''
  selectedCategory.value = ''
  onlyRecommend.value = false
  load()
}

async function loadMore() {
  if (!hasMore.value || loadingMore.value || isRefreshing || status.value !== 'ready') return
  const nextPage = page.value + 1
  const current = ++reqSeq
  loadingMore.value = true
  try {
    const res = await fetchSpots(buildParams(nextPage))
    if (current !== reqSeq) return
    const rows = res?.list || []
    list.value = list.value.concat(rows)
    total.value = res?.total || 0
    page.value = nextPage
    hasMore.value = list.value.length < total.value
  } catch (err) {
    if (current !== reqSeq) return
    uni.showToast({ title: err?.message || '加载失败', icon: 'none' })
  } finally {
    if (current === reqSeq) loadingMore.value = false
  }
}

function openDetail(item) {
  if (!item?.id) return
  uni.navigateTo({ url: `/pages/detail/detail?id=${item.id}` })
}

function openMine() {
  uni.navigateTo({ url: '/pages/mine/mine' })
}

function openAi() {
  uni.navigateTo({ url: '/pages/ai/ai' })
}

onReachBottom(() => {
  // 结果模式下“精选推荐”位于列表下方，整页触底不再自动翻页，避免把新结果插到上方造成跳屏；列表内仍可点“加载更多”。
  if (isResultMode.value) return
  loadMore()
})

onPullDownRefresh(() => {
  refreshPage()
})

onMounted(() => {
  loadFilters()
  loadBanners()
  loadRecommendations()
  load()
})
</script>

<style scoped>
.page {
  min-height: 100vh;
  margin: 0 auto;
  padding: 46px 18px 48px;
  box-sizing: border-box;
  background:
    radial-gradient(circle at 50% 0%, rgba(42, 157, 143, 0.16), transparent 42%),
    #f7f3ea;
}

.hero-top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.brand {
  display: flex;
  align-items: center;
  gap: 12px;
}

.brand-mark {
  display: flex;
  flex-shrink: 0;
  width: 54px;
  height: 54px;
  align-items: center;
  justify-content: center;
  border-radius: 16px;
  background: #0b3c5d;
  color: #f7f3ea;
  font-family: "Songti SC", "STSong", serif;
  font-size: 26px;
}

.brand-copy {
  display: flex;
  flex-direction: column;
}

.eyebrow,
.section-kicker {
  color: #2a9d8f;
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.12em;
}

.title {
  margin-top: 4px;
  color: #0b3c5d;
  font-family: "Songti SC", "STSong", serif;
  font-size: 28px;
  font-weight: 700;
}

.hero-actions {
  display: flex;
  flex-shrink: 0;
  gap: 8px;
  padding-top: 4px;
}

.ai-entry,
.me-entry {
  padding: 7px 13px;
  border-radius: 999px;
  font-size: 12px;
  box-shadow: 0 6px 20px rgba(11, 60, 93, 0.06);
}

.ai-entry {
  background: #2a9d8f;
  color: #ffffff;
}

.me-entry {
  background: #ffffff;
  color: #0b3c5d;
}

.lead {
  display: block;
  margin-top: 14px;
  color: #6b7280;
  font-size: 14px;
  line-height: 1.7;
}

.banner-wrap {
  position: relative;
  margin-top: 18px;
  overflow: hidden;
  border-radius: 20px;
  background: #e7efee;
  box-shadow: 0 12px 34px rgba(11, 60, 93, 0.12);
}

.banner-skeleton,
.banner-fallback {
  display: flex;
  flex-direction: column;
  min-height: 190px;
  align-items: center;
  justify-content: center;
  box-sizing: border-box;
  padding: 24px;
  background: linear-gradient(135deg, #0b3c5d, #2a7b82 62%, #e7b778);
  color: #ffffff;
  text-align: center;
}

.banner-skeleton text,
.banner-fallback .fallback-desc {
  margin-top: 8px;
  color: rgba(255, 255, 255, 0.8);
  font-size: 13px;
}

.fallback-title {
  font-family: "Songti SC", "STSong", serif;
  font-size: 25px;
  font-weight: 700;
}

.banner-stage {
  position: relative;
}

.banner-swiper {
  width: 100%;
  height: 220px;
}

.banner-item {
  position: relative;
  width: 100%;
  height: 100%;
  overflow: hidden;
}

.banner-image {
  display: block;
  width: 100%;
  height: 100%;
  background: #164d61;
}

.banner-placeholder,
.rec-placeholder,
.spot-cover.placeholder {
  display: flex;
  align-items: center;
  justify-content: center;
  color: #f7f3ea;
  font-family: "Songti SC", "STSong", serif;
  background: linear-gradient(135deg, #0b3c5d, #2a9d8f);
}

.banner-placeholder {
  font-size: 32px;
}

.banner-mask {
  position: absolute;
  inset: 0;
  background: linear-gradient(180deg, rgba(3, 19, 28, 0.02) 24%, rgba(3, 19, 28, 0.8) 100%);
}

.banner-copy {
  position: absolute;
  right: 18px;
  bottom: 24px;
  left: 18px;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
}

.banner-tag {
  padding: 3px 9px;
  border-radius: 999px;
  background: rgba(42, 157, 143, 0.92);
  color: #ffffff;
  font-size: 10px;
}

.banner-name {
  margin-top: 8px;
  color: #ffffff;
  font-family: "Songti SC", "STSong", serif;
  font-size: 25px;
  font-weight: 700;
  text-shadow: 0 2px 12px rgba(0, 0, 0, 0.24);
}

.banner-sub {
  margin-top: 5px;
  color: rgba(255, 255, 255, 0.84);
  font-size: 12px;
}

.banner-play {
  position: absolute;
  top: 12px;
  right: 12px;
  z-index: 2;
  padding: 4px 10px;
  border-radius: 999px;
  background: rgba(3, 19, 28, 0.42);
  color: #ffffff;
  font-size: 11px;
  backdrop-filter: blur(6px);
}

.search-row {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 18px;
}

.search-input {
  flex: 1;
  height: 44px;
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
  height: 44px;
  padding: 0 18px;
  border-radius: 12px;
  background: #0b3c5d;
  color: #ffffff;
  font-size: 14px;
  line-height: 44px;
}

.filters {
  margin-top: 14px;
  padding: 13px 14px;
  border-radius: 16px;
  background: #ffffff;
  box-shadow: 0 6px 24px rgba(11, 60, 93, 0.05);
}

.filter-pickers {
  display: flex;
  gap: 8px;
}

.filter-pickers picker {
  flex: 1;
  min-width: 0;
}

.picker-box {
  display: flex;
  min-height: 42px;
  flex-direction: column;
  justify-content: center;
  box-sizing: border-box;
  padding: 6px 9px;
  border: 1px solid #e7ece9;
  border-radius: 11px;
  background: #f6f8f6;
}

.picker-box.disabled {
  opacity: 0.55;
}

.picker-label {
  color: #98a3ae;
  font-size: 10px;
}

.picker-value {
  margin-top: 2px;
  overflow: hidden;
  color: #0b3c5d;
  font-size: 12px;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.picker-arrow {
  display: none;
}

.recommend-row {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 12px;
}

.filter-label {
  flex-shrink: 0;
  color: #8a95a3;
  font-size: 12px;
}

.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.chip {
  padding: 5px 12px;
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

.reset-link {
  margin-left: auto;
  color: #e76f51;
  font-size: 11px;
}

.content-sections {
  display: flex;
  flex-direction: column;
}

.featured-section,
.results-section {
  min-width: 0;
}

/* 结果模式：只调整两个区块的视觉顺序，DOM、请求状态与列表数据保持唯一。 */
.content-sections.results-first .results-section {
  order: 1;
}

.content-sections.results-first .featured-section {
  order: 2;
}

.section-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 12px;
  margin-top: 24px;
}

.section-head > view {
  display: flex;
  flex-direction: column;
}

.section-title {
  margin-top: 4px;
  color: #0b3c5d;
  font-family: "Songti SC", "STSong", serif;
  font-size: 21px;
  font-weight: 700;
}

.section-more,
.result-count {
  color: #2a9d8f;
  font-size: 12px;
}

.recommend-placeholder {
  margin-top: 12px;
  padding: 22px 16px;
  border-radius: 16px;
  background: #ffffff;
  color: #8a95a3;
  font-size: 13px;
  text-align: center;
  box-shadow: 0 6px 24px rgba(11, 60, 93, 0.04);
}

.recommend-grid {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  margin-top: 12px;
}

.rec-card {
  width: calc(50% - 6px);
  overflow: hidden;
  border-radius: 16px;
  background: #ffffff;
  box-shadow: 0 8px 24px rgba(11, 60, 93, 0.06);
}

.rec-cover-wrap {
  position: relative;
  height: 118px;
  overflow: hidden;
  background: #dfeae8;
}

.rec-cover {
  display: block;
  width: 100%;
  height: 100%;
}

.rec-placeholder {
  font-size: 28px;
}

.rec-category {
  position: absolute;
  top: 8px;
  left: 8px;
  padding: 2px 7px;
  border-radius: 999px;
  background: rgba(11, 60, 93, 0.7);
  color: #ffffff;
  font-size: 10px;
}

.rec-body {
  display: flex;
  flex-direction: column;
  padding: 10px 11px 12px;
}

.rec-name {
  overflow: hidden;
  color: #0b3c5d;
  font-size: 15px;
  font-weight: 700;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.rec-meta {
  margin-top: 4px;
  overflow: hidden;
  color: #2a9d8f;
  font-size: 11px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.rec-summary {
  display: -webkit-box;
  margin-top: 7px;
  overflow: hidden;
  color: #7a8694;
  font-size: 12px;
  line-height: 1.55;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}

.list-head {
  margin-top: 28px;
}

.state-card {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  margin-top: 14px;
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
  margin-top: 12px;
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
  height: 106px;
  border-radius: 12px;
  background: #e4edf0;
}

.spot-cover.placeholder {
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
  overflow: hidden;
  color: #0b3c5d;
  font-size: 16px;
  font-weight: 700;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.badge {
  flex-shrink: 0;
  padding: 2px 7px;
  border-radius: 999px;
  background: #fff0e8;
  color: #c9563c;
  font-size: 10px;
}

.spot-meta {
  margin-top: 5px;
  overflow: hidden;
  color: #2a9d8f;
  font-size: 11px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.spot-summary {
  margin-top: 6px;
  overflow: hidden;
  color: #6b7280;
  font-size: 12px;
  line-height: 1.55;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.spot-more {
  margin-top: 7px;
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
