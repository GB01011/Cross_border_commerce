<template>
  <el-card>
    <template #header>
      <div style="display: flex; justify-content: space-between; align-items: center">
        <span>AI 文案中心（中英）</span>
        <el-tag type="success">Ollama</el-tag>
      </div>
    </template>

    <el-form label-width="120px">
      <el-row :gutter="12">
        <el-col :span="8">
          <el-form-item label="选择商品">
            <el-select v-model="form.productId" filterable style="width: 100%" placeholder="选择SKU">
              <el-option
                v-for="item in productOptions"
                :key="item.id"
                :label="`${item.sku_code} | ${item.title_zh}`"
                :value="item.id"
              />
            </el-select>
          </el-form-item>
        </el-col>
        <el-col :span="8">
          <el-form-item label="模型">
            <el-select v-model="form.modelName" style="width: 100%" @change="onModelChange">
              <el-option v-for="m in models" :key="m" :label="m" :value="m" />
            </el-select>
          </el-form-item>
        </el-col>
        <el-col :span="8">
          <el-form-item label="长度模式">
            <el-radio-group v-model="form.lengthMode">
              <el-radio-button label="short">简短版</el-radio-button>
              <el-radio-button label="standard">标准版</el-radio-button>
            </el-radio-group>
          </el-form-item>
        </el-col>
      </el-row>

      <el-form-item label="目标字段">
        <el-checkbox-group v-model="form.targetFields">
          <el-checkbox label="title_zh_opt">中文标题优化</el-checkbox>
          <el-checkbox label="title_en">英文标题</el-checkbox>
          <el-checkbox label="bullet_points">五点卖点</el-checkbox>
          <el-checkbox label="description">长描述</el-checkbox>
          <el-checkbox label="seo_keywords">SEO关键词</el-checkbox>
        </el-checkbox-group>
      </el-form-item>

      <el-form-item label="生成方式">
        <el-radio-group v-model="mode">
          <el-radio-button label="sync">同步快速生成</el-radio-button>
          <el-radio-button label="async">异步任务生成</el-radio-button>
        </el-radio-group>
      </el-form-item>

      <el-form-item>
        <el-alert
          :closable="false"
          type="info"
          show-icon
          style="width: 100%"
          :title="
            mode === 'sync'
              ? '同步模式：直接返回结果，适合短文本和快速测试。'
              : '异步模式：后台执行并推送阶段日志，适合耗时任务；任务成功后可一键回填。'
          "
        />
      </el-form-item>

      <el-form-item>
        <el-button type="primary" :loading="generating" @click="handleGenerate">开始生成</el-button>
        <el-button v-if="mode === 'sync' && syncResult" type="success" @click="applySyncResult">一键回填商品字段</el-button>
        <el-button v-if="mode === 'async' && currentTask?.status === 'success'" type="success" @click="applyAsyncResult">
          一键回填商品字段
        </el-button>
      </el-form-item>
    </el-form>

    <el-divider content-position="left">生成结果</el-divider>
    <el-empty v-if="!syncResult && !currentTask" description="暂无生成结果" />

    <div v-if="syncResult">
      <el-descriptions :column="1" border>
        <el-descriptions-item label="中文标题优化">{{ syncResult.title_zh_opt || '-' }}</el-descriptions-item>
        <el-descriptions-item label="英文标题">{{ syncResult.title_en || '-' }}</el-descriptions-item>
        <el-descriptions-item label="五点卖点">{{ (syncResult.bullet_points || []).join('；') || '-' }}</el-descriptions-item>
        <el-descriptions-item label="长描述">{{ syncResult.description || '-' }}</el-descriptions-item>
        <el-descriptions-item label="SEO关键词">{{ (syncResult.seo_keywords || []).join(', ') || '-' }}</el-descriptions-item>
      </el-descriptions>
    </div>

    <div v-if="currentTask">
      <el-alert :type="currentTask.status === 'failed' ? 'error' : 'info'" :closable="false" show-icon>
        任务 #{{ currentTask.id }} 状态：{{ currentTask.status }}
      </el-alert>
      <el-descriptions v-if="currentTask.result_payload" :column="1" border style="margin-top: 12px">
        <el-descriptions-item label="中文标题优化">{{ currentTask.result_payload.title_zh_opt || '-' }}</el-descriptions-item>
        <el-descriptions-item label="英文标题">{{ currentTask.result_payload.title_en || '-' }}</el-descriptions-item>
        <el-descriptions-item label="五点卖点">{{ (currentTask.result_payload.bullet_points || []).join('；') || '-' }}</el-descriptions-item>
        <el-descriptions-item label="长描述">{{ currentTask.result_payload.description || '-' }}</el-descriptions-item>
        <el-descriptions-item label="SEO关键词">{{ (currentTask.result_payload.seo_keywords || []).join(', ') || '-' }}</el-descriptions-item>
      </el-descriptions>
      <el-timeline style="margin-top: 16px">
        <el-timeline-item v-for="(log, idx) in taskLogs" :key="idx" :timestamp="log.ts">
          [{{ log.stage }}] {{ log.message }}
        </el-timeline-item>
      </el-timeline>
    </div>
  </el-card>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'

