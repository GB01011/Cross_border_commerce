<template>
  <div>
    <el-card>
    <template #header>
      <div style="display: flex; justify-content: space-between; align-items: center">
        <span>私密产品与多媒体资产库</span>
        <div style="display: flex; gap: 12px">
          <el-button @click="openImportDialog">批量导入商品</el-button>
          <el-button type="primary" @click="openCreateDialog">新增商品</el-button>
        </div>
      </div>
    </template>

    <div style="display: flex; gap: 12px; margin-bottom: 16px; flex-wrap: wrap">
      <el-input v-model="filters.search" placeholder="按 SKU 或标题搜索" style="max-width: 300px" clearable />
      <el-radio-group v-model="filters.status">
        <el-radio-button label="all">全部</el-radio-button>
        <el-radio-button label="active">在售</el-radio-button>
        <el-radio-button label="inactive">已下架/停售</el-radio-button>
      </el-radio-group>
      <el-button type="primary" @click="loadData(1)">查询</el-button>
    </div>

    <el-table :data="tableData" v-loading="loading" border>
      <el-table-column label="主图" width="90">
        <template #default="{ row }">
          <el-image
            v-if="row.main_image_url"
            :src="row.main_image_url"
            :preview-src-list="row.image_urls?.length ? row.image_urls : [row.main_image_url]"
            :preview-teleported="true"
            style="width: 48px; height: 48px; border-radius: 6px"
            fit="cover"
          />
          <span v-else>-</span>
        </template>
      </el-table-column>
      <el-table-column prop="sku_code" label="SKU" min-width="130" />
      <el-table-column prop="title_zh" label="标题" min-width="240" />
      <el-table-column label="价格" width="120">
        <template #default="{ row }">{{ row.currency }} {{ Number(row.price).toFixed(2) }}</template>
      </el-table-column>
      <el-table-column prop="stock" label="库存" width="100" />
      <el-table-column label="状态" width="120">
        <template #default="{ row }">
          <el-tag :type="row.status === 'active' ? 'success' : row.status === 'inactive' ? 'info' : 'warning'">
            {{ statusText(row.status) }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="220" fixed="right">
        <template #default="{ row }">
          <el-button text type="primary" @click="openEditDialog(row)">编辑</el-button>
          <el-button text type="danger" @click="removeItem(row.id)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <div style="display: flex; justify-content: flex-end; margin-top: 16px">
      <el-pagination
        background
        layout="prev, pager, next, total"
        :total="pagination.total"
        :page-size="pagination.size"
        :current-page="pagination.page"
        @current-change="loadData"
      />
    </div>
    </el-card>

    <el-dialog v-model="formDialogVisible" :title="isEdit ? '编辑商品' : '新增商品'" width="680px">
    <el-form :model="form" label-width="110px">
      <el-row :gutter="12">
        <el-col :span="12">
          <el-form-item label="SKU" required>
            <el-input v-model="form.sku_code" placeholder="公司提供的SKU" />
          </el-form-item>
        </el-col>
        <el-col :span="12">
          <el-form-item label="中文标题" required>
            <el-input v-model="form.title_zh" />
          </el-form-item>
        </el-col>
      </el-row>
      <el-row :gutter="12">
        <el-col :span="12">
          <el-form-item label="英文标题">
            <el-input v-model="form.title_en" />
          </el-form-item>
        </el-col>
        <el-col :span="12">
          <el-form-item label="状态">
            <el-select v-model="form.status" style="width: 100%">
              <el-option label="草稿" value="draft" />
              <el-option label="在售" value="active" />
              <el-option label="已下架/停售" value="inactive" />
            </el-select>
          </el-form-item>
        </el-col>
      </el-row>
      <el-row :gutter="12">
        <el-col :span="8">
          <el-form-item label="价格">
            <el-input-number v-model="form.price" :min="0" :precision="2" :step="0.1" style="width: 100%" />
          </el-form-item>
        </el-col>
        <el-col :span="8">
          <el-form-item label="币种">
            <el-select v-model="form.currency" style="width: 100%">
              <el-option label="人民币 CNY" value="CNY" />
              <el-option label="美元 USD" value="USD" />
            </el-select>
          </el-form-item>
        </el-col>
        <el-col :span="8">
          <el-form-item label="库存">
            <el-input-number v-model="form.stock" :min="0" :step="1" style="width: 100%" />
          </el-form-item>
        </el-col>
      </el-row>

      <el-form-item label="主图上传">
        <el-upload :show-file-list="false" :http-request="handleImageUpload" accept=".jpg,.jpeg,.png,.webp">
          <el-button>上传主图</el-button>
        </el-upload>
        <el-image
          v-if="form.main_image_url"
          :src="form.main_image_url"
          :preview-src-list="form.image_urls?.length ? form.image_urls : [form.main_image_url]"
          :preview-teleported="true"
          style="width: 60px; height: 60px; margin-left: 12px"
          fit="cover"
        />
      </el-form-item>

      <el-form-item label="描述">
        <el-input v-model="form.description" type="textarea" :rows="3" />
      </el-form-item>
    </el-form>

    <template #footer>
      <el-button @click="formDialogVisible = false">取消</el-button>
      <el-button type="primary" :loading="saving" @click="submitForm">保存</el-button>
    </template>
    </el-dialog>

    <el-dialog v-model="importDialogVisible" title="批量导入商品" width="760px">
    <el-alert type="info" show-icon :closable="false" style="margin-bottom: 12px">
      支持 csv/xlsx/xls/json，字段可使用 sku_code、title_zh、price、currency、stock、status 等。
    </el-alert>
    <el-upload :show-file-list="true" :auto-upload="false" :limit="1" accept=".csv,.xlsx,.xls,.json,.txt" :on-change="onImportFileChange">
      <el-button>选择导入文件</el-button>
    </el-upload>

    <div v-if="importPreview.headers.length" style="margin-top: 14px">
      <div style="display: flex; gap: 12px; align-items: center; margin-bottom: 12px; flex-wrap: wrap">
        <el-select v-model="selectedTemplateId" placeholder="选择已保存映射模板" clearable style="width: 280px" @change="applySelectedTemplate">
          <el-option v-for="tpl in importTemplates" :key="tpl.id" :label="tpl.name" :value="tpl.id" />
        </el-select>
        <el-input v-model="templateName" placeholder="输入模板名称后保存当前映射" style="width: 260px" clearable />
        <el-button @click="saveCurrentTemplate" :disabled="!templateName.trim()">保存映射模板</el-button>
      </div>

      <el-divider content-position="left">字段映射</el-divider>
      <el-row :gutter="12">
        <el-col v-for="field in requiredImportFields" :key="field" :span="8" style="margin-bottom: 10px">
          <el-select v-model="importMapping[field]" style="width: 100%" :placeholder="`映射到 ${field}`" clearable>
            <el-option v-for="header in importPreview.headers" :key="header" :label="header" :value="header" />
          </el-select>
        </el-col>
      </el-row>

      <el-divider content-position="left">预览前 5 行</el-divider>
      <el-table :data="importPreview.sample_rows.slice(0, 5)" border size="small" max-height="220">
        <el-table-column v-for="header in importPreview.headers" :key="header" :prop="header" :label="header" min-width="120" />
      </el-table>
    </div>

    <template #footer>
      <a v-if="lastFailedFileUrl" :href="lastFailedFileUrl" target="_blank" style="margin-right: 12px">下载失败行文件</a>
      <el-button @click="importDialogVisible = false">取消</el-button>
      <el-button type="primary" :disabled="!importFile" :loading="importing" @click="submitImport">确认导入</el-button>
    </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { reactive, ref } from 'vue'
import { ElMessage, ElMessageBox, type UploadRequestOptions } from 'element-plus'

import {
  createProduct,
  commitImportProducts,
  deleteProduct,
  getProducts,
  listImportTemplates,
  previewImportProducts,
  saveImportTemplate,
  type ImportTemplateItem,
  type ImportPreviewResponse,
  type ProductItem,
  type ProductPayload,
  type ProductStatus,
  uploadProductImage,
  updateProduct,
} from '../api/products'

const loading = ref(false)
const saving = ref(false)
const importing = ref(false)
const tableData = ref<ProductItem[]>([])

const filters = reactive({
  search: '',
  status: 'all' as 'all' | 'active' | 'inactive',
})

const pagination = reactive({
  page: 1,
  size: 20,
  total: 0,
})

const formDialogVisible = ref(false)
const isEdit = ref(false)
const editingId = ref<number | null>(null)
const form = reactive<ProductPayload>({
  sku_code: '',
  title_zh: '',
  title_en: '',
  price: 0,
  currency: 'CNY',
  stock: 0,
  status: 'draft',
  main_image_url: '',
  image_urls: [],
  description: '',
})

const importDialogVisible = ref(false)
const importFile = ref<File | null>(null)
const importPreview = reactive<ImportPreviewResponse>({
  headers: [],
  sample_rows: [],
  suggested_mapping: {},
})
const requiredImportFields = ['sku_code', 'title_zh', 'price', 'currency', 'stock', 'status']
const importTemplates = ref<ImportTemplateItem[]>([])
const selectedTemplateId = ref<number | null>(null)
const templateName = ref('')
const lastFailedFileUrl = ref('')
const importMapping = reactive<Record<string, string>>({
  sku_code: '',
  title_zh: '',
  price: '',
  currency: '',
  stock: '',
  status: '',
  title_en: '',
  main_image_url: '',
  description: '',
})

function statusText(status: ProductStatus) {
  if (status === 'active') return '在售'
  if (status === 'inactive') return '已下架/停售'
  return '草稿'
}

function resetForm() {
  form.sku_code = ''
  form.title_zh = ''
  form.title_en = ''
  form.price = 0
  form.currency = 'CNY'
  form.stock = 0
  form.status = 'draft'
  form.main_image_url = ''
  form.image_urls = []
  form.description = ''
}

function openCreateDialog() {
  isEdit.value = false
  editingId.value = null
  resetForm()
  formDialogVisible.value = true
}

function openEditDialog(row: ProductItem) {
  isEdit.value = true
  editingId.value = row.id
  form.sku_code = row.sku_code
  form.title_zh = row.title_zh
  form.title_en = row.title_en || ''
  form.price = Number(row.price)
  form.currency = row.currency
  form.stock = row.stock
  form.status = row.status
  form.main_image_url = row.main_image_url || ''
  form.image_urls = row.image_urls || []
  form.description = row.description || ''
  formDialogVisible.value = true
}

async function handleImageUpload(options: UploadRequestOptions) {
  const file = options.file as File
  try {
    const { data } = await uploadProductImage(file)
    form.main_image_url = data.file_url
    form.image_urls = [data.file_url]
    ElMessage.success('图片上传成功')
    options.onSuccess?.(data as any)
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '图片上传失败')
    options.onError?.(error)
  }
}

