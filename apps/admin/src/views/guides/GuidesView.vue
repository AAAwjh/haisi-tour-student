<!--
  GuidesView.vue：讲解词管理（按景点/关键词搜索、分页、新增/编辑/删除）。

  职责：管理 guide_text 的内容与排序；景点下拉复用管理端景点列表（含下架景点）。
  扩展：若以后给讲解词增加图片/音频字段，需要同时改后端 _guide_payload 与这里的表单。
-->
<template>
  <div class="guides-page">
    <div class="page-head">
      <div>
        <h1>讲解词管理</h1>
        <p>每个景点可维护多条讲解词；用户端详情页会按 sort_order、id 顺序展示。</p>
      </div>
      <el-button type="primary" @click="openCreate">新增讲解词</el-button>
    </div>

    <el-card shadow="never">
      <el-form :inline="true" class="filter-form" @submit.prevent="onSearch">
        <el-form-item label="关键词">
          <el-input v-model="query.keyword" placeholder="标题 / 内容" clearable @keyup.enter="onSearch" />
        </el-form-item>
        <el-form-item label="景点">
          <el-select
            v-model="query.spot_id"
            placeholder="全部景点"
            clearable
            filterable
            style="width: 210px"
            @change="onSpotFilterChange"
          >
            <el-option
              v-for="spot in spotOptions"
              :key="spot.id"
              :label="`${spot.name}（${spot.district}）`"
              :value="spot.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="onSearch">查询</el-button>
          <el-button @click="onReset">重置</el-button>
        </el-form-item>
      </el-form>

      <el-table v-loading="loading" :data="rows" border stripe style="width: 100%">
        <el-table-column prop="title" label="标题" min-width="150" show-overflow-tooltip />
        <el-table-column prop="spot_name" label="所属景点" width="130" show-overflow-tooltip />
        <el-table-column prop="source" label="来源" width="160" show-overflow-tooltip />
        <el-table-column prop="content" label="内容" min-width="220" show-overflow-tooltip />
        <el-table-column prop="sort_order" label="排序" width="76" />
        <el-table-column label="操作" width="132" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="openEdit(row)">编辑</el-button>
            <el-button link type="danger" @click="remove(row)">删除</el-button>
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

    <el-dialog
      v-model="dialogVisible"
      :title="editingId ? '编辑讲解词' : '新增讲解词'"
      width="720px"
      :close-on-click-modal="false"
      @closed="resetForm"
    >
      <el-form ref="formRef" :model="form" :rules="rules" label-width="82px">
        <el-form-item label="所属景点" prop="spot_id">
          <el-select v-model="form.spot_id" filterable placeholder="请选择景点" style="width: 100%">
            <el-option
              v-for="spot in spotOptions"
              :key="spot.id"
              :label="`${spot.name}（${spot.district}）`"
              :value="spot.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="标题" prop="title">
          <el-input v-model="form.title" maxlength="150" show-word-limit />
        </el-form-item>
        <el-row :gutter="16">
          <el-col :span="16">
            <el-form-item label="来源" prop="source">
              <el-input v-model="form.source" maxlength="255" placeholder="如：景区官网公开资料 / UNESCO世界遗产中心" />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="排序" prop="sort_order">
              <el-input-number v-model="form.sort_order" :min="-9999" :max="9999" controls-position="right" style="width: 100%" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item label="内容" prop="content">
          <el-input v-model="form.content" type="textarea" :rows="6" maxlength="100000" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submit">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { nextTick, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  createGuide,
  deleteGuide,
  fetchAdminGuides,
  fetchAdminSpots,
  updateGuide
} from '../../api'

const loading = ref(false)
const saving = ref(false)
const rows = ref([])
const total = ref(0)
const spotOptions = ref([])
const dialogVisible = ref(false)
const editingId = ref(null)
const formRef = ref(null)
// 每次列表请求的递增序号：只有最新一次请求可以写表格、总数与加载态。
let loadSeq = 0

const query = reactive({
  page: 1,
  page_size: 10,
  keyword: '',
  spot_id: ''
})

function emptyForm() {
  return { spot_id: null, title: '', content: '', source: '', sort_order: 0 }
}

const form = reactive(emptyForm())

const rules = {
  spot_id: [{ required: true, message: '请选择所属景点', trigger: 'change' }],
  title: [{ required: true, message: '请输入标题', trigger: 'blur' }],
  source: [{ required: true, message: '请输入来源', trigger: 'blur' }],
  content: [{ required: true, message: '请输入讲解词内容', trigger: 'blur' }]
}

function buildParams() {
  const params = { page: query.page, page_size: query.page_size }
  if (query.keyword.trim()) params.keyword = query.keyword.trim()
  if (query.spot_id !== '' && query.spot_id !== null && query.spot_id !== undefined) {
    params.spot_id = query.spot_id
  }
  return params
}

async function load() {
  const seq = ++loadSeq
  loading.value = true
  try {
    const res = await fetchAdminGuides(buildParams())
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
    // 下拉数据失败不阻断列表；request.js 已提示
  }
}

function onSearch() {
  query.page = 1
  load()
}

function onSpotFilterChange() {
  query.page = 1
  load()
}

function onReset() {
  query.page = 1
  query.keyword = ''
  query.spot_id = ''
  load()
}

function onSizeChange() {
  query.page = 1
  load()
}

function openCreate() {
  editingId.value = null
  Object.assign(form, emptyForm())
  dialogVisible.value = true
  nextTick(() => formRef.value?.clearValidate())
}

function openEdit(row) {
  editingId.value = row.id
  Object.assign(form, {
    spot_id: row.spot_id,
    title: row.title,
    content: row.content,
    source: row.source,
    sort_order: row.sort_order
  })
  dialogVisible.value = true
  nextTick(() => formRef.value?.clearValidate())
}

function resetForm() {
  editingId.value = null
  Object.assign(form, emptyForm())
  formRef.value?.clearValidate()
}

async function submit() {
  if (saving.value) return
  try {
    await formRef.value.validate()
  } catch {
    return
  }
  saving.value = true
  const payload = { ...form }
  try {
    if (editingId.value) {
      await updateGuide(editingId.value, payload)
      ElMessage.success('讲解词已更新')
    } else {
      await createGuide(payload)
      ElMessage.success('讲解词已新增')
    }
    dialogVisible.value = false
    await load()
  } catch {
    // request.js 已处理 400/404 等错误
  } finally {
    saving.value = false
  }
}

async function remove(row) {
  try {
    await ElMessageBox.confirm(`确定删除讲解词「${row.title}」吗？`, '删除讲解词', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消'
    })
  } catch {
    return
  }
  try {
    await deleteGuide(row.id)
    ElMessage.success('讲解词已删除')
    if (rows.value.length === 1 && query.page > 1) query.page -= 1
    await load()
  } catch {
    // request.js 已提示
  }
}

onMounted(async () => {
  await Promise.all([loadSpots(), load()])
})
</script>

<style scoped>
.guides-page {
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
</style>
