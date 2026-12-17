<!--
  DashboardView.vue：管理端运营数据看板（选做拓展）。

  职责：只读展示总览指标、近 7 天打卡趋势、打卡/收藏 TOP5 与最近打卡。
  数据：GET /api/admin/dashboard，一次请求返回全部聚合，不修改任何业务数据。
  边界：没有图表库依赖，柱条用 CSS 渲染；数据为空时做空态，请求失败时在当前页重试。
-->
<template>
  <div class="dashboard-page" v-loading="loading">
    <div class="page-head">
      <div>
        <h1>数据看板</h1>
        <p>游客、内容、互动与 AI 问答的只读汇总；统计实时取自 MySQL，不修改任何数据。</p>
      </div>
      <div class="page-actions">
        <el-tag type="info" effect="plain">只读聚合</el-tag>
        <el-button :loading="loading" @click="load">
          <el-icon v-if="!loading"><Refresh /></el-icon>
          <span>刷新数据</span>
        </el-button>
      </div>
    </div>

    <div v-if="loadError" class="load-error">
      <strong>看板数据暂时不可用</strong>
      <p>{{ loadError }}</p>
      <el-button type="primary" plain @click="load">重新加载</el-button>
    </div>

    <template v-else>
      <section class="kpi-grid" aria-label="运营总览">
        <article v-for="item in kpis" :key="item.key" class="kpi-card" :class="`kpi-card--${item.tone}`">
          <div class="kpi-card__head">
            <span class="kpi-card__label">{{ item.label }}</span>
            <el-icon class="kpi-card__icon"><component :is="item.icon" /></el-icon>
          </div>
          <strong class="kpi-card__value">{{ item.value }}</strong>
          <span class="kpi-card__meta">{{ item.meta }}</span>
        </article>
      </section>

      <div class="panel-grid">
        <el-card class="panel" shadow="never">
          <template #header>
            <div class="panel-head">
              <div>
                <h2>近 7 天打卡趋势</h2>
                <p>按服务器本地日期聚合，含今天；刷新可重新统计。</p>
              </div>
              <span class="panel-chip">合计 {{ trendTotal }} 次</span>
            </div>
          </template>
          <div v-if="trendTotal === 0" class="empty-state">
            <strong>近 7 天暂无打卡记录</strong>
            <p>游客在景点附近完成打卡后，这里会出现每天的柱状趋势。</p>
          </div>
          <div v-else class="trend-chart" role="img" aria-label="近 7 天打卡次数柱状图">
            <div
              v-for="point in trend"
              :key="point.date"
              class="trend-column"
              :title="`${point.date}：${point.count} 次`"
            >
              <span class="trend-value">{{ point.count }}</span>
              <div class="trend-bar-area">
                <div v-if="point.count > 0" class="trend-bar" :style="{ height: trendHeight(point.count) }"></div>
              </div>
              <span class="trend-label">{{ point.label }}</span>
            </div>
          </div>
        </el-card>

        <el-card class="panel" shadow="never">
          <template #header>
            <div class="panel-head">
              <div>
                <h2>景点打卡 TOP 5</h2>
                <p>按打卡记录数排序，仅展示有打卡记录的景点。</p>
              </div>
              <span class="panel-chip">打卡</span>
            </div>
          </template>
          <div v-if="!topCheckinRows.length" class="empty-state">
            <strong>暂无打卡排行</strong>
            <p>产生打卡后，这里会按景点汇总次数并排序。</p>
          </div>
          <ol v-else class="rank-list">
            <li v-for="(item, index) in topCheckinRows" :key="item.id" class="rank-item">
              <span class="rank-index" :class="{ 'is-top': index === 0 }">{{ index + 1 }}</span>
              <div class="rank-main">
                <div class="rank-title">
                  <strong>{{ item.name }}</strong>
                  <span>{{ item.district }}</span>
                </div>
                <div class="rank-track"><i class="rank-fill" :style="{ width: item.width }"></i></div>
              </div>
              <span class="rank-count">{{ item.count }}</span>
            </li>
          </ol>
        </el-card>
      </div>

      <div class="panel-grid">
        <el-card class="panel" shadow="never">
          <template #header>
            <div class="panel-head">
              <div>
                <h2>景点收藏 TOP 5</h2>
                <p>按当前有效收藏记录数排序，重复收藏只算一次。</p>
              </div>
              <span class="panel-chip">收藏</span>
            </div>
          </template>
          <div v-if="!topFavoriteRows.length" class="empty-state">
            <strong>暂无收藏排行</strong>
            <p>游客收藏景点后，这里会显示被收藏最多的景点。</p>
          </div>
          <ol v-else class="rank-list">
            <li v-for="(item, index) in topFavoriteRows" :key="item.id" class="rank-item">
              <span class="rank-index" :class="{ 'is-top': index === 0 }">{{ index + 1 }}</span>
              <div class="rank-main">
                <div class="rank-title">
                  <strong>{{ item.name }}</strong>
                  <span>{{ item.district }}</span>
                </div>
                <div class="rank-track">
                  <i class="rank-fill rank-fill--favorite" :style="{ width: item.width }"></i>
                </div>
              </div>
              <span class="rank-count">{{ item.count }}</span>
            </li>
          </ol>
        </el-card>

        <el-card class="panel" shadow="never">
          <template #header>
            <div class="panel-head">
              <div>
                <h2>最近打卡</h2>
                <p>按打卡时间倒序展示最近 5 条记录。</p>
              </div>
              <span class="panel-chip">最近</span>
            </div>
          </template>
          <div v-if="!recentRows.length" class="empty-state">
            <strong>暂无打卡记录</strong>
            <p>首条打卡产生后，这里会出现景点、游客与时间。</p>
          </div>
          <ul v-else class="recent-list">
            <li v-for="item in recentRows" :key="item.id" class="recent-item">
              <span class="recent-mark"><el-icon><Clock /></el-icon></span>
              <div class="recent-main">
                <strong>{{ item.spot_name }}</strong>
                <span>{{ item.nickname || '海丝游客' }}</span>
              </div>
              <time class="recent-time">{{ item.checkin_time }}</time>
            </li>
          </ul>
        </el-card>
      </div>

      <p class="dashboard-note">
        统计口径：总览为库内当前总数；AI 异常按 <code>error_msg</code> 非空、差评按 <code>is_bad=1</code>
        统计；近 7 天趋势按服务器本地日期；排行仅列有对应记录的景点；最近打卡按时间倒序取前 5 条。看板接口仅执行
        SELECT，刷新不会修改任何数据。
      </p>
    </template>
  </div>