async function submitForm() {
  if (!form.sku_code || !form.title_zh) {
    ElMessage.warning('SKU 与中文标题为必填')
    return
  }
  saving.value = true
  try {
    const payload: ProductPayload = {
      ...form,
      price: Number(form.price),
      stock: Number(form.stock),
    }

    if (isEdit.value && editingId.value) {
      await updateProduct(editingId.value, payload)
      ElMessage.success('更新成功')
    } else {
      await createProduct(payload)
      ElMessage.success('创建成功')
    }
    formDialogVisible.value = false
    await loadData(pagination.page)
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '保存失败')
  } finally {
    saving.value = false
  }
}

async function removeItem(id: number) {
  try {
    await ElMessageBox.confirm('删除后将进入软删除状态，是否继续？', '提示', { type: 'warning' })
    await deleteProduct(id)
    ElMessage.success('已删除')
    await loadData(pagination.page)
  } catch (error: any) {
    if (error !== 'cancel') {
      ElMessage.error(error?.response?.data?.detail || '删除失败')
    }
  }
}

function openImportDialog() {
  importFile.value = null
  lastFailedFileUrl.value = ''
  selectedTemplateId.value = null
  templateName.value = ''
  importPreview.headers = []
  importPreview.sample_rows = []
  importPreview.suggested_mapping = {}
  Object.keys(importMapping).forEach((key) => {
    importMapping[key] = ''
  })
  loadImportTemplates()
  importDialogVisible.value = true
}

