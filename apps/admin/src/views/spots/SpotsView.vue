<!--
  SpotsView.vue：景点管理（搜索/分页/新增/编辑/删除/上下架/排序/封面上传）。

  职责：只做管理端表格与表单交互；所有请求走 api/index.js。
  扩展：需要新的景点字段时，同时改后端 payload 校验、这里表单与表格列。
-->
<template>
  <div class="spots-page">
    <div class="page-head">
      <div>
        <h1>景点管理</h1>
        <p>维护全国景点、封面、推荐与首页轮播；上下架与排序会立即影响用户端。</p>
      </div>
      <el-button type="primary" @click="openCreate">新增景点</el-button>
    </div>

    <el-card shadow="never">
      <el-form :inline="true" class="filter-form" @submit.prevent="onSearch">
        <el-form-item label="关键词">
          <el-input v-model="query.keyword" placeholder="名称 / 简介 / 地址 / 省市" clearable @keyup.enter="onSearch" />
        </el-form-item>
        <el-form-item label="省份">
          <el-input v-model="query.province" placeholder="如 福建省" clearable @keyup.enter="onSearch" />
        </el-form-item>
        <el-form-item label="城市">
          <el-input v-model="query.city" placeholder="如 泉州市" clearable @keyup.enter="onSearch" />
        </el-form-item>
        <el-form-item label="区域">
          <el-input v-model="query.district" placeholder="如 鲤城区" clearable @keyup.enter="onSearch" />
        </el-form-item>
        <el-form-item label="类型">
          <el-input v-model="query.category" placeholder="如 桥梁" clearable @keyup.enter="onSearch" />
        </el-form-item>
        <el-form-item label="状态">
          <el-select v-model="query.status" placeholder="全部" clearable style="width: 110px">
            <el-option label="上架" :value="1" />
            <el-option label="下架" :value="0" />
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="onSearch">查询</el-button>
          <el-button @click="onReset">重置</el-button>
        </el-form-item>
      </el-form>

      <el-table v-loading="loading" :data="rows" border stripe style="width: 100%">
        <el-table-column label="封面" width="92">
          <template #default="{ row }">
            <el-image v-if="row.image" :src="row.image" fit="cover" class="cover-thumb" />
            <span v-else class="muted">—</span>
          </template>
        </el-table-column>
        <el-table-column prop="name" label="名称" min-width="140" show-overflow-tooltip />
        <el-table-column prop="category" label="类型" width="86" />
        <el-table-column label="省份 / 城市" min-width="150" show-overflow-tooltip>
          <template #default="{ row }">{{ [row.province, row.city].filter(Boolean).join(' / ') || '—' }}</template>
        </el-table-column>
        <el-table-column prop="district" label="区域" width="96" />
        <el-table-column label="推荐" width="72">
          <template #default="{ row }">{{ row.is_recommend ? '是' : '否' }}</template>
        </el-table-column>
        <el-table-column label="轮播" width="72">
          <template #default="{ row }">{{ row.is_banner ? '是' : '否' }}</template>
        </el-table-column>
        <el-table-column label="排序" width="128">
          <template #default="{ row }">
            <el-input-number
              :model-value="row.sort_order"
              :min="-9999"
              :max="9999"
              size="small"
              controls-position="right"
              style="width: 100%"
              @change="(value) => handleSortChange(row, value)"
            />
          </template>
        </el-table-column>
        <el-table-column label="状态" width="86">
          <template #default="{ row }">
            <el-switch
              :model-value="row.status === 1"
              @change="(value) => handleStatusChange(row, value)"
            />
          </template>
        </el-table-column>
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
      :title="editingId ? '编辑景点' : '新增景点'"
      width="860px"
      :close-on-click-modal="false"
      @closed="resetForm"
    >
      <el-form ref="formRef" :model="form" :rules="rules" label-width="92px">
        <el-row :gutter="16">
          <el-col :span="12">
            <el-form-item label="名称" prop="name">
              <el-input v-model="form.name" maxlength="100" show-word-limit />
            </el-form-item>
          </el-col>
          <el-col :span="4">
            <el-form-item label="类型" prop="category">
              <el-input v-model="form.category" maxlength="32" />
            </el-form-item>
          </el-col>
          <el-col :span="4">
            <el-form-item label="省份" prop="province">
              <el-input v-model="form.province" maxlength="32" />
            </el-form-item>
          </el-col>
          <el-col :span="4">
            <el-form-item label="城市" prop="city">
              <el-input v-model="form.city" maxlength="32" />
            </el-form-item>
          </el-col>
        </el-row>

        <el-row :gutter="16">
          <el-col :span="8">
            <el-form-item label="区域" prop="district">
              <el-input v-model="form.district" maxlength="32" placeholder="区/县，如 西湖区" />
            </el-form-item>
          </el-col>
          <el-col :span="16">
            <el-form-item label="标签" prop="tags">
              <el-input v-model="form.tags" maxlength="255" placeholder="多个标签用英文逗号分隔，如 世界文化遗产,山岳,云海" />
            </el-form-item>
          </el-col>
        </el-row>

        <el-row :gutter="16">
          <el-col :span="8">
            <el-form-item label="经度" prop="lng">
              <el-input-number v-model="form.lng" :min="-180" :max="180" :step="0.001" :precision="6" controls-position="right" style="width: 100%" />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="纬度" prop="lat">
              <el-input-number v-model="form.lat" :min="-90" :max="90" :step="0.001" :precision="6" controls-position="right" style="width: 100%" />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="排序" prop="sort_order">
              <el-input-number v-model="form.sort_order" :min="-9999" :max="9999" controls-position="right" style="width: 100%" />
            </el-form-item>
          </el-col>
        </el-row>

        <el-row :gutter="16">
          <el-col :span="8">
            <el-form-item label="是否推荐">
              <el-switch v-model="form.is_recommend" :active-value="1" :inactive-value="0" />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="首页轮播">
              <el-switch v-model="form.is_banner" :active-value="1" :inactive-value="0" />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="是否上架">
              <el-switch v-model="form.status" :active-value="1" :inactive-value="0" />
            </el-form-item>
          </el-col>
        </el-row>

        <el-form-item label="封面图">
          <div class="image-field">
            <el-input v-model="form.image" placeholder="/static/covers/xxx.svg 或 /uploads/..." maxlength="255" clearable />
            <el-upload
              :show-file-list="false"
              :before-upload="beforeUpload"
              :http-request="handleUpload"
              accept=".jpg,.jpeg,.png,.webp"
            >
              <el-button type="primary" plain>上传图片</el-button>
            </el-upload>
          </div>
          <el-image v-if="form.image" :src="form.image" fit="cover" class="image-preview" />
        </el-form-item>

        <el-row :gutter="16">
          <el-col :span="12">
            <el-form-item label="地址" prop="address">
              <el-input v-model="form.address" maxlength="255" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="开放时间" prop="open_time">
              <el-input v-model="form.open_time" maxlength="120" />
            </el-form-item>
          </el-col>
        </el-row>

        <el-form-item label="门票" prop="ticket">
          <el-input v-model="form.ticket" maxlength="120" />
        </el-form-item>
        <el-form-item label="简介" prop="summary">
          <el-input v-model="form.summary" type="textarea" :rows="2" maxlength="500" show-word-limit />
        </el-form-item>
        <el-form-item label="详细介绍" prop="description">
          <el-input v-model="form.description" type="textarea" :rows="4" maxlength="20000" />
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
  changeSpotSort,
  changeSpotStatus,
  createSpot,
  deleteSpot,
  fetchAdminSpots,
  updateSpot,
  uploadImage
} from '../../api'

