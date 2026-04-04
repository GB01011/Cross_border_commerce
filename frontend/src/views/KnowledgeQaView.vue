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
            <el-button @click="templateCenterVisible = true">模板中心</el-button>
            <el-button v-if="currentSessionId" @click="branchDialogVisible = true">分支会话</el-button>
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

        <el-alert
          v-if="analysisMode === 'compliance'"
          type="warning"
          :closable="false"
          style="margin-bottom: 8px"
        >
          当前启用 Amazon US + EU 合规规则 {{ complianceRules.length }} 条，支持后续在模板中心增改。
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
            <div style="font-size: 12px; color: #9ca3af; margin-bottom: 4px">
              #{{ msg.id }} | {{ msg.role === 'user' ? '你' : 'AI' }}
            </div>
            <div style="white-space: pre-wrap; line-height: 1.6">{{ msg.content }}</div>
            <div v-if="msg.role === 'assistant' && msg.citations?.length" style="margin-top: 6px">
              <el-tag v-for="(c, idx) in msg.citations" :key="idx" size="small" style="margin-right: 6px; margin-bottom: 6px">
                {{ c.file_name }}#{{ c.chunk_index }}
              </el-tag>
            </div>
            <div v-if="msg.role === 'assistant' && msg.trace_payload" style="margin-top: 6px">
              <el-button size="small" @click="openTrace(msg.trace_payload)">查看计算过程</el-button>
            </div>
            <div v-if="msg.role === 'assistant' && msg.structured_output" style="margin-top: 6px">
              <el-button size="small" type="success" @click="openTrace(msg.structured_output)">查看结构化输出</el-button>
            </div>
            <div v-if="msg.role === 'assistant'" style="margin-top: 6px">
              <el-button size="small" type="primary" @click="createReportByMessage(msg.id)">沉淀为报告</el-button>
            </div>
          </div>
        </div>

        <div style="display: flex; gap: 8px">
          <div style="width: 100%">
            <div style="display: flex; gap: 8px; margin-bottom: 8px; flex-wrap: wrap">
              <el-select v-model="analysisMode" style="width: 220px">
                <el-option label="通用问答" value="general" />
                <el-option label="选品与竞品洞察" value="product_insight" />
                <el-option label="销售与广告分析" value="sales_ads" />
                <el-option label="利润核算" value="profit" />
                <el-option label="合规筛查" value="compliance" />
              </el-select>
              <el-select v-model="askMode" style="width: 160px">
                <el-option label="统一异步进度" value="async" />
                <el-option label="同步直出" value="sync" />
              </el-select>
              <el-select v-model="selectedTemplateId" clearable placeholder="分析模板(可选)" style="width: 260px">
                <el-option v-for="tpl in templates" :key="tpl.id" :label="`${tpl.category} / ${tpl.name}`" :value="tpl.id" />
              </el-select>
              <el-select v-model="selectedFileTypes" multiple clearable placeholder="文件类型筛选" style="width: 220px">
                <el-option label="CSV" value=".csv" />
                <el-option label="Excel" value=".xlsx" />
                <el-option label="JSON" value=".json" />
                <el-option label="PDF" value=".pdf" />
                <el-option label="DOCX" value=".docx" />
                <el-option label="TXT" value=".txt" />
              </el-select>
              <el-input-number v-model="contextWindow" :min="0" :max="30" style="width: 150px" @change="saveContextWindow" />
              <el-select
                v-model="quoteMessageIds"
                multiple
                clearable
                filterable
                collapse-tags
                collapse-tags-tooltip
                placeholder="引用当前会话消息"
                style="width: 280px"
              >
                <el-option
                  v-for="msg in messages"
                  :key="msg.id"
                  :label="`#${msg.id} ${msg.role === 'user' ? '你' : 'AI'}: ${msg.content.slice(0, 30)}`"
                  :value="msg.id"
                />
              </el-select>
            </div>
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

    <el-dialog v-model="branchDialogVisible" title="创建分支会话" width="560px">
      <el-form label-width="130px">
        <el-form-item label="源消息ID">
          <el-input-number v-model="branchForm.source_message_id" :min="1" :step="1" style="width: 220px" />
        </el-form-item>
        <el-form-item label="分支标题">
          <el-input v-model="branchForm.title" placeholder="可选，默认自动生成" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="branchDialogVisible = false">取消</el-button>
        <el-button type="primary" @click="createBranchSession">创建分支</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="templateCenterVisible" title="模板中心（分析模板 + 合规规则）" width="1120px">
      <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 12px">
        <el-card shadow="never">
          <template #header>
            <div style="display: flex; justify-content: space-between; align-items: center">
              <span>分析模板</span>
              <el-button type="primary" text @click="pickTemplate()">新建模板</el-button>
            </div>
          </template>
          <div style="max-height: 220px; overflow: auto; margin-bottom: 8px">
            <div
              v-for="tpl in templates"
              :key="tpl.id"
              style="padding: 8px; border: 1px solid #e5e7eb; border-radius: 6px; margin-bottom: 6px"
            >
              <div style="display: flex; justify-content: space-between; gap: 8px">
                <div>
                  <div style="font-weight: 600">{{ tpl.name }}</div>
                  <div style="font-size: 12px; color: #6b7280">{{ tpl.category }}</div>
                </div>
                <div>
                  <el-button text size="small" @click="pickTemplate(tpl)">编辑</el-button>
                  <el-button text size="small" type="danger" @click="removeTemplate(tpl.id)">删除</el-button>
                </div>
              </div>
            </div>
          </div>
          <el-form label-width="90px">
            <el-form-item label="模板名"><el-input v-model="templateForm.name" /></el-form-item>
            <el-form-item label="分类">
              <el-select v-model="templateForm.category" style="width: 100%">
                <el-option label="general" value="general" />
                <el-option label="product_insight" value="product_insight" />
                <el-option label="sales_ads" value="sales_ads" />
                <el-option label="profit" value="profit" />
                <el-option label="compliance" value="compliance" />
              </el-select>
            </el-form-item>
            <el-form-item label="模板内容"><el-input v-model="templateForm.prompt_prefix" type="textarea" :rows="4" /></el-form-item>
            <el-form-item label="输出结构">
              <el-input
                v-model="templateForm.output_schema_text"
                type="textarea"
                :rows="5"
                placeholder="可选，填写JSON对象用于字段化输出"
              />
            </el-form-item>
            <el-form-item label="启用"><el-switch v-model="templateForm.enabled" /></el-form-item>
          </el-form>
          <el-button type="primary" @click="saveTemplate">保存模板</el-button>
        </el-card>

        <el-card shadow="never">
          <template #header>
            <div style="display: flex; justify-content: space-between; align-items: center">
              <span>合规规则（Amazon US + EU）</span>
              <el-button type="primary" text @click="pickComplianceRule()">新建规则</el-button>
            </div>
          </template>
          <div style="max-height: 220px; overflow: auto; margin-bottom: 8px">
            <div
              v-for="rule in complianceRules"
              :key="rule.id"
              style="padding: 8px; border: 1px solid #e5e7eb; border-radius: 6px; margin-bottom: 6px"
            >
              <div style="display: flex; justify-content: space-between; gap: 8px">
                <div>
                  <div style="font-weight: 600">{{ rule.rule_code }} | {{ rule.rule_name }}</div>
                  <div style="font-size: 12px; color: #6b7280">{{ rule.platform }} {{ rule.region }}</div>
                </div>
                <div>
                  <el-button text size="small" @click="pickComplianceRule(rule)">编辑</el-button>
                  <el-button text size="small" type="danger" @click="removeComplianceRule(rule.id)">删除</el-button>
                </div>
              </div>
            </div>
          </div>
          <el-form label-width="90px">
            <el-form-item label="平台"><el-input v-model="complianceForm.platform" /></el-form-item>
            <el-form-item label="区域"><el-input v-model="complianceForm.region" /></el-form-item>
            <el-form-item label="规则编码"><el-input v-model="complianceForm.rule_code" /></el-form-item>
            <el-form-item label="规则名称"><el-input v-model="complianceForm.rule_name" /></el-form-item>
            <el-form-item label="说明"><el-input v-model="complianceForm.description" type="textarea" :rows="3" /></el-form-item>
            <el-form-item label="关键词"><el-input v-model="complianceForm.keyword_text" placeholder="逗号分隔" /></el-form-item>
            <el-form-item label="启用"><el-switch v-model="complianceForm.enabled" /></el-form-item>
          </el-form>
          <el-button type="primary" @click="saveComplianceRule">保存规则</el-button>
        </el-card>
      </div>
    </el-dialog>

    <el-dialog v-model="traceDialogVisible" title="计算过程" width="900px">
      <el-alert type="info" :closable="false" style="margin-bottom: 10px">以下内容为本次结果对应的可追溯过程</el-alert>
      <pre style="max-height: 500px; overflow: auto; background: #f9fafb; padding: 10px; border-radius: 6px">{{ traceText }}</pre>
    </el-dialog>

    <el-dialog v-model="taskLogsVisible" title="统一异步进度" width="860px">
      <div v-if="runningTask">
        <el-progress :percentage="runningTask.progress || 0" :status="runningTask.status === 'failed' ? 'exception' : undefined" />
        <div style="margin: 8px 0; color: #6b7280">状态：{{ runningTask.status }}，耗时：{{ runningTask.elapsed_ms || 0 }} ms</div>
        <el-alert v-if="runningTask.error_message" type="error" :closable="false" :title="runningTask.error_message" style="margin-bottom: 8px" />
        <div style="max-height: 300px; overflow: auto; border: 1px solid #e5e7eb; border-radius: 6px; padding: 8px">
          <div v-for="(log, idx) in runningTask.stage_logs || []" :key="idx" style="font-size: 12px; margin-bottom: 6px">
            {{ log.time }} | {{ log.progress ?? '-' }}% | {{ log.message }}
          </div>
        </div>
      </div>
      <template #footer>
        <el-button v-if="runningTask?.status === 'running'" type="danger" @click="stopRunningTask">停止任务</el-button>
        <el-button @click="taskLogsVisible = false">关闭</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { ElMessageBox } from 'element-plus'

