<!--
  pages/mine/mine.vue：用户端“我的”。

  职责：展示并修改设备游客昵称、我的收藏与我的打卡；停用用户仍可查看但写操作禁用。
  数据：全部通过 api/user.js 走 X-Device-Id；onShow 时刷新，收藏/打卡后返回本页自动更新。
-->
<template>
  <view class="mine-page">
    <!-- #ifdef APP-PLUS -->
    <view class="server-card" @click="editServerBase">
      <view class="server-main">
        <text class="server-label">后端服务器</text>
        <text class="server-value">{{ serverBase }}</text>
      </view>
      <text class="server-edit">修改</text>
    </view>
    <!-- #endif -->

    <view v-if="initialLoading" class="state-card">
      <text class="state-title">正在加载我的信息…</text>
      <text class="state-desc">首次访问会自动创建一个游客身份。</text>
    </view>

    <view v-else-if="loadError" class="state-card">
      <text class="state-title">加载失败</text>
      <text class="state-desc">{{ loadError }}</text>
      <view class="retry-button" @click="refreshAll">重新加载</view>
    </view>

    <view v-else>
      <view class="profile-card">
        <view class="avatar">{{ avatarText }}</view>
        <view class="profile-main">
          <text class="profile-name">{{ me ? me.nickname : '智游游客' }}</text>
          <text class="device-id">设备：{{ me ? me.device_id : '—' }}</text>
          <text v-if="me && me.status !== 1" class="disabled-tip">
            账号已停用：可以查看，不能修改资料、收藏或打卡。
          </text>
        </view>
      </view>

      <view class="edit-card">
        <input
          v-model="nicknameInput"
          class="nickname-input"
          maxlength="50"
          placeholder="输入新昵称"
          :disabled="savingNickname || !canWrite"
        />
        <view
          class="save-btn"
          :class="{ disabled: !canWrite || savingNickname }"
          @click="saveNickname"
        >
          <text>{{ savingNickname ? '保存中…' : '保存昵称' }}</text>
        </view>
      </view>

      <view class="stats-row">
        <view class="stat-card" @click="switchTab('favorites')">
          <text class="stat-num">{{ favoritesTotal }}</text>
          <text class="stat-label">我的收藏</text>
        </view>
        <view class="stat-card" @click="switchTab('checkins')">
          <text class="stat-num">{{ checkinsTotal }}</text>
          <text class="stat-label">我的打卡</text>
        </view>
      </view>

      <view class="tabs">
        <view
          class="tab"
          :class="{ active: activeTab === 'favorites' }"
          @click="switchTab('favorites')"
        >
          <text>收藏</text>
        </view>
        <view
          class="tab"
          :class="{ active: activeTab === 'checkins' }"
          @click="switchTab('checkins')"
        >
          <text>打卡</text>
        </view>
      </view>

      <view v-if="activeTab === 'favorites'">
        <view v-if="favorites.length === 0" class="empty-card">
          <text class="empty-title">还没有收藏景点</text>
          <text class="empty-desc">在景点详情页点“收藏景点”，这里就会出现。</text>
          <view class="empty-btn" @click="goHome">去首页逛逛</view>
        </view>
        <view v-else>
          <view v-for="item in favorites" :key="item.id" class="favorite-card">
            <image
              v-if="item.image"
              class="fav-cover"
              :src="assetUrl(item.image)"
              mode="aspectFill"
              @click="openSpot(item)"
            />
            <view v-else class="fav-cover placeholder" @click="openSpot(item)">游</view>
            <view class="fav-main" @click="openSpot(item)">
              <view class="fav-title-row">
                <text class="fav-name">{{ item.spot_name }}</text>
                <text v-if="item.spot_status !== 1" class="off-badge">已下架</text>
              </view>
              <text class="fav-meta">{{ item.district }} · {{ item.category }}</text>
              <text class="fav-summary">{{ item.summary }}</text>
            </view>
            <view
              class="remove-btn"
              :class="{ disabled: !canWrite || favoriteRemoving }"
              @click="cancelFavorite(item)"
            >
              <text>取消</text>
            </view>
          </view>
          <view
            v-if="favoritesHasMore"
            class="load-more"
            :class="{ disabled: favoritesLoadingMore || favoriteRemoving }"
            @click="loadMoreFavorites"
          >
            <text>{{ favoritesLoadingMore ? '加载中…' : '加载更多收藏' }}</text>
          </view>
        </view>
      </view>

      <view v-else>
        <view v-if="checkins.length === 0" class="empty-card">
          <text class="empty-title">还没有打卡记录</text>
          <text class="empty-desc">进入景点详情页，用“在此打卡”或在演示时用景点坐标模拟打卡。</text>
          <view class="empty-btn" @click="goHome">去首页逛逛</view>
        </view>
        <view v-else>
          <view v-for="item in checkins" :key="item.id" class="checkin-card">
            <view class="checkin-head">
              <text class="checkin-spot">{{ item.spot_name }}</text>
              <text class="checkin-time">{{ item.checkin_time }}</text>
            </view>
            <text class="checkin-info">
              距离 {{ item.distance_m }} 米 · 打卡半径 {{ item.radius_m }} 米
            </text>
          </view>
          <view
            v-if="checkinsHasMore"
            class="load-more"
            :class="{ disabled: checkinsLoadingMore }"
            @click="loadMoreCheckins"
          >
            <text>{{ checkinsLoadingMore ? '加载中…' : '加载更多打卡' }}</text>
          </view>
        </view>
      </view>
    </view>
  </view>