const loading = ref(false)
const saving = ref(false)
const rows = ref([])
const total = ref(0)
const dialogVisible = ref(false)
const editingId = ref(null)
const formRef = ref(null)
// 每次列表请求的递增序号：只有最新一次请求可以写表格、总数与加载态。
let loadSeq = 0

const query = reactive({
  page: 1,
  page_size: 10,
  keyword: '',
  province: '',
  city: '',
  district: '',
  category: '',
  status: ''
})

function emptyForm() {
  return {
    name: '',
    category: '',
    province: '',
    city: '',
    district: '',
    lng: null,
    lat: null,
    address: '',
    open_time: '',
    ticket: '',
    image: '',
    summary: '',
    description: '',
    tags: '',
    status: 1,
    is_recommend: 0,
    is_banner: 0,
    sort_order: 0
  }
}

const form = reactive(emptyForm())

const rules = {
  name: [{ required: true, message: '请输入景点名称', trigger: 'blur' }],
  category: [{ required: true, message: '请输入类型', trigger: 'blur' }],
  province: [{ required: true, message: '请输入省份', trigger: 'blur' }],
  city: [{ required: true, message: '请输入城市', trigger: 'blur' }],
  district: [{ required: true, message: '请输入区域', trigger: 'blur' }],
  lng: [{ required: true, message: '请输入经度', trigger: 'change' }],
  lat: [{ required: true, message: '请输入纬度', trigger: 'change' }],
  summary: [{ required: true, message: '请输入简介', trigger: 'blur' }]
}

