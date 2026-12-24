<!--
  UsersView.vue：管理端游客用户列表（设备身份来源于 X-Device-Id）。

  职责：按昵称/设备号与启停状态筛选；停用后该设备写接口 403、读接口仍 200。
  device_id 由后端脱敏后再展示，前端不保存、不回显完整设备号。
-->
<template>
  <div class="users-page">
    <div class="page-head">
      <div>
        <h1>用户管理</h1>
        <p>游客通过本机设备标识识别；停用后仍可浏览，但修改资料、收藏与打卡会被拒绝。</p>
      </div>
    </div>

    <el-card shadow="never">
      <el-form :inline="true" class="filter-form" @submit.prevent="onSearch">
        <el-form-item label="关键词">
          <el-input
            v-model="query.keyword"
            placeholder="昵称 / 设备号"
            clearable
            style="width: 220px"
            @keyup.enter="onSearch"
          />
        </el-form-item>
        <el-form-item label="状态">
          <el-select v-model="query.status" placeholder="全部" clearable style="width: 110px">
            <el-option label="启用" :value="1" />
            <el-option label="停用" :value="0" />
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="onSearch">查询</el-button>
          <el-button @click="onReset">重置</el-button>
        </el-form-item>
      </el-form>

      <el-table v-loading="loading" :data="rows" border stripe style="width: 100%">
        <el-table-column prop="id" label="ID" width="76" />
        <el-table-column label="游客" min-width="180">
          <template #default="{ row }">
            <div class="user-cell">
              <span class="mini-avatar">{{ (row.nickname || '游').slice(0, 1) }}</span>
              <span>{{ row.nickname }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column prop="device_id" label="设备标识" min-width="170">
          <template #default="{ row }">
            <code class="dev-code">{{ row.device_id }}</code>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-switch
              :model-value="row.status === 1"
              :loading="busyId === row.id"
              :disabled="busyId !== null && busyId !== row.id"
              @change="(value) => handleStatusChange(row, value)"
            />
          </template>
        </el-table-column>
        <el-table-column prop="create_time" label="首次访问" width="176" />
        <el-table-column prop="last_active_time" label="最近活跃" width="176" />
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
import { changeUserStatus, fetchAdminUsers } from '../../api'

const loading = ref(false)
const rows = ref([])
const total = ref(0)
const busyId = ref(null)
// 每次列表请求的递增序号：只有最新一次请求可以写表格、总数与加载态。
let loadSeq = 0

const query = reactive({
  page: 1,
  page_size: 10,
  keyword: '',
  status: ''
})

function buildParams() {
  const params = { page: query.page, page_size: query.page_size }
  if (query.keyword.trim()) params.keyword = query.keyword.trim()
  if (query.status === 0 || query.status === 1) params.status = query.status
  return params
}

async function load() {
  const seq = ++loadSeq
  loading.value = true
  try {
    const res = await fetchAdminUsers(buildParams())
    if (seq !== loadSeq) return
    rows.value = res.list || []
    total.value = res.total || 0
  } catch {
    // request.js 已统一提示；保留当前列表
  } finally {
    if (seq === loadSeq) loading.value = false
  }
}

function onSearch() {
  query.page = 1
  load()
}

function onReset() {
  query.page = 1
  query.keyword = ''
  query.status = ''
  load()
}

function onSizeChange() {
  query.page = 1
  load()
}

async function handleStatusChange(row, value) {
  const status = value ? 1 : 0
  busyId.value = row.id
  try {
    await changeUserStatus(row.id, status)
    row.status = status
    ElMessage.success(status === 1 ? '用户已启用' : '用户已停用（仅可读）')
  } catch {
    await load()
  } finally {
    busyId.value = null
  }
}

onMounted(load)
</script>

<style scoped>
.users-page {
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

.user-cell {
  display: flex;
  align-items: center;
  gap: 8px;
}

.mini-avatar {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  width: 28px;
  height: 28px;
  border-radius: 50%;
  background: #e8f2f0;
  color: #0b3c5d;
  font-size: 12px;
  font-weight: 700;
}

.dev-code {
  color: #4b5563;
  font-family: Consolas, "Courier New", monospace;
  font-size: 12px;
}
</style>
