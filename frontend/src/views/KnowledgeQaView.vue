<template>
  <div style="display: grid; grid-template-columns: 320px 1fr; gap: 12px">
    <el-card>
      <template #header>
        <div style="display: flex; justify-content: space-between; align-items: center">
          <span>知识库会话</span>
          <el-button type="primary" text @click="createDialogVisible = true">新建</el-button>
        </div>
      </template>

      <el-scrollbar max-height="640px">
        <div
          v-for="item in sessions"
          :key="item.id"
          style="padding: 10px; border: 1px solid #e5e7eb; border-radius: 8px; margin-bottom: 8px; cursor: pointer"
          :style="item.id === currentSessionId ? 'border-color:#409eff;background:#ecf5ff' : ''"
          @click="switchSession(item.id)"
        >
          <div style="font-weight: 600; margin-bottom: 6px">{{ item.title }}</div>
          <div style="font-size: 12px; color: #6b7280">{{ item.scope_mode }} | {{ item.selected_model }}</div>
          <div style="display: flex; justify-content: space-between; align-items: center; margin-top: 4px">
            <div style="font-size: 12px; color: #9ca3af">文件 {{ item.total_files }} | {{ item.status }}</div>
            <el-button text type="danger" @click.stop="removeSession(item.id)">删除</el-button>
          </div>
        </div>
      </el-scrollbar>
    </el-card>

    <el-card>
      <template #header>
        <div style="display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap">
          <div>
            <div style="font-weight: 600">文件问答与分析</div>
            <div style="font-size: 12px; color: #6b7280">支持 Excel/Word/PDF/CSV/TXT，单文件与多文件会话</div>
          </div>
          <div style="display: flex; gap: 8px; align-items: center; flex-wrap: wrap">
            <el-upload
              v-if="currentSessionId"
              multiple
              :show-file-list="false"
              :auto-upload="false"
              :on-change="onFileChange"
            >
              <el-button>上传文件</el-button>
            </el-upload>
            <el-button v-if="currentSessionId" @click="handleExport('excel')">导出Excel</el-button>
            <el-button v-if="currentSessionId" @click="handleExport('word')">导出Word</el-button>
            <el-button v-if="currentSessionId" @click="profitDialogVisible = true">利润配置</el-button>
            <el-button v-if="currentSessionId" type="warning" @click="handleStop">停止</el-button>
            <el-button v-if="currentSessionId" type="success" @click="handleRetry">重试</el-button>
          </div>
        </div>
      </template>

      <el-empty v-if="!currentSessionId" description="请先新建会话" />

      <template v-else>
        <el-alert type="info" :closable="false" style="margin-bottom: 8px">
          当前会话：{{ currentSession?.title }}
          <span style="margin-left: 8px; color: #6b7280">（{{ currentSession?.scope_mode }}）</span>
        </el-alert>

        <el-table :data="files" border size="small" max-height="160" style="margin-bottom: 10px">
          <el-table-column prop="filename" label="文件名" min-width="220" />
          <el-table-column prop="file_type" label="类型" width="90" />
          <el-table-column prop="file_size" label="大小" width="100">
            <template #default="{ row }">{{ (row.file_size / 1024).toFixed(1) }} KB</template>
          </el-table-column>
          <el-table-column prop="status" label="状态" width="100" />
        </el-table>

        <div style="border: 1px solid #e5e7eb; border-radius: 8px; height: 350px; overflow: auto; padding: 12px; margin-bottom: 10px">
          <div v-for="msg in messages" :key="msg.id" style="margin-bottom: 12px">
            <div style="font-size: 12px; color: #9ca3af; margin-bottom: 4px">{{ msg.role === 'user' ? '你' : 'AI' }}</div>
            <div style="white-space: pre-wrap; line-height: 1.6">{{ msg.content }}</div>
            <div v-if="msg.role === 'assistant' && msg.citations?.length" style="margin-top: 6px">
              <el-tag v-for="(c, idx) in msg.citations" :key="idx" size="small" style="margin-right: 6px; margin-bottom: 6px">
                {{ c.file_name }}#{{ c.chunk_index }}
              </el-tag>
            </div>
            <div v-if="msg.role === 'assistant' && msg.trace_payload" style="margin-top: 6px">
              <el-button size="small" @click="openTrace(msg.trace_payload)">查看计算过程</el-button>
            </div>
          </div>
        </div>

        <div style="display: flex; gap: 8px">
          <div style="width: 100%">
            <el-select v-model="analysisMode" style="width: 240px; margin-bottom: 8px">
              <el-option label="通用问答" value="general" />
              <el-option label="选品与竞品洞察" value="product_insight" />
              <el-option label="销售与广告分析" value="sales_ads" />
              <el-option label="利润核算" value="profit" />
              <el-option label="合规筛查" value="compliance" />
            </el-select>
            <el-input
              v-model="question"
              type="textarea"
              :rows="3"
              placeholder="请输入问题，例如：请基于已上传文件计算该SKU利润并给出依据"
            />
          </div>
          <el-button type="primary" :loading="asking" style="height: 74px" @click="submitQuestion">发送</el-button>
        </div>
      </template>
    </el-card>

    <el-dialog v-model="createDialogVisible" title="新建知识库会话" width="560px">
      <el-form :model="createForm" label-width="120px">
        <el-form-item label="会话名称">
          <el-input v-model="createForm.title" placeholder="可留空，系统会自动生成" />
        </el-form-item>
        <el-form-item label="分析范围">
          <el-radio-group v-model="createForm.scope_mode">
            <el-radio-button label="files_only">仅文件</el-radio-button>
            <el-radio-button label="hybrid">文件 + 系统数据</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="模型">
          <el-select v-model="createForm.selected_model" style="width: 100%">
            <el-option v-for="m in models" :key="m" :label="m" :value="m" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="createDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="creating" @click="submitCreate">创建</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="profitDialogVisible" title="利润分析配置" width="760px">
      <el-form label-width="140px">
        <el-form-item label="字段映射(售价)">
          <el-input v-model="profitConfig.field_mapping.sale_price" placeholder="如: price/sale_price" />
        </el-form-item>
        <el-form-item label="字段映射(采购成本)">
          <el-input v-model="profitConfig.field_mapping.purchase_cost" placeholder="如: cost/purchase_cost" />
        </el-form-item>
        <el-form-item label="默认广告费">
          <el-input-number v-model="profitConfig.terms.ads_cost" :min="0" :step="0.5" />
        </el-form-item>
        <el-form-item label="默认平台佣金">
          <el-input-number v-model="profitConfig.terms.platform_commission" :min="0" :step="0.5" />
        </el-form-item>
        <el-form-item label="上传配置文件">
          <el-upload :show-file-list="false" :auto-upload="false" :on-change="onProfitConfigFileChange">
            <el-button>上传JSON/CSV配置</el-button>
          </el-upload>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="profitDialogVisible = false">取消</el-button>
        <el-button type="primary" @click="saveProfitConfigManual">保存配置</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="traceDialogVisible" title="计算过程" width="900px">
      <el-alert type="info" :closable="false" style="margin-bottom: 10px">以下内容为本次结果对应的可追溯过程</el-alert>
      <pre style="max-height: 500px; overflow: auto; background: #f9fafb; padding: 10px; border-radius: 6px">{{ traceText }}</pre>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { ElMessageBox } from 'element-plus'