import {
  askRag,
  askRagAsync,
  branchRagSession,
  createAnalysisTemplate,
  createComplianceRule,
  createRagSession,
  deleteAnalysisTemplate,
  deleteComplianceRule,
  deleteRagSession,
  exportRagReport,
  getRagAskTask,
  getProfitConfig,
  listAnalysisTemplates,
  listComplianceRules,
  listRagFiles,
  listRagMessages,
  listRagModels,
  listRagSessions,
  retryRagSession,
  saveProfitConfig,
  stopRagSession,
  stopRagAskTask,
  updateRagContextWindow,
  updateAnalysisTemplate,
  updateComplianceRule,
  uploadProfitConfig,
  uploadRagFiles,
  type AnalysisTemplate,
  type ComplianceRule,
  type RagFile,
  type RagMessage,
  type RagAskTask,
  type RagSession,
} from '../api/rag'
import { createReportFromMessage } from '../api/report'

const sessions = ref<RagSession[]>([])
const files = ref<RagFile[]>([])
const messages = ref<RagMessage[]>([])
const models = ref<string[]>([])
const currentSessionId = ref<number | null>(null)

const question = ref('')
const analysisMode = ref<'general' | 'product_insight' | 'sales_ads' | 'profit' | 'compliance'>('general')
const askMode = ref<'sync' | 'async'>('async')
const asking = ref(false)
const creating = ref(false)
const createDialogVisible = ref(false)
const profitDialogVisible = ref(false)
const traceDialogVisible = ref(false)
const traceText = ref('')
const contextWindow = ref(8)
const quoteMessageIds = ref<number[]>([])
const templates = ref<AnalysisTemplate[]>([])
const selectedTemplateId = ref<number | null>(null)
const complianceRules = ref<ComplianceRule[]>([])
const selectedFileTypes = ref<string[]>([])
const runningTask = ref<RagAskTask | null>(null)
const taskLogsVisible = ref(false)
const branchDialogVisible = ref(false)
const branchForm = reactive({
  source_message_id: 1,
  title: '',
})
const templateCenterVisible = ref(false)
const templateForm = reactive({
  id: 0,
  name: '',
  category: 'general' as 'general' | 'product_insight' | 'sales_ads' | 'profit' | 'compliance',
  prompt_prefix: '',
  output_schema_text: '',
  enabled: true,
})
const complianceForm = reactive({
  id: 0,
  platform: 'amazon',
  region: 'US',
  rule_code: '',
  rule_name: '',
  description: '',
  keyword_text: '',
  enabled: true,
})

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