</template>

<script setup>
import { computed, ref } from 'vue'
import { onPullDownRefresh, onShow } from '@dcloudio/uni-app'
import {
  fetchFavorites,
  fetchMe,
  fetchMyCheckins,
  removeFavorite,
  updateMe
} from '../../api/user'
import { assetUrl, DEFAULT_APP_SERVER, saveAppServerBase, SERVER_BASE } from '../../utils/runtime'

const PAGE_SIZE = 10

const initialLoading = ref(true)
const loadError = ref('')
const refreshing = ref(false)
const me = ref(null)
const nicknameInput = ref('')
const savingNickname = ref(false)
const activeTab = ref('favorites')
const serverBase = ref(SERVER_BASE || DEFAULT_APP_SERVER)

const favorites = ref([])
const favoritesTotal = ref(0)
const favoritesPage = ref(1)
const favoritesHasMore = ref(false)
const favoritesLoadingMore = ref(false)
const favoriteRemoving = ref(false)

const checkins = ref([])
const checkinsTotal = ref(0)
const checkinsPage = ref(1)
const checkinsHasMore = ref(false)
const checkinsLoadingMore = ref(false)

/**
 * 官方 App 修改电脑后端地址。保存后重启页面，让接口前缀与图片地址一起重新读取。
 * 普通 H5 不显示该入口，仍使用相对路径 /api。
 */
function editServerBase() {
  // #ifdef APP-PLUS
  uni.showModal({
    title: '后端服务器地址',
    editable: true,
    content: serverBase.value,
    placeholderText: 'http://电脑IP:5000',
    confirmText: '保存并重启',
    success(res) {
      if (!res.confirm) return
      const saved = saveAppServerBase(res.content)
      if (!saved) {
        uni.showToast({ title: '地址格式不正确，例如 http://192.168.1.10:5000', icon: 'none' })
        return
      }
      serverBase.value = saved
      uni.showToast({ title: '已保存，正在重启…', icon: 'none' })
      setTimeout(() => {
        if (typeof plus !== 'undefined' && plus.runtime && plus.runtime.restart) {
          plus.runtime.restart()
        }
      }, 700)
    }
  })
  // #endif
}
// 收藏与打卡各自维护数据版本：取消收藏后的重载只需让旧的收藏请求失效，不打断打卡刷新。
let favoritesEpoch = 0
let checkinsEpoch = 0

const canWrite = computed(() => !!me.value && me.value.status === 1)
const avatarText = computed(() => {
  const nickname = me.value?.nickname
  return nickname ? nickname.slice(0, 1) : '海'
})

function applyFavorites(res, reset) {
  const rows = res?.list || []
  favorites.value = reset ? rows : favorites.value.concat(rows)
  favoritesTotal.value = res?.total || 0
  favoritesHasMore.value = favorites.value.length < favoritesTotal.value
}

