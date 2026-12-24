<!--
  CheckinsView.vue：管理端 GPS 打卡记录与 CSV 导出。

  职责：按关键词/景点/日期筛选分页列表；导出复用同一套筛选且不分页。
  CSV 的 BOM 与公式前缀转义由服务端完成，前端只负责 blob 保存。
-->
<template>
  <div class="checkins-page">
    <div class="page-head">
      <div>
        <h1>打卡记录</h1>
        <p>距离与半径均由服务端按景点坐标和 CHECKIN_RADIUS_M 重算；导出 CSV 已做防公式注入。</p>
      </div>
      <el-button type="primary" :loading="exporting" @click="handleExport">导出 CSV</el-button>
    </div>

    <el-card shadow="never">
      <el-form :inline="true" class="filter-form" @submit.prevent="onSearch">
        <el-form-item label="关键词">
          <el-input
            v-model="query.keyword"
            placeholder="昵称 / 景点 / 设备号"
            clearable
            style="width: 200px"
            @keyup.enter="onSearch"
          />
        </el-form-item>
        <el-form-item label="景点">
          <el-select
            v-model="query.spot_id"
            placeholder="全部景点"
            clearable
            filterable
            style="width: 190px"
          >
            <el-option
              v-for="spot in spotOptions"
              :key="spot.id"
              :label="spot.name"
              :value="spot.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="日期">
          <el-date-picker
            v-model="dateRange"
            type="daterange"
            range-separator="至"
            start-placeholder="开始日期"
            end-placeholder="结束日期"
            value-format="YYYY-MM-DD"
            style="width: 248px"
          />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="onSearch">查询</el-button>
          <el-button @click="onReset">重置</el-button>
        </el-form-item>
      </el-form>

      <el-table v-loading="loading" :data="rows" border stripe style="width: 100%">
        <el-table-column prop="id" label="打卡 ID" width="84" />
        <el-table-column label="游客" min-width="120">
          <template #default="{ row }">
            <span>{{ row.nickname }}</span>
            <span class="muted"> #{{ row.user_id }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="spot_name" label="景点" min-width="120" show-overflow-tooltip />
        <el-table-column prop="device_id" label="设备标识" width="164">
          <template #default="{ row }">
            <code class="dev-code">{{ row.device_id }}</code>
          </template>
        </el-table-column>
        <el-table-column label="打卡坐标" width="150">
          <template #default="{ row }">{{ coord(row.lat) }}, {{ coord(row.lng) }}</template>
        </el-table-column>
        <el-table-column label="距离 / 半径(米)" width="140">
          <template #default="{ row }">
            <span class="distance">{{ row.distance_m }}</span>
            <span class="muted"> / {{ row.radius_m }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="checkin_time" label="打卡时间" width="176" />
      </el-table>

      <el-pagination
        v-model:current-page="query.page"
        v-model:page-size="query.page_size"
        class="pagination"
        :total="total"
        layout="total, sizes, prev, pager, next"
        :page-sizes="[10, 20, 50]"
        @current-change="load"
        @size-change="onSizeChange"
      />
    </el-card>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import {
  exportAdminCheckins,
  fetchAdminCheckins,
  fetchAdminSpots
} from '../../api'
import { downloadResponse } from '../../utils/request'

const loading = ref(false)
const exporting = ref(false)
const rows = ref([])
const total = ref(0)
const spotOptions = ref([])
const dateRange = ref([])
// 每次列表请求的递增序号：只有最新一次请求可以写表格、总数与加载态。
let loadSeq = 0
// 已生效的筛选快照：列表、分页与导出共用，未点击“查询”的表单草稿不生效。
const appliedFilters = ref({})

const query = reactive({
  page: 1,
  page_size: 10,
  keyword: '',
  spot_id: ''
})

function coord(value) {
  return Number(value).toFixed(4)
}

function readCurrentFilters() {
  const params = {}
  if (query.keyword.trim()) params.keyword = query.keyword.trim()
  if (query.spot_id !== '' && query.spot_id !== null && query.spot_id !== undefined) {
    params.spot_id = query.spot_id
  }
  if (Array.isArray(dateRange.value) && dateRange.value.length === 2) {
    if (dateRange.value[0]) params.start_date = dateRange.value[0]
    if (dateRange.value[1]) params.end_date = dateRange.value[1]
  }
  return params
}

function buildParams() {
  return { ...appliedFilters.value, page: query.page, page_size: query.page_size }
}

async function load() {
  const seq = ++loadSeq
  loading.value = true
  try {
    const res = await fetchAdminCheckins(buildParams())
    if (seq !== loadSeq) return
    rows.value = res.list || []
    total.value = res.total || 0
  } catch {
    // request.js 已统一提示
  } finally {
    if (seq === loadSeq) loading.value = false
  }
}

async function loadSpots() {
  try {
    const res = await fetchAdminSpots({ page: 1, page_size: 100 })
    spotOptions.value = res.list || []
  } catch {
    // 下拉数据失败不阻断列表
  }
}

function onSearch() {
  query.page = 1
  appliedFilters.value = readCurrentFilters()
  load()
}

function onReset() {
  query.page = 1
  query.keyword = ''
  query.spot_id = ''
  dateRange.value = []
  appliedFilters.value = {}
  load()
}

function onSizeChange() {
  query.page = 1
  load()
}

async function handleExport() {
  if (exporting.value) return
  exporting.value = true
  try {
    const response = await exportAdminCheckins({ ...appliedFilters.value })
    const filename = downloadResponse(response, 'checkins.csv')
    ElMessage.success(`已导出 ${filename}`)
  } catch {
    // request.js 已从 Blob 错误体还原 400/401 提示
  } finally {
    exporting.value = false
  }
}

onMounted(() => {
  loadSpots()
  load()
})
</script>

<style scoped>
.checkins-page {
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
  margin: 8px 0 0;
  color: var(--color-muted);
  font-size: 13px;
}

.filter-form :deep(.el-form-item) {
  margin-bottom: 12px;
}

.pagination {
  margin-top: 16px;
  justify-content: flex-end;
}

.dev-code {
  color: #4b5563;
  font-family: Consolas, "Courier New", monospace;
  font-size: 12px;
}

.muted {
  color: #9aa5b1;
  font-size: 12px;
}

.distance {
  color: #2a9d8f;
  font-weight: 700;
}
</style>