async function loadTemplates() {
  const { data } = await listAnalysisTemplates()
  templates.value = data.filter((item) => item.enabled)
}

async function loadComplianceRules() {
  const { data } = await listComplianceRules({ platform: 'amazon' })
  complianceRules.value = data.filter((item) => item.enabled)
}

function pickTemplate(item?: AnalysisTemplate) {
  templateForm.id = item?.id || 0
  templateForm.name = item?.name || ''
  templateForm.category = item?.category || 'general'
  templateForm.prompt_prefix = item?.prompt_prefix || ''
  templateForm.output_schema_text = item?.output_schema ? JSON.stringify(item.output_schema, null, 2) : ''
  templateForm.enabled = item ? !!item.enabled : true
}

async function saveTemplate() {
  try {
    let outputSchema: Record<string, any> | null | undefined = undefined
    if (templateForm.output_schema_text.trim()) {
      try {
        outputSchema = JSON.parse(templateForm.output_schema_text)
      } catch {
        ElMessage.warning('输出结构必须是合法JSON对象')
        return
      }
      if (typeof outputSchema !== 'object' || Array.isArray(outputSchema)) {
        ElMessage.warning('输出结构必须是JSON对象')
        return
      }
    }

    const payload = {
      name: templateForm.name.trim(),
      category: templateForm.category,
      prompt_prefix: templateForm.prompt_prefix.trim(),
      output_schema: outputSchema,
      enabled: templateForm.enabled,
    }
    if (!payload.name || !payload.prompt_prefix) {
      ElMessage.warning('请先填写模板名称和模板内容')
      return
    }
    if (templateForm.id) {
      await updateAnalysisTemplate(templateForm.id, payload)
    } else {
      await createAnalysisTemplate(payload)
    }
    ElMessage.success('模板已保存')
    pickTemplate()
    await loadTemplates()
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '保存模板失败')
  }
}