function applyCheckins(res, reset) {
  const rows = res?.list || []
  checkins.value = reset ? rows : checkins.value.concat(rows)
  checkinsTotal.value = res?.total || 0
  checkinsHasMore.value = checkins.value.length < checkinsTotal.value
}

async function refreshAll() {
  if (refreshing.value) return
  refreshing.value = true
  const favEpoch = ++favoritesEpoch
  const checkEpoch = ++checkinsEpoch
  const hadContent = !!me.value
  if (!hadContent) {
    initialLoading.value = true
    loadError.value = ''
  }
  favoritesLoadingMore.value = false
  checkinsLoadingMore.value = false
  try {
    const [profileRes, favoritesRes, checkinsRes] = await Promise.all([
      fetchMe(),
      fetchFavorites({ page: 1, page_size: PAGE_SIZE }),
      fetchMyCheckins({ page: 1, page_size: PAGE_SIZE })
    ])
    me.value = profileRes
    nicknameInput.value = profileRes?.nickname || ''
    // 请求期间如果取消收藏已触发更新的首页重载，旧刷新结果不得覆盖它。
    if (favEpoch === favoritesEpoch) {
      favoritesPage.value = 1
      applyFavorites(favoritesRes, true)
    }
    if (checkEpoch === checkinsEpoch) {
      checkinsPage.value = 1
      applyCheckins(checkinsRes, true)
    }
    loadError.value = ''
  } catch (err) {
    if (hadContent) {
      // 下拉刷新失败时保留已有资料、收藏和打卡，不把整页切到错误态。
      uni.showToast({ title: '刷新失败，请稍后重试', icon: 'none' })
    } else {
      loadError.value = err?.message || '加载失败，请稍后重试'
    }
  } finally {
    initialLoading.value = false
    refreshing.value = false
  }
}

async function saveNickname() {
  if (savingNickname.value) return
  if (!canWrite.value) {
    uni.showToast({ title: '账号已停用，不能修改资料', icon: 'none' })
    return
  }
  const nickname = nicknameInput.value.trim()
  if (!nickname) {
    uni.showToast({ title: '昵称不能为空', icon: 'none' })
    return
  }
  if (me.value && nickname === me.value.nickname) {
    uni.showToast({ title: '昵称没有变化', icon: 'none' })
    return
  }
  savingNickname.value = true
  try {
    const updated = await updateMe({ nickname })
    me.value = updated
    nicknameInput.value = updated.nickname
    uni.showToast({ title: '昵称已更新', icon: 'success' })
  } catch {
    // request.js 已提示后端错误（含 403）
  } finally {
    savingNickname.value = false
  }
}

function switchTab(tab) {
  activeTab.value = tab
}

function goHome() {
  uni.reLaunch({ url: '/pages/index/index' })
}

function openSpot(item) {
  if (item.spot_status !== 1) {
    uni.showToast({ title: '该景点已下架', icon: 'none' })
    return
  }
  uni.navigateTo({ url: `/pages/detail/detail?id=${item.spot_id}` })
}

async function reloadFirstFavorites() {
  const epoch = ++favoritesEpoch
  favoritesLoadingMore.value = false
  try {
    const res = await fetchFavorites({ page: 1, page_size: PAGE_SIZE })
    if (epoch !== favoritesEpoch) return
    favoritesPage.value = 1
    applyFavorites(res, true)
  } catch (err) {
    if (epoch !== favoritesEpoch) return
    uni.showToast({ title: err?.message || '刷新收藏失败', icon: 'none' })
  }
}

async function removeFavoriteItem(item) {
  if (favoriteRemoving.value) return
  favoriteRemoving.value = true
  try {
    await removeFavorite(item.spot_id)
    uni.showToast({ title: '已取消收藏', icon: 'none' })
    await reloadFirstFavorites()
  } catch {
    // request.js 已提示
  } finally {
    favoriteRemoving.value = false
  }
}

function cancelFavorite(item) {
  if (!canWrite.value) {
    uni.showToast({ title: '账号已停用，不能取消收藏', icon: 'none' })
    return
  }
  if (favoriteRemoving.value) return
  uni.showModal({
    title: '取消收藏',
    content: `确定取消收藏「${item.spot_name}」吗？`,
    success(res) {
      if (res.confirm) removeFavoriteItem(item)
    }
  })
}