</template>

<script setup>
import { computed, markRaw, onMounted, ref } from 'vue'
import {
  Calendar,
  ChatDotRound,
  CircleClose,
  Clock,
  Document,
  Location,
  Refresh,
  Star,
  User,
  Warning
} from '@element-plus/icons-vue'
import { fetchAdminDashboard } from '../../api'

const OVERVIEW_KEYS = [
  'user_total',
  'user_active',
  'spot_total',
  'spot_online',
  'guide_total',
  'favorite_total',
  'checkin_total',
  'ai_total',
  'ai_bad',
  'ai_error'
]

// 图标对象只作渲染用，不参与响应式代理。
const ICONS = {
  user: markRaw(User),
  location: markRaw(Location),
  document: markRaw(Document),
  star: markRaw(Star),
  calendar: markRaw(Calendar),
  chat: markRaw(ChatDotRound),
  warning: markRaw(Warning),
  close: markRaw(CircleClose)
}

const loading = ref(false)
const loadError = ref('')
const data = ref({
  overview: Object.fromEntries(OVERVIEW_KEYS.map((key) => [key, 0])),
  checkin_trend: [],
  top_checkin_spots: [],
  top_favorite_spots: [],
  recent_checkins: []
})

const overview = computed(() => data.value.overview)

/**
 * 把一次接口响应整理成页面需要的统一形状；缺字段时按 0 或空数组处理。
 * @param {object} payload GET /api/admin/dashboard 的 data
 */