import {
  askRag,
  createRagSession,
  deleteRagSession,
  exportRagReport,
  getProfitConfig,
  listRagFiles,
  listRagMessages,
  listRagModels,
  listRagSessions,
  retryRagSession,
  saveProfitConfig,
  stopRagSession,
  uploadProfitConfig,
  uploadRagFiles,
  type RagFile,
  type RagMessage,
  type RagSession,
} from '../api/rag'

const sessions = ref<RagSession[]>([])
const files = ref<RagFile[]>([])
const messages = ref<RagMessage[]>([])
const models = ref<string[]>([])
const currentSessionId = ref<number | null>(null)

const question = ref('')
const analysisMode = ref<'general' | 'product_insight' | 'sales_ads' | 'profit' | 'compliance'>('general')
const asking = ref(false)
const creating = ref(false)
const createDialogVisible = ref(false)
const profitDialogVisible = ref(false)
const traceDialogVisible = ref(false)
const traceText = ref('')

const profitConfig = reactive({
  field_mapping: {
    sale_price: 'price',
    purchase_cost: 'cost',
  },
  terms: {
    ads_cost: 0,
    platform_commission: 0,
  },
})

const createForm = reactive({
  title: '',
  scope_mode: 'files_only' as 'files_only' | 'hybrid',
  selected_model: '',
})

const currentSession = computed(() => sessions.value.find((item) => item.id === currentSessionId.value) || null)

async function loadModels() {
  const { data } = await listRagModels()
  models.value = data.models
  if (!createForm.selected_model) createForm.selected_model = data.selected_model
}