async function loadMoreFavorites() {
  if (!favoritesHasMore.value || favoritesLoadingMore.value || refreshing.value || favoriteRemoving.value) return
  const epoch = favoritesEpoch
  favoritesLoadingMore.value = true
  const nextPage = favoritesPage.value + 1
  try {
    const res = await fetchFavorites({ page: nextPage, page_size: PAGE_SIZE })
    if (epoch !== favoritesEpoch) return
    favoritesPage.value = nextPage
    applyFavorites(res, false)
  } catch (err) {
    if (epoch !== favoritesEpoch) return
    uni.showToast({ title: err?.message || '加载失败', icon: 'none' })
  } finally {
    if (epoch === favoritesEpoch) favoritesLoadingMore.value = false
  }
}

async function loadMoreCheckins() {
  if (!checkinsHasMore.value || checkinsLoadingMore.value || refreshing.value) return
  const epoch = checkinsEpoch
  checkinsLoadingMore.value = true
  const nextPage = checkinsPage.value + 1
  try {
    const res = await fetchMyCheckins({ page: nextPage, page_size: PAGE_SIZE })
    if (epoch !== checkinsEpoch) return
    checkinsPage.value = nextPage
    applyCheckins(res, false)
  } catch (err) {
    if (epoch !== checkinsEpoch) return
    uni.showToast({ title: err?.message || '加载失败', icon: 'none' })
  } finally {
    if (epoch === checkinsEpoch) checkinsLoadingMore.value = false
  }
}

onPullDownRefresh(async () => {
  try {
    await refreshAll()
  } finally {
    uni.stopPullDownRefresh()
  }
})

onShow(() => {
  refreshAll()
})
</script>

<style scoped>
.mine-page {
  min-height: 100vh;
  padding: 16px 16px 44px;
  box-sizing: border-box;
  background:
    radial-gradient(circle at 50% 0%, rgba(42, 157, 143, 0.14), transparent 40%),
    #f7f3ea;
}