function normalize(payload) {
  const source = payload && typeof payload === 'object' ? payload : {}
  const incoming = source.overview && typeof source.overview === 'object' ? source.overview : {}
  const normalizedOverview = {}
  for (const key of OVERVIEW_KEYS) {
    const number = Number(incoming[key])
    normalizedOverview[key] = Number.isFinite(number) ? number : 0
  }
  return {
    overview: normalizedOverview,
    checkin_trend: Array.isArray(source.checkin_trend) ? source.checkin_trend : [],
    top_checkin_spots: Array.isArray(source.top_checkin_spots) ? source.top_checkin_spots : [],
    top_favorite_spots: Array.isArray(source.top_favorite_spots) ? source.top_favorite_spots : [],
    recent_checkins: Array.isArray(source.recent_checkins) ? source.recent_checkins : []
  }
}

const kpis = computed(() => {
  const values = overview.value
  return [
    {
      key: 'user_total',
      label: '游客用户',
      value: values.user_total,
      meta: `正常 ${values.user_active} 位 · 停用 ${Math.max(0, values.user_total - values.user_active)} 位`,
      icon: ICONS.user,
      tone: 'primary'
    },
    {
      key: 'spot_total',
      label: '景点',
      value: values.spot_total,
      meta: `已上架 ${values.spot_online} 个`,
      icon: ICONS.location,
      tone: 'secondary'
    },
    {
      key: 'guide_total',
      label: '讲解词',
      value: values.guide_total,
      meta: '内容总量',
      icon: ICONS.document,
      tone: 'slate'
    },
    {
      key: 'favorite_total',
      label: '收藏记录',
      value: values.favorite_total,
      meta: '当前有效收藏',
      icon: ICONS.star,
      tone: 'accent'
    },
    {
      key: 'checkin_total',
      label: '打卡记录',
      value: values.checkin_total,
      meta: '累计有效打卡',
      icon: ICONS.calendar,
      tone: 'gold'
    },
    {
      key: 'ai_total',
      label: 'AI 问答',
      value: values.ai_total,
      meta: '累计落库日志',
      icon: ICONS.chat,
      tone: 'primary'
    },
    {
      key: 'ai_error',
      label: 'AI 异常',
      value: values.ai_error,
      meta: 'error_msg 非空',
      icon: ICONS.warning,
      tone: 'warning'
    },
    {
      key: 'ai_bad',
      label: 'AI 差评',
      value: values.ai_bad,
      meta: '人工确认标记',
      icon: ICONS.close,
      tone: 'danger'
    }
  ]
})

const trend = computed(() =>
  data.value.checkin_trend.map((item) => {
    const dateText = String(item?.date || '')
    return {
      date: dateText,
      label: dateText.slice(5, 10) || dateText,
      count: Number(item?.count) || 0
    }
  })
)

const trendTotal = computed(() => trend.value.reduce((sum, point) => sum + point.count, 0))
const trendMax = computed(() => Math.max(1, ...trend.value.map((point) => point.count)))

function trendHeight(count) {
  if (!count) return '0%'
  return `${Math.max(5, Math.round((count / trendMax.value) * 100))}%`
}

/**
 * 排行行的条形宽度：按本列表最大值归一，只影响展示，不改变计数。
 * @param {Array<{id:number, name:string, district:string, count:number}>} rows
 */
function withRankWidth(rows) {
  const list = Array.isArray(rows) ? rows : []
  const counts = list.map((row) => Number(row?.count) || 0)
  const max = Math.max(1, ...counts)
  return list.map((row, index) => ({
    id: row?.id ?? index,
    name: row?.name || '未命名景点',
    district: row?.district || '',
    count: counts[index],
    width: counts[index] > 0 ? `${Math.max(5, Math.round((counts[index] / max) * 100))}%` : '0%'
  }))
}

const topCheckinRows = computed(() => withRankWidth(data.value.top_checkin_spots))
const topFavoriteRows = computed(() => withRankWidth(data.value.top_favorite_spots))