async function loadImportTemplates() {
  try {
    const { data } = await listImportTemplates()
    importTemplates.value = data
  } catch {
    // 保持导入流程可用，模板加载失败不阻断。
    importTemplates.value = []
  }
}

function applySelectedTemplate() {
  if (!selectedTemplateId.value) return
  const target = importTemplates.value.find((item) => item.id === selectedTemplateId.value)
  if (!target) return
  Object.keys(importMapping).forEach((key) => {
    importMapping[key] = target.mapping[key] || ''
  })
  ElMessage.success(`已应用模板：${target.name}`)
}

async function saveCurrentTemplate() {
  const name = templateName.value.trim()
  if (!name) {
    ElMessage.warning('请输入模板名称')
    return
  }
  const payload: Record<string, string> = {}
  Object.keys(importMapping).forEach((key) => {
    if (importMapping[key]) payload[key] = importMapping[key]
  })
  if (!Object.keys(payload).length) {
    ElMessage.warning('请先完成至少一个字段映射')
    return
  }
  try {
    await saveImportTemplate({ name, mapping: payload })
    ElMessage.success('映射模板已保存')
    templateName.value = ''
    await loadImportTemplates()
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '保存模板失败')
  }
}

async function onImportFileChange(uploadFile: any) {
  importFile.value = uploadFile.raw || null
  if (!importFile.value) return
  try {
    const { data } = await previewImportProducts(importFile.value)
    importPreview.headers = data.headers
    importPreview.sample_rows = data.sample_rows
    importPreview.suggested_mapping = data.suggested_mapping
    Object.keys(importMapping).forEach((key) => {
      importMapping[key] = data.suggested_mapping[key] || ''
    })
    ElMessage.success('导入预览已生成，请确认映射')
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '预览失败')
  }
}

