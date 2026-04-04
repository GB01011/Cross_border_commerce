<template>
  <el-card>
    <template #header>
      <div style="display: flex; justify-content: space-between; align-items: center">
        <span>Agent 工作流（抓取→分析→生成→入库→展示）</span>
        <div style="display: flex; gap: 8px">
          <el-button @click="loadTasks">刷新任务</el-button>
          <el-tag type="success">异步 + WS</el-tag>
        </div>
      </div>
    </template>

    <el-form label-width="120px">
      <el-row :gutter="12">
        <el-col :span="8">
          <el-form-item label="竞品任务">
            <el-select v-model="form.competitorTaskId" filterable style="width: 100%" placeholder="选择竞品任务">
              <el-option
                v-for="item in competitorTasks"
                :key="item.id"
                :label="`#${item.id} ${item.name}`"
                :value="item.id"
              />
            </el-select>
          </el-form-item>
        </el-col>
        <el-col :span="8">
          <el-form-item label="目标商品">
            <el-select v-model="form.productId" filterable style="width: 100%" placeholder="选择SKU">
              <el-option
                v-for="item in products"
                :key="item.id"
                :label="`${item.sku_code} | ${item.title_zh}`"
                :value="item.id"
              />
            </el-select>
          </el-form-item>
        </el-col>
        <el-col :span="8">
          <el-form-item label="模型">
            <el-select v-model="form.modelName" style="width: 100%">
              <el-option v-for="m in models" :key="m" :label="m" :value="m" />
            </el-select>
          </el-form-item>
        </el-col>
      </el-row>

      <el-form-item label="分析问题">
        <el-input
          v-model="form.question"
          placeholder="可选，留空将使用默认分析提示"
          type="textarea"
          :rows="3"
        />
      </el-form-item>

      <el-form-item label="报告标题">
        <el-input v-model="form.reportTitle" placeholder="可选，默认自动生成" />
      </el-form-item>

      <el-form-item label="报告分类">
        <el-select v-model="form.reportCategory" style="width: 240px">
          <el-option label="product_insight" value="product_insight" />
          <el-option label="sales_ads" value="sales_ads" />
          <el-option label="profit" value="profit" />
          <el-option label="compliance" value="compliance" />
        </el-select>
      </el-form-item>

      <el-form-item>
        <el-button type="primary" :loading="creating" @click="createTask">创建异步任务</el-button>
      </el-form-item>
    </el-form>

    <el-divider content-position="left">任务列表</el-divider>
    <el-table :data="tasks" border max-height="280" @row-click="selectTask">
      <el-table-column prop="id" label="任务ID" width="90" />
      <el-table-column prop="status" label="状态" width="100" />
      <el-table-column prop="progress" label="进度" width="100" />
      <el-table-column prop="competitor_task_id" label="竞品任务" width="120" />
      <el-table-column prop="product_id" label="商品ID" width="100" />
      <el-table-column prop="created_at" label="创建时间" min-width="180" />
    </el-table>

    <el-divider content-position="left">任务详情</el-divider>
    <el-empty v-if="!currentTask" description="选择任务查看进度与结果" />

    <div v-if="currentTask">
      <el-alert :type="currentTask.status === 'failed' ? 'error' : 'info'" :closable="false" show-icon style="margin-bottom: 10px">
        任务 #{{ currentTask.id }} 状态：{{ currentTask.status }}，进度：{{ currentTask.progress }}%
      </el-alert>

      <el-progress :percentage="currentTask.progress || 0" :status="currentTask.status === 'failed' ? 'exception' : undefined" />

      <el-descriptions v-if="currentTask.result_payload" :column="2" border style="margin-top: 12px">
        <el-descriptions-item label="报告ID">{{ currentTask.result_payload.report_id ?? '-' }}</el-descriptions-item>
        <el-descriptions-item label="RAG会话ID">{{ currentTask.result_payload.rag_session_id ?? '-' }}</el-descriptions-item>
        <el-descriptions-item label="回填字段">
          {{ (currentTask.result_payload.product_updated_fields || []).join(', ') || '-' }}
        </el-descriptions-item>
        <el-descriptions-item label="降级告警">
          {{ (currentTask.result_payload.warnings || []).length }} 条
        </el-descriptions-item>
      </el-descriptions>

      <el-alert
        v-if="currentTask.result_payload?.warnings?.length"
        type="warning"
        :closable="false"
        style="margin-top: 10px"
        :title="`warnings: ${currentTask.result_payload.warnings.join(' | ')}`"
      />

      <el-timeline style="margin-top: 16px">
        <el-timeline-item v-for="(log, idx) in (currentTask.stage_logs || [])" :key="idx" :timestamp="log.ts">
          [{{ log.stage }}] {{ log.message }}
        </el-timeline-item>
      </el-timeline>
    </div>
  </el-card>