const recentRows = computed(() =>
  data.value.recent_checkins.map((item, index) => ({
    id: item?.id ?? index,
    spot_name: item?.spot_name || '未知景点',
    nickname: item?.nickname || '',
    checkin_time: item?.checkin_time || ''
  }))
)

async function load() {
  if (loading.value) return
  loading.value = true
  loadError.value = ''
  try {
    data.value = normalize(await fetchAdminDashboard())
  } catch (error) {
    loadError.value = error?.message || '请求失败，请稍后重试'
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.dashboard-page {
  padding: 4px;
}

.page-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 18px;
}

.page-head h1 {
  margin: 0;
  color: var(--color-primary);
  font-family: "Songti SC", "STSong", "SimSun", serif;
  font-size: 28px;
}

.page-head p {
  max-width: 760px;
  margin: 8px 0 0;
  color: var(--color-muted);
  font-size: 13px;
  line-height: 1.7;
}

.page-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 10px;
}

.kpi-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 14px;
}

.kpi-card {
  --tone: var(--color-primary);
  position: relative;
  min-height: 126px;
  padding: 15px 18px 14px 20px;
  overflow: hidden;
  background: var(--color-surface);
  border: 1px solid rgba(229, 224, 213, 0.78);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-card);
}

.kpi-card::before {
  position: absolute;
  top: 0;
  bottom: 0;
  left: 0;
  width: 4px;
  background: var(--tone);
  content: '';
}

.kpi-card--primary {
  --tone: var(--color-primary);
}

.kpi-card--secondary {
  --tone: var(--color-secondary);
}

.kpi-card--slate {
  --tone: #55798b;
}

.kpi-card--accent {
  --tone: var(--color-accent);
}

.kpi-card--gold {
  --tone: #a67c3d;
}

.kpi-card--warning {
  --tone: #d97706;
}

.kpi-card--danger {
  --tone: var(--color-danger);
}

.kpi-card__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.kpi-card__label {
  color: var(--color-muted);
  font-size: 12.5px;
}

.kpi-card__icon {
  color: var(--tone);
  font-size: 20px;
  opacity: 0.9;
}

.kpi-card__value {
  display: block;
  margin-top: 12px;
  color: var(--tone);
  font-size: 30px;
  font-variant-numeric: tabular-nums;
  line-height: 1.1;
}

.kpi-card__meta {
  display: block;
  margin-top: 8px;
  color: var(--color-muted);
  font-size: 12px;
}

.panel-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.08fr) minmax(0, 1fr);
  gap: 16px;
  margin-top: 16px;
}

.panel {
  border: 1px solid rgba(229, 224, 213, 0.78);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-card);
}

.panel :deep(.el-card__header) {
  padding: 15px 20px;
  border-bottom: 1px solid #f0ebe1;
}

.panel :deep(.el-card__body) {
  padding: 18px 20px 20px;
}

.panel-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
}

.panel-head h2 {
  margin: 0;
  color: var(--color-primary);
  font-size: 16px;
  font-weight: 600;
}

.panel-head p {
  margin: 5px 0 0;
  color: var(--color-muted);
  font-size: 12px;
  line-height: 1.5;
}

.panel-chip {
  flex: none;
  padding: 3px 9px;
  color: var(--color-muted);
  font-size: 11.5px;
  background: #f5f0e6;
  border-radius: 999px;
  white-space: nowrap;
}

.trend-chart {
  display: grid;
  grid-template-columns: repeat(7, minmax(0, 1fr));
  gap: 8px;
  padding-top: 4px;
}

.trend-column {
  display: flex;
  flex-direction: column;
  align-items: center;
  min-width: 0;
}

.trend-value {
  height: 20px;
  color: var(--color-muted);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  line-height: 20px;
}

.trend-bar-area {
  display: flex;
  align-items: flex-end;
  justify-content: center;
  width: 100%;
  height: 160px;
  background: repeating-linear-gradient(
    to top,
    transparent 0,
    transparent 39px,
    rgba(229, 224, 213, 0.55) 39px,
    rgba(229, 224, 213, 0.55) 40px
  );
  border-bottom: 1px solid #e7dfd1;
}