async function removeTemplate(id: number) {
  try {
    await deleteAnalysisTemplate(id)
    ElMessage.success('模板已删除')
    await loadTemplates()
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '删除模板失败')
  }
}

function pickComplianceRule(item?: ComplianceRule) {
  complianceForm.id = item?.id || 0
  complianceForm.platform = item?.platform || 'amazon'
  complianceForm.region = item?.region || 'US'
  complianceForm.rule_code = item?.rule_code || ''
  complianceForm.rule_name = item?.rule_name || ''
  complianceForm.description = item?.description || ''
  complianceForm.keyword_text = (item?.keyword_hints || []).join(', ')
  complianceForm.enabled = item ? !!item.enabled : true
}

async function saveComplianceRule() {
  const payload = {
    platform: complianceForm.platform.trim().toLowerCase(),
    region: complianceForm.region.trim().toUpperCase(),
    rule_code: complianceForm.rule_code.trim(),
    rule_name: complianceForm.rule_name.trim(),
    description: complianceForm.description.trim(),
    keyword_hints: complianceForm.keyword_text
      .split(',')
      .map((item) => item.trim())
      .filter(Boolean),
    enabled: complianceForm.enabled,
  }
  if (!payload.rule_code || !payload.rule_name || !payload.description) {
    ElMessage.warning('请先填写规则编码、规则名称和说明')
    return
  }
  try {
    if (complianceForm.id) {
      await updateComplianceRule(complianceForm.id, payload)
    } else {
      await createComplianceRule(payload)
    }
    ElMessage.success('合规规则已保存')
    pickComplianceRule()
    await loadComplianceRules()
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '保存规则失败')
  }
}