async function submitImport() {
  if (!importFile.value) {
    ElMessage.warning('请先选择文件')
    return
  }

  importing.value = true
  try {
    for (const key of ['sku_code', 'title_zh', 'price', 'currency', 'stock']) {
      if (!importMapping[key]) {
        ElMessage.warning(`请先完成必填映射: ${key}`)
        importing.value = false
        return
      }
    }

    const payload: Record<string, string> = {}
    Object.keys(importMapping).forEach((key) => {
      if (importMapping[key]) payload[key] = importMapping[key]
    })

    const { data } = await commitImportProducts(importFile.value, payload)
    ElMessage.success(`导入完成，成功 ${data.created_count} 条`)
    lastFailedFileUrl.value = data.failed_file_url || ''
    if (data.failed_rows?.length) {
      ElMessage.warning(`有 ${data.failed_rows.length} 条导入失败，请检查字段格式`)
      console.warn(data.failed_rows)
    }
    importDialogVisible.value = false
    await loadData(1)
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '导入失败')
  } finally {
    importing.value = false
  }
}

async function loadData(page = pagination.page) {
  loading.value = true
  try {
    pagination.page = page
    const { data } = await getProducts({
      page: pagination.page,
      size: pagination.size,
      search: filters.search || undefined,
      status: filters.status,
    })
    tableData.value = data.items
    pagination.total = data.total
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '加载失败')
  } finally {
    loading.value = false
  }
}

loadData(1)
</script>