.trend-bar {
  width: 62%;
  max-width: 36px;
  min-height: 3px;
  background: linear-gradient(180deg, #3ea99b 0%, #0b3c5d 100%);
  border-radius: 6px 6px 0 0;
  transition: height 0.35s ease;
}

.trend-label {
  margin-top: 7px;
  color: var(--color-muted);
  font-size: 12px;
  white-space: nowrap;
}

.rank-list,
.recent-list {
  display: flex;
  flex-direction: column;
  gap: 14px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.rank-item {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.rank-index {
  display: grid;
  flex: 0 0 26px;
  place-items: center;
  width: 26px;
  height: 26px;
  color: var(--color-muted);
  font-size: 12px;
  font-weight: 700;
  background: #f4efe5;
  border-radius: 50%;
}

.rank-index.is-top {
  color: #fff;
  background: var(--color-primary);
}

.rank-main {
  flex: 1;
  min-width: 0;
}

.rank-title {
  display: flex;
  align-items: baseline;
  gap: 8px;
  min-width: 0;
}

.rank-title strong {
  overflow: hidden;
  color: var(--color-primary);
  font-size: 13px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.rank-title span {
  flex: none;
  color: #98a3ae;
  font-size: 11.5px;
}

.rank-track {
  height: 7px;
  margin-top: 7px;
  overflow: hidden;
  background: #f1ece2;
  border-radius: 999px;
}

.rank-fill {
  display: block;
  height: 100%;
  background: linear-gradient(90deg, #2a9d8f, #0b3c5d);
  border-radius: inherit;
}

.rank-fill--favorite {
  background: linear-gradient(90deg, #f0a58f, #e76f51);
}

.rank-count {
  flex: 0 0 32px;
  color: var(--color-primary);
  font-size: 14px;
  font-variant-numeric: tabular-nums;
  font-weight: 700;
  text-align: right;
}

.recent-item {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.recent-mark {
  display: grid;
  flex: 0 0 30px;
  place-items: center;
  width: 30px;
  height: 30px;
  color: var(--color-primary);
  font-size: 14px;
  background: #e7f2ef;
  border-radius: 50%;
}

.recent-main {
  flex: 1;
  min-width: 0;
}

.recent-main strong {
  display: block;
  overflow: hidden;
  color: var(--color-primary);
  font-size: 13px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.recent-main span {
  display: block;
  margin-top: 3px;
  overflow: hidden;
  color: var(--color-muted);
  font-size: 11.5px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.recent-time {
  flex: none;
  color: #98a3ae;
  font-size: 11px;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.empty-state {
  display: grid;
  min-height: 190px;
  padding: 20px;
  place-content: center;
  justify-items: center;
  text-align: center;
  background: #fbf8f1;
  border: 1px dashed var(--color-border);
  border-radius: var(--radius-sm);
}

.empty-state strong {
  color: var(--color-primary);
  font-size: 14px;
}

.empty-state p {
  max-width: 340px;
  margin: 6px 0 0;
  color: var(--color-muted);
  font-size: 12px;
  line-height: 1.6;
}

.load-error {
  display: grid;
  justify-items: center;
  gap: 8px;
  padding: 42px 24px;
  color: #7a3025;
  text-align: center;
  background: #fff8f7;
  border: 1px solid #f0cbc4;
  border-radius: var(--radius-md);
}

.load-error strong {
  font-size: 16px;
}

.load-error p {
  margin: 0;
  color: #8d5b52;
  font-size: 13px;
}

.dashboard-note {
  margin: 16px 0 0;
  padding: 12px 14px;
  color: var(--color-muted);
  font-size: 12px;
  line-height: 1.7;
  background: #fbf8f1;
  border: 1px dashed var(--color-border);
  border-radius: var(--radius-sm);
}

.dashboard-note code {
  padding: 1px 5px;
  color: var(--color-primary);
  font-size: 11.5px;
  background: #f1ece2;
  border-radius: 4px;
}
</style>