async function removeComplianceRule(id: number) {
  try {
    await deleteComplianceRule(id)
    ElMessage.success('规则已删除')
    await loadComplianceRules()
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '删除规则失败')
  }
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
  const selected = sessions.value.find((item) => item.id === sessionId)
  contextWindow.value = selected?.context_window ?? 8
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
    const quoteIds = quoteMessageIds.value.filter((n) => Number.isInteger(n) && n > 0)

    const payload = {
      question: question.value.trim(),
      analysis_mode: analysisMode.value,
      template_id: selectedTemplateId.value || undefined,
      file_types: selectedFileTypes.value,
      quote_message_ids: quoteIds,
    }
    if (askMode.value === 'sync') {
      await askRag(currentSessionId.value, payload)
    } else {
      try {
        const { data } = await askRagAsync(currentSessionId.value, payload)
        runningTask.value = data
        taskLogsVisible.value = true
        connectAskTaskSocket(data.id)
      } catch (error: any) {
        const status = error?.response?.status
        const detail = String(error?.response?.data?.detail || '').toLowerCase()
        const needFallback = status === 404 || detail.includes('not found')
        if (!needFallback) {
          throw error
        }
        ElMessage.warning('当前后端未启用异步问答接口，已自动降级为同步模式执行本次问题')
        await askRag(currentSessionId.value, payload)
      }
    }
    question.value = ''
    await switchSession(currentSessionId.value)
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '问答失败')
  } finally {
    asking.value = false
  }
}

function connectAskTaskSocket(taskId: number) {
  const token = localStorage.getItem('cb_token')
  if (!token) return
  const base = (window as any).__API_BASE__ || 'http://127.0.0.1:8000'
  const wsBase = base.replace('http://', 'ws://').replace('https://', 'wss://')
  const ws = new WebSocket(`${wsBase}/api/v1/rag/ws/ask-tasks/${taskId}?token=${encodeURIComponent(token)}`)
  ws.onmessage = async (event) => {
    try {
      const data = JSON.parse(event.data)
      if (data?.type !== 'update') return
      runningTask.value = {
        ...(runningTask.value || (await getRagAskTask(taskId)).data),
        status: data.status,
        progress: data.progress,
        stage_logs: data.logs,
        answer: data.answer,
        citations: data.citations,
        trace_payload: data.trace_payload,
        error_message: data.error,
        elapsed_ms: data.elapsed_ms,
      }
      if (['success', 'failed', 'stopped'].includes(data.status)) {
        await switchSession(currentSessionId.value as number)
        ws.close()
      }
    } catch {
      // ignore payload parse errors
    }
  }
}

async function stopRunningTask() {
  if (!runningTask.value) return
  try {
    await stopRagAskTask(runningTask.value.id)
    const { data } = await getRagAskTask(runningTask.value.id)
    runningTask.value = data
    ElMessage.success('已请求停止当前问答任务')
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '停止任务失败')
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

async function saveContextWindow() {
  if (!currentSessionId.value) return
  try {
    await updateRagContextWindow(currentSessionId.value, contextWindow.value)
    await loadSessions()
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '保存上下文窗口失败')
  }
}

async function createBranchSession() {
  if (!currentSessionId.value) return
  try {
    const { data } = await branchRagSession(currentSessionId.value, {
      source_message_id: branchForm.source_message_id,
      title: branchForm.title || undefined,
    })
    branchDialogVisible.value = false
    branchForm.title = ''
    ElMessage.success('分支会话已创建')
    await loadSessions()
    await switchSession(data.id)
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '创建分支会话失败')
  }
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

async function createReportByMessage(messageId: number) {
  try {
    await createReportFromMessage({ message_id: messageId, category: analysisMode.value })
    ElMessage.success('已沉淀到报告中心')
  } catch (error: any) {
    const status = error?.response?.status
    const detail = error?.response?.data?.detail || ''
    if (status === 404 || String(detail).toLowerCase().includes('not found')) {
      ElMessage.error('后端版本过旧或未重启，缺少报告接口，请切换到最新后端实例后重试')
      return
    }
    ElMessage.error(detail || '沉淀报告失败')
  }
}

Promise.all([loadModels(), loadSessions(), loadTemplates(), loadComplianceRules()])
</script>