import {
  applyAITask,
  generateAIAsync,
  generateAISync,
  listAIModels,
  selectAIModel,
  type AIGenerateResult,
  type AITask,
} from '../api/ai'
import { getProducts, updateProduct, type ProductItem } from '../api/products'

const mode = ref<'sync' | 'async'>('sync')
const generating = ref(false)
const models = ref<string[]>([])
const productOptions = ref<ProductItem[]>([])
const syncResult = ref<AIGenerateResult | null>(null)
const currentTask = ref<AITask | null>(null)
const taskLogs = ref<Array<{ ts: string; stage: string; message: string }>>([])

const form = reactive({
  productId: 0,
  modelName: '',
  lengthMode: 'standard' as 'short' | 'standard',
  targetFields: ['title_zh_opt', 'title_en', 'bullet_points', 'description', 'seo_keywords'] as string[],
})

let ws: WebSocket | null = null

async function loadProducts() {
  const { data } = await getProducts({ page: 1, size: 100, status: 'all' })
  productOptions.value = data.items
  if (data.items.length && !form.productId) {
    form.productId = data.items[0].id
  }
}

async function loadModels() {
  const { data } = await listAIModels()
  models.value = data.models
  form.modelName = data.selected_model
}

async function onModelChange(value: string) {
  try {
    await selectAIModel(value)
  } catch {
    ElMessage.warning('模型切换保存失败，但不会影响本次生成')
  }
}

function validateForm() {
  if (!form.productId) {
    ElMessage.warning('请先选择商品')
    return false
  }
  if (!form.modelName) {
    ElMessage.warning('请先选择模型')
    return false
  }
  if (!form.targetFields.length) {
    ElMessage.warning('请至少选择一个目标字段')
    return false
  }
  return true
}

async function handleGenerate() {
  if (!validateForm()) return
  generating.value = true
  syncResult.value = null
  currentTask.value = null
  taskLogs.value = []

  try {
    if (mode.value === 'sync') {
      const { data } = await generateAISync({
        product_id: form.productId,
        model_name: form.modelName,
        language: 'zh-en',
        length_mode: form.lengthMode,
        target_fields: form.targetFields as any,
      })
      syncResult.value = data
      ElMessage.success('同步生成完成')
    } else {
      const { data } = await generateAIAsync({
        product_id: form.productId,
        model_name: form.modelName,
        language: 'zh-en',
        length_mode: form.lengthMode,
        target_fields: form.targetFields as any,
      })
      currentTask.value = data
      openTaskWebSocket(data.id)
      ElMessage.success(`已创建异步任务 #${data.id}`)
    }
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '生成失败')
  } finally {
    generating.value = false
  }
}

function openTaskWebSocket(taskId: number) {
  if (ws) {
    ws.close()
    ws = null
  }
  const token = localStorage.getItem('cb_token')
  if (!token) {
    ElMessage.error('登录态失效，请重新登录')
    return
  }
  const url = `ws://127.0.0.1:8000/api/v1/ai/ws/tasks/${taskId}?token=${encodeURIComponent(token)}`
  ws = new WebSocket(url)
  ws.onmessage = (event) => {
    const data = JSON.parse(event.data)
    if (data.type === 'update') {
      if (currentTask.value) {
        currentTask.value.status = data.status
        currentTask.value.result_payload = data.result
        currentTask.value.error_message = data.error
      }
      taskLogs.value = data.logs || []
    }
  }
  ws.onclose = () => {
    ws = null
  }
}

async function applySyncResult() {
  if (!syncResult.value || !form.productId) return
  const payload: any = {}
  if (syncResult.value.title_zh_opt) payload.title_zh = syncResult.value.title_zh_opt
  if (syncResult.value.title_en) payload.title_en = syncResult.value.title_en
  if (syncResult.value.description) payload.description = syncResult.value.description
  await updateProduct(form.productId, payload)
  ElMessage.success('回填成功')
}

async function applyAsyncResult() {
  if (!currentTask.value) return
  await applyAITask(currentTask.value.id)
  ElMessage.success('回填成功')
}

onMounted(async () => {
  await Promise.all([loadProducts(), loadModels()])
})
</script>
