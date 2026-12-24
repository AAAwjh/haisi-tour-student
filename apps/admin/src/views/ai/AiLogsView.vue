<!--
  AiLogsView.vue：管理端 AI 问答日志。

  职责：按关键词/景点/差评筛选分页列表；查看完整问答、模型与错误摘要；切换差评标记。
  说明：设备号由后端脱敏后返回；列表和详情都不显示 AI 密钥或原始上游响应。
-->
<template>
  <div class="ai-logs-page">
    <div class="page-head">
      <div>
        <h1>AI 问答记录</h1>
        <p>每次 /api/ai/chat 的提问、回答、模型与脱敏错误都会落库；可把答非所问或越界回答标为差评。</p>
      </div>
      <el-tag type="info" effect="plain">当前共 {{ total }} 条</el-tag>
    </div>

    <el-card shadow="never">
      <el-form :inline="true" class="filter-form" @submit.prevent="onSearch">
        <el-form-item label="关键词">
          <el-input
            v-model="query.keyword"
            placeholder="问题 / 回答"
            clearable
            style="width: 210px"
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
        <el-form-item label="差评">
          <el-select v-model="query.is_bad" placeholder="全部" clearable style="width: 126px">
            <el-option label="正常" :value="0" />
            <el-option label="已标差评" :value="1" />
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="onSearch">查询</el-button>
          <el-button @click="onReset">重置</el-button>
        </el-form-item>
      </el-form>

      <el-table v-loading="loading" :data="rows" border stripe style="width: 100%">
        <el-table-column prop="id" label="ID" width="68" />
        <el-table-column label="用户" min-width="168">
          <template #default="{ row }">
            <div class="user-line">
              <span>{{ row.nickname || '未命名游客' }}</span>
              <span class="muted">#{{ row.user_id }}</span>
            </div>
            <code class="dev-code">{{ row.device_id }}</code>
          </template>
        </el-table-column>
        <el-table-column label="景点" width="130" show-overflow-tooltip>
          <template #default="{ row }">{{ row.spot_name || '通用问答' }}</template>
        </el-table-column>
        <el-table-column prop="question" label="问题" min-width="200" show-overflow-tooltip />
        <el-table-column label="生成状态" width="100">
          <template #default="{ row }">
            <el-tag v-if="row.error_msg" type="warning" size="small">有错误</el-tag>
            <el-tag v-else type="success" size="small">正常</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="差评" width="92">
          <template #default="{ row }">
            <el-switch
              :model-value="row.is_bad"
              :loading="busyId === row.id"
              :disabled="busyId !== null && busyId !== row.id"
              @change="(value) => onBadChange(row, value)"
            />
          </template>
        </el-table-column>
        <el-table-column prop="create_time" label="时间" width="170" />
        <el-table-column label="操作" width="84" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="openDetail(row)">详情</el-button>
          </template>
        </el-table-column>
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

    <el-dialog v-model="detailVisible" title="问答详情" width="760px" @closed="onDetailClosed">
      <div v-if="detail" class="detail-body">
        <div class="meta-grid">
          <div>
            <span class="meta-label">用户</span>
            <span>{{ detail.nickname || '未命名游客' }} #{{ detail.user_id }}</span>
          </div>
          <div>
            <span class="meta-label">设备</span>
            <code class="dev-code">{{ detail.device_id }}</code>
          </div>
          <div>
            <span class="meta-label">景点</span>
            <span>{{ detail.spot_name || '通用问答' }}</span>
          </div>
          <div>
            <span class="meta-label">时间</span>
            <span>{{ detail.create_time }}</span>
          </div>
          <div>
            <span class="meta-label">模型</span>
            <span>{{ detail.provider }} / {{ detail.model }}</span>
          </div>
          <div>
            <span class="meta-label">会话</span>
            <code class="conv-id">{{ detail.conversation_id }}</code>
          </div>
        </div>

        <div class="detail-block">
          <h3>问题</h3>
          <p class="pre-text">{{ detail.question }}</p>
        </div>
        <div class="detail-block">
          <h3>回答</h3>
          <p v-if="detail.answer" class="pre-text">{{ detail.answer }}</p>
          <p v-else class="empty-text">（没有生成内容）</p>
        </div>
        <el-alert
          v-if="detail.error_msg"
          :title="`错误摘要：${detail.error_msg}`"
          type="warning"
          :closable="false"
          show-icon
        />
        <div class="detail-footer">
          <span class="detail-status">当前状态：{{ detail.is_bad ? '已标差评' : '正常' }}</span>
          <el-switch
            :model-value="detail.is_bad"
            :loading="busyId === detail.id"
            active-text="差评"
            inactive-text="正常"
            @change="(value) => onBadChange(detail, value)"
          />
        </div>
      </div>
      <template #footer>
        <el-button @click="detailVisible = false">关闭</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import {
  fetchAdminAiLogDetail,
  fetchAdminAiLogs,
  fetchAdminSpots,
  markAiLogBad
} from '../../api'