</template>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'

import {
  createAgentWorkflowTask,
  getAgentWorkflowTask,
  listAgentWorkflowTasks,
  type AgentWorkflowTask,
} from '../api/agent_workflow'
import {
  listAIModels,
} from '../api/ai'
import { listCompetitorTasks, type CompetitorTaskItem } from '../api/competitors'
import { getProducts, type ProductItem } from '../api/products'

const creating = ref(false)
const models = ref<string[]>([])
const products = ref<ProductItem[]>([])
const competitorTasks = ref<CompetitorTaskItem[]>([])
const tasks = ref<AgentWorkflowTask[]>([])
const currentTask = ref<AgentWorkflowTask | null>(null)

const form = reactive({
  competitorTaskId: 0,
  productId: 0,
  modelName: '',
  question: '',
  reportTitle: '',
  reportCategory: 'product_insight',
})

let ws: WebSocket | null = null
let pollingTimer: number | null = null

async function loadBaseData() {
  const [productResp, competitorResp] = await Promise.all([
    getProducts({ page: 1, size: 100, status: 'all' }),
    listCompetitorTasks(),
  ])
  products.value = productResp.data.items
  competitorTasks.value = competitorResp.data.items

  if (products.value.length && !form.productId) {
    form.productId = products.value[0].id
  }
  if (competitorTasks.value.length && !form.competitorTaskId) {
    form.competitorTaskId = competitorTasks.value[0].id
  }
}

async function loadTasks() {
  const { data } = await listAgentWorkflowTasks()
  tasks.value = data
}

async function loadModels() {
  const { data } = await listAIModels()
  models.value = data.models
  if (!form.modelName) {
    form.modelName = data.selected_model
  }
}

function validateForm() {
  if (!form.competitorTaskId) {
    ElMessage.warning('请先选择竞品任务')
    return false
  }
  if (!form.productId) {
    ElMessage.warning('请先选择目标商品')
    return false
  }
  if (!form.modelName) {
    ElMessage.warning('请先选择模型')
    return false
  }
  return true
}

async function createTask() {
  if (!validateForm()) return
  creating.value = true
  try {
    const { data } = await createAgentWorkflowTask({
      competitor_task_id: form.competitorTaskId,
      product_id: form.productId,
      model_name: form.modelName,
      question: form.question || undefined,
      report_title: form.reportTitle || undefined,
      report_category: form.reportCategory,
    })
    await loadTasks()
    selectTask(data)
    ElMessage.success(`任务 #${data.id} 已创建`)
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '创建任务失败')
  } finally {
    creating.value = false
  }
}

function stopRealtime() {
  if (ws) {
    ws.close()
    ws = null
  }
  if (pollingTimer) {
    window.clearInterval(pollingTimer)
    pollingTimer = null
  }
}

function selectTask(row: AgentWorkflowTask) {
  currentTask.value = row
  startRealtime(row.id)
}

function startRealtime(taskId: number) {
  stopRealtime()
  const token = localStorage.getItem('cb_token')
  if (!token) return

  const url = `ws://127.0.0.1:8000/api/v1/agent-workflow/ws/tasks/${taskId}?token=${encodeURIComponent(token)}`
  ws = new WebSocket(url)
  ws.onmessage = (event) => {
    const data = JSON.parse(event.data)
    if (data.type === 'update' && currentTask.value?.id === taskId) {
      currentTask.value = {
        ...currentTask.value,
        status: data.status,
        progress: data.progress,
        stage_logs: data.logs,
        result_payload: data.result,
        error_message: data.error,
      }
    }
  }
  ws.onclose = () => {
    ws = null
  }

  // 轮询兜底，避免 WS 网络问题导致看不到进度。
  pollingTimer = window.setInterval(async () => {
    if (!currentTask.value || currentTask.value.id !== taskId) return
    try {
      const { data } = await getAgentWorkflowTask(taskId)
      currentTask.value = data
      if (['success', 'failed'].includes(data.status)) {
        stopRealtime()
      }
    } catch {
      // ignore
    }
  }, 2000)
}

onMounted(async () => {
  await Promise.all([loadBaseData(), loadModels(), loadTasks()])
})

onBeforeUnmount(() => {
  stopRealtime()
})
</script>