async function loadSessions() {
  const { data } = await listRagSessions()
  sessions.value = data
  if (!currentSessionId.value && data.length) {
    await switchSession(data[0].id)
  }
}

async function switchSession(sessionId: number) {
  currentSessionId.value = sessionId
  const [{ data: f }, { data: m }] = await Promise.all([listRagFiles(sessionId), listRagMessages(sessionId)])
  files.value = f
  messages.value = m
  try {
    const { data } = await getProfitConfig(sessionId)
    profitConfig.field_mapping = { ...profitConfig.field_mapping, ...(data.config.field_mapping || {}) }
    profitConfig.terms = { ...profitConfig.terms, ...(data.config.terms || {}) }
  } catch {
    // 非阻断
  }
}

async function submitCreate() {
  if (!createForm.selected_model) {
    ElMessage.warning('请选择模型')
    return
  }
  creating.value = true
  try {
    const { data } = await createRagSession({
      title: createForm.title || undefined,
      scope_mode: createForm.scope_mode,
      selected_model: createForm.selected_model,
    })
    createDialogVisible.value = false
    createForm.title = ''
    await loadSessions()
    await switchSession(data.id)
    ElMessage.success('会话创建成功')
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '创建会话失败')
  } finally {
    creating.value = false
  }
}

async function removeSession(sessionId: number) {
  try {
    await ElMessageBox.confirm('删除后该会话及其文件问答记录将不可恢复，是否继续？', '提示', { type: 'warning' })
    await deleteRagSession(sessionId)
    if (currentSessionId.value === sessionId) {
      currentSessionId.value = null
      files.value = []
      messages.value = []
    }
    ElMessage.success('会话已删除')
    await loadSessions()
  } catch (error: any) {
    if (error !== 'cancel') {
      ElMessage.error(error?.response?.data?.detail || '删除失败')
    }
  }
}

async function onFileChange(uploadFile: any, uploadFiles: any[]) {
  if (!currentSessionId.value) return
  const validFiles = uploadFiles.map((item) => item.raw).filter(Boolean)
  if (!validFiles.length) return

  try {
    await uploadRagFiles(currentSessionId.value, validFiles)
    ElMessage.success('文件上传并入库完成')
    await switchSession(currentSessionId.value)
    await loadSessions()
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '文件处理失败')
  }
}

async function submitQuestion() {
  if (!currentSessionId.value) {
    ElMessage.warning('请先新建会话')
    return
  }
  if (!question.value.trim()) {
    ElMessage.warning('请输入问题')
    return
  }
  asking.value = true
  try {
    await askRag(currentSessionId.value, { question: question.value.trim(), analysis_mode: analysisMode.value })
    question.value = ''
    await switchSession(currentSessionId.value)
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '问答失败')
  } finally {
    asking.value = false
  }
}

async function handleExport(format: 'excel' | 'word') {
  if (!currentSessionId.value) return
  try {
    const { data } = await exportRagReport(currentSessionId.value, format)
    window.open(data.file_url, '_blank')
    ElMessage.success(`已生成${format.toUpperCase()}报告`)
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '导出失败')
  }
}

async function handleStop() {
  if (!currentSessionId.value) return
  await stopRagSession(currentSessionId.value)
  ElMessage.success('会话已停止')
  await loadSessions()
}

async function handleRetry() {
  if (!currentSessionId.value) return
  await retryRagSession(currentSessionId.value)
  ElMessage.success('会话已恢复')
  await loadSessions()
}

async function saveProfitConfigManual() {
  if (!currentSessionId.value) return
  try {
    await saveProfitConfig(currentSessionId.value, {
      field_mapping: profitConfig.field_mapping,
      terms: profitConfig.terms,
    })
    ElMessage.success('利润配置已保存')
    profitDialogVisible.value = false
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '保存利润配置失败')
  }
}

async function onProfitConfigFileChange(uploadFile: any) {
  if (!currentSessionId.value) return
  const file = uploadFile.raw as File
  if (!file) return
  try {
    const { data } = await uploadProfitConfig(currentSessionId.value, file)
    profitConfig.field_mapping = { ...profitConfig.field_mapping, ...(data.config.field_mapping || {}) }
    profitConfig.terms = { ...profitConfig.terms, ...(data.config.terms || {}) }
    ElMessage.success('已上传并应用利润配置')
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '上传配置失败')
  }
}

function openTrace(payload: Record<string, any>) {
  traceText.value = JSON.stringify(payload, null, 2)
  traceDialogVisible.value = true
}

Promise.all([loadModels(), loadSessions()])
</script>