.profile-card {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 18px;
  border-radius: 18px;
  background: linear-gradient(135deg, #0b3c5d, #176b7b);
  box-shadow: 0 10px 28px rgba(11, 60, 93, 0.16);
}

.server-card {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 14px;
  padding: 12px 14px;
  border: 1px solid #dfe8e8;
  border-radius: 14px;
  background: #ffffff;
}

.server-main {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
}

.server-label {
  color: #0b3c5d;
  font-size: 13px;
  font-weight: 700;
}

.server-value {
  margin-top: 4px;
  color: #5c6b73;
  font-size: 12px;
  word-break: break-all;
}

.server-edit {
  flex-shrink: 0;
  color: #b2552d;
  font-size: 13px;
  font-weight: 700;
}

.avatar {
  flex-shrink: 0;
  width: 58px;
  height: 58px;
  line-height: 58px;
  border-radius: 18px;
  background: #f7f3ea;
  color: #0b3c5d;
  font-family: "Songti SC", "STSong", serif;
  font-size: 26px;
  font-weight: 700;
  text-align: center;
}

.profile-main {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
}

.profile-name {
  color: #ffffff;
  font-size: 20px;
  font-weight: 700;
}

.device-id {
  margin-top: 6px;
  color: #cfe4e8;
  font-size: 12px;
}

.disabled-tip {
  margin-top: 8px;
  color: #ffe7b0;
  font-size: 12px;
  line-height: 1.6;
}

.edit-card {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 12px;
  padding: 12px;
  border-radius: 14px;
  background: #ffffff;
  box-shadow: 0 6px 22px rgba(11, 60, 93, 0.05);
}

.nickname-input {
  flex: 1;
  height: 40px;
  padding: 0 12px;
  box-sizing: border-box;
  border-radius: 10px;
  background: #f3f6f5;
  color: #1f2d3d;
  font-size: 14px;
}

.save-btn {
  flex-shrink: 0;
  padding: 0 16px;
  height: 40px;
  line-height: 40px;
  border-radius: 10px;
  background: #2a9d8f;
  color: #ffffff;
  font-size: 13px;
}

.save-btn.disabled,
.remove-btn.disabled,
.load-more.disabled {
  opacity: 0.5;
}

.stats-row {
  display: flex;
  gap: 10px;
  margin-top: 12px;
}

.stat-card {
  display: flex;
  flex: 1;
  flex-direction: column;
  align-items: center;
  padding: 13px 8px;
  border-radius: 14px;
  background: #ffffff;
  box-shadow: 0 6px 22px rgba(11, 60, 93, 0.05);
}

.stat-num {
  color: #0b3c5d;
  font-size: 22px;
  font-weight: 700;
}

.stat-label {
  margin-top: 3px;
  color: #8a95a3;
  font-size: 12px;
}

.tabs {
  display: flex;
  margin-top: 18px;
  padding: 4px;
  border-radius: 12px;
  background: #e8eeec;
}

.tab {
  flex: 1;
  padding: 8px 0;
  border-radius: 9px;
  color: #63717d;
  font-size: 14px;
  text-align: center;
}

.tab.active {
  background: #0b3c5d;
  color: #ffffff;
  font-weight: 600;
}

.favorite-card,
.checkin-card {
  margin-top: 12px;
  border-radius: 15px;
  background: #ffffff;
  box-shadow: 0 6px 22px rgba(11, 60, 93, 0.05);
}

.favorite-card {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 11px;
}

.fav-cover {
  flex-shrink: 0;
  width: 92px;
  height: 78px;
  border-radius: 11px;
  background: #e4edf0;
}

.fav-cover.placeholder {
  display: flex;
  align-items: center;
  justify-content: center;
  color: #0b3c5d;
  font-family: "Songti SC", serif;
  font-size: 26px;
}

.fav-main {
  flex: 1;
  min-width: 0;
}

.fav-title-row {
  display: flex;
  align-items: center;
  gap: 6px;
}

.fav-name {
  color: #0b3c5d;
  font-size: 15px;
  font-weight: 700;
}

.off-badge {
  padding: 2px 6px;
  border-radius: 999px;
  background: #eef1f3;
  color: #7b8794;
  font-size: 10px;
}

.fav-meta {
  display: block;
  margin-top: 4px;
  color: #2a9d8f;
  font-size: 11px;
}

.fav-summary {
  display: block;
  margin-top: 5px;
  overflow: hidden;
  color: #6b7280;
  font-size: 12px;
  line-height: 1.5;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.remove-btn {
  flex-shrink: 0;
  padding: 5px 9px;
  border-radius: 8px;
  background: #fff0e8;
  color: #c9563c;
  font-size: 12px;
}

.checkin-card {
  padding: 13px 14px;
}

.checkin-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.checkin-spot {
  color: #0b3c5d;
  font-size: 15px;
  font-weight: 700;
}

.checkin-time {
  flex-shrink: 0;
  color: #98a3ae;
  font-size: 11px;
}

.checkin-info {
  display: block;
  margin-top: 8px;
  color: #52606d;
  font-size: 12px;
}

.empty-card {
  display: flex;
  flex-direction: column;
  align-items: center;
  margin-top: 12px;
  padding: 26px 18px;
  border-radius: 15px;
  background: #ffffff;
  text-align: center;
  box-shadow: 0 6px 22px rgba(11, 60, 93, 0.05);
}

.empty-title {
  color: #0b3c5d;
  font-size: 15px;
  font-weight: 700;
}

.empty-desc {
  margin-top: 8px;
  color: #7b8794;
  font-size: 12px;
  line-height: 1.7;
}

.empty-btn,
.retry-button {
  margin-top: 14px;
  padding: 8px 18px;
  border-radius: 10px;
  background: #2a9d8f;
  color: #ffffff;
  font-size: 13px;
}

.load-more {
  margin: 14px auto 0;
  padding: 9px 20px;
  width: fit-content;
  border-radius: 999px;
  background: #ffffff;
  color: #0b3c5d;
  font-size: 13px;
  box-shadow: 0 6px 20px rgba(11, 60, 93, 0.06);
}

.state-card {
  margin-top: 18px;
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
</style>