const loading = ref(false)
const rows = ref([])
const total = ref(0)
const spotOptions = ref([])
const busyId = ref(null)
const detailVisible = ref(false)
const detail = ref(null)
// 列表与详情各有独立序号：过期响应不得覆盖最新筛选结果或最新打开的详情。
let loadSeq = 0
let detailSeq = 0

const query = reactive({
  page: 1,
  page_size: 10,
  keyword: '',
  spot_id: '',
  is_bad: ''
})

function buildParams() {
  const params = { page: query.page, page_size: query.page_size }
  if (query.keyword.trim()) params.keyword = query.keyword.trim()
  if (query.spot_id !== '' && query.spot_id !== null && query.spot_id !== undefined) {
    params.spot_id = query.spot_id
  }
  if (query.is_bad === 0 || query.is_bad === 1) params.is_bad = query.is_bad
  return params
}

async function load() {
  const seq = ++loadSeq
  loading.value = true
  try {
    const res = await fetchAdminAiLogs(buildParams())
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
    // 景点下拉失败不阻断日志列表
  }
}

function onSearch() {
  query.page = 1
  load()
}

function onReset() {
  query.page = 1
  query.keyword = ''
  query.spot_id = ''
  query.is_bad = ''
  load()
}

function onSizeChange() {
  query.page = 1
  load()
}

async function openDetail(row) {
  const seq = ++detailSeq
  try {
    const res = await fetchAdminAiLogDetail(row.id)
    if (seq !== detailSeq) return
    detail.value = res
    detailVisible.value = true
  } catch {
    // request.js 已统一提示
  }
}

function onDetailClosed() {
  // 关闭后让仍在途的详情请求失效，避免迟到响应重新打开旧详情。
  detailSeq += 1
  detail.value = null
}

async function onBadChange(row, value) {
  if (!row || busyId.value !== null) return
  busyId.value = row.id
  try {
    await markAiLogBad(row.id, Boolean(value))
    const next = Boolean(value)
    row.is_bad = next
    const listRow = rows.value.find((item) => item.id === row.id)
    if (listRow) listRow.is_bad = next
    if (detail.value && detail.value.id === row.id) detail.value.is_bad = next
    ElMessage.success(next ? '已标为差评' : '已取消差评')
  } catch {
    // request.js 已统一提示；开关保持原值
  } finally {
    busyId.value = null
  }
}

onMounted(() => {
  loadSpots()
  load()
})
</script>

<style scoped>
.ai-logs-page {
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

.filter-form :deep(.el-form-item) {
  margin-bottom: 12px;
}

.pagination {
  justify-content: flex-end;
  margin-top: 16px;
}

.user-line {
  display: flex;
  align-items: center;
  gap: 6px;
}

.muted {
  color: #9aa5b1;
  font-size: 12px;
}

.dev-code {
  color: #4b5563;
  font-family: Consolas, "Courier New", monospace;
  font-size: 12px;
}

.detail-body {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.meta-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px 18px;
  padding: 12px 14px;
  border-radius: 10px;
  background: #f8f6f0;
  color: #334155;
  font-size: 13px;
}

.meta-label {
  display: inline-block;
  width: 42px;
  color: #8a95a3;
  font-size: 12px;
}

.conv-id {
  color: #4b5563;
  font-family: Consolas, "Courier New", monospace;
  font-size: 12px;
  word-break: break-all;
}

.detail-block h3 {
  margin: 0 0 6px;
  color: var(--color-primary);
  font-size: 14px;
}

.pre-text {
  margin: 0;
  padding: 12px 14px;
  border-radius: 10px;
  background: #ffffff;
  color: #334155;
  font-size: 13px;
  line-height: 1.8;
  white-space: pre-wrap;
  word-break: break-word;
  border: 1px solid #ece7dc;
}

.empty-text {
  margin: 0;
  color: #98a3ae;
  font-size: 13px;
}

.detail-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-top: 4px;
}

.detail-status {
  color: #52606d;
  font-size: 13px;
}
</style>