function buildParams() {
  const params = { page: query.page, page_size: query.page_size }
  if (query.keyword.trim()) params.keyword = query.keyword.trim()
  if (query.province.trim()) params.province = query.province.trim()
  if (query.city.trim()) params.city = query.city.trim()
  if (query.district.trim()) params.district = query.district.trim()
  if (query.category.trim()) params.category = query.category.trim()
  if (query.status === 0 || query.status === 1) params.status = query.status
  return params
}

async function load() {
  const seq = ++loadSeq
  loading.value = true
  try {
    const res = await fetchAdminSpots(buildParams())
    if (seq !== loadSeq) return
    rows.value = res.list || []
    total.value = res.total || 0
  } catch {
    // request.js 已统一提示；保留当前页数据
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
  query.province = ''
  query.city = ''
  query.district = ''
  query.category = ''
  query.status = ''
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
    name: row.name,
    category: row.category,
    province: row.province || '',
    city: row.city || '',
    district: row.district,
    lng: row.lng,
    lat: row.lat,
    address: row.address,
    open_time: row.open_time,
    ticket: row.ticket,
    image: row.image,
    summary: row.summary,
    description: row.description,
    tags: row.tags || '',
    status: row.status,
    is_recommend: row.is_recommend ? 1 : 0,
    is_banner: row.is_banner ? 1 : 0,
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
      await updateSpot(editingId.value, payload)
      ElMessage.success('景点已更新')
    } else {
      await createSpot(payload)
      ElMessage.success('景点已新增')
    }
    dialogVisible.value = false
    await load()
  } catch {
    // request.js 已处理错误提示（400/409 等）
  } finally {
    saving.value = false
  }
}

async function remove(row) {
  try {
    await ElMessageBox.confirm(`确定删除「${row.name}」吗？`, '删除景点', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消'
    })
  } catch {
    return
  }
  try {
    await deleteSpot(row.id)
    ElMessage.success('景点已删除')
    if (rows.value.length === 1 && query.page > 1) query.page -= 1
    await load()
  } catch {
    // 409 等错误由 request.js 展示，关联计数在 err.data
  }
}

async function handleStatusChange(row, value) {
  const status = value ? 1 : 0
  try {
    await changeSpotStatus(row.id, status)
    row.status = status
    ElMessage.success(status === 1 ? '景点已上架' : '景点已下架')
  } catch {
    await load()
  }
}

async function handleSortChange(row, value) {
  if (value === null || value === undefined) {
    await load()
    return
  }
  try {
    await changeSpotSort(row.id, value)
    row.sort_order = value
    ElMessage.success('排序已更新')
    await load()
  } catch {
    await load()
  }
}

function beforeUpload(file) {
  const allowed = ['image/jpeg', 'image/png', 'image/webp']
  if (!allowed.includes(file.type)) {
    ElMessage.error('仅支持 JPG / PNG / WEBP 图片')
    return false
  }
  if (file.size > 5 * 1024 * 1024) {
    ElMessage.error('图片不能超过 5MB')
    return false
  }
  return true
}

async function handleUpload(options) {
  // 不捕获异常：失败时让 Promise reject，el-upload 才会调用 onError。
  // request.js 已统一提示 413/415/500 等错误。
  const res = await uploadImage(options.file)
  form.image = res.url
  ElMessage.success('封面已上传')
  return res
}

onMounted(load)
</script>

<style scoped>
.spots-page {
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

.cover-thumb {
  width: 64px;
  height: 44px;
  border-radius: 6px;
  background: #f2f4f7;
}

.muted {
  color: #b0b7c0;
}

.image-field {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
}

.image-field .el-input {
  flex: 1;
}

.image-preview {
  width: 180px;
  height: 110px;
  margin-top: 10px;
  border: 1px solid var(--color-border);
  border-radius: 8px;
  background: #f2f4f7;
}
</style>
