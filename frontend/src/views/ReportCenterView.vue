<template>
  <div>
    <el-card>
    <template #header>
      <div style="display: flex; justify-content: space-between; align-items: center">
        <span>报告中心（第六批）</span>
        <div style="display: flex; gap: 8px">
          <el-select v-model="categoryFilter" clearable placeholder="分类筛选" style="width: 180px" @change="loadReports">
            <el-option label="general" value="general" />
            <el-option label="product_insight" value="product_insight" />
            <el-option label="sales_ads" value="sales_ads" />
            <el-option label="profit" value="profit" />
            <el-option label="compliance" value="compliance" />
          </el-select>
          <el-button @click="loadReports">刷新</el-button>
        </div>
      </div>
    </template>

    <el-alert type="info" :closable="false" style="margin-bottom: 10px">
      支持从知识库消息沉淀报告、对比两份报告、预览并确认回填到产品字段。可用于让运营/选品/广告团队把问答结果沉淀为可追踪结论，减少重复沟通并提升执行效率。
    </el-alert>

    <el-form inline style="margin-bottom: 10px">
      <el-form-item label="消息ID">
        <el-input-number v-model="createForm.message_id" :min="1" :step="1" />
      </el-form-item>
      <el-form-item label="标题">
        <el-input v-model="createForm.title" placeholder="可选" style="width: 220px" />
      </el-form-item>
      <el-form-item label="分类">
        <el-select v-model="createForm.category" style="width: 180px">
          <el-option label="general" value="general" />
          <el-option label="product_insight" value="product_insight" />
          <el-option label="sales_ads" value="sales_ads" />
          <el-option label="profit" value="profit" />
          <el-option label="compliance" value="compliance" />
        </el-select>
      </el-form-item>
      <el-button type="primary" @click="createFromMessage">沉淀报告</el-button>
    </el-form>

    <el-table :data="reports" border size="small" max-height="360">
      <el-table-column prop="id" label="ID" width="80" />
      <el-table-column prop="title" label="标题" min-width="200" />
      <el-table-column prop="category" label="分类" width="140" />
      <el-table-column prop="created_by" label="创建人" width="120" />
      <el-table-column label="操作" width="280">
        <template #default="{ row }">
          <el-button size="small" @click="viewReport(row.id)">查看</el-button>
          <el-button size="small" type="success" @click="openApply(row.id)">回填</el-button>
          <el-button size="small" type="warning" @click="pickCompareLeft(row.id)">设为左</el-button>
          <el-button size="small" type="warning" @click="pickCompareRight(row.id)">设为右</el-button>
        </template>
      </el-table-column>
    </el-table>

    <div style="display: flex; gap: 8px; margin-top: 10px; align-items: center">
      <el-tag>左: {{ compare.left || '-' }}</el-tag>
      <el-tag>右: {{ compare.right || '-' }}</el-tag>
      <el-button type="primary" :disabled="!compare.left || !compare.right" @click="runCompare">执行对比</el-button>
    </div>

    <el-alert v-if="compareResult" type="success" :closable="false" style="margin-top: 10px">
      新增字段: {{ compareResult.added_keys.join(', ') || '-' }}
      <br />
      移除字段: {{ compareResult.removed_keys.join(', ') || '-' }}
      <br />
      变化字段: {{ compareResult.changed_keys.join(', ') || '-' }}
    </el-alert>
    </el-card>

    <el-dialog v-model="detailVisible" title="报告详情" width="900px">
    <div v-if="currentReport">
      <h3>{{ currentReport.title }}</h3>
      <p style="white-space: pre-wrap">{{ currentReport.summary }}</p>
      <el-divider />
      <h4>结构化输出</h4>
      <pre style="background: #f9fafb; padding: 10px; border-radius: 6px; max-height: 360px; overflow: auto">{{ JSON.stringify(currentReport.structured_json || {}, null, 2) }}</pre>
    </div>
    </el-dialog>

    <el-dialog v-model="applyVisible" title="自动回填（人工确认）" width="860px">
    <el-form inline>
      <el-form-item label="产品ID"><el-input-number v-model="applyForm.product_id" :min="1" /></el-form-item>
      <el-form-item><el-button @click="previewApply">预览变更</el-button></el-form-item>
      <el-form-item><el-button type="danger" @click="revertApply">撤销最近回填</el-button></el-form-item>
    </el-form>

    <el-table :data="applyChanges" border size="small" max-height="280">
      <el-table-column prop="field_name" label="字段" width="160" />
      <el-table-column prop="old_value" label="旧值" min-width="220" />
      <el-table-column prop="new_value" label="新值" min-width="220" />
    </el-table>

    <template #footer>
      <el-button @click="applyVisible = false">取消</el-button>
      <el-button type="primary" @click="confirmApply">确认回填</el-button>
    </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import {
  compareReports,
  confirmReportApply,
  createReportFromMessage,
  getReport,
  listReports,
  previewReportApply,
  revertReportApply,
  type AnalysisReport,
} from '../api/report'

const reports = ref<AnalysisReport[]>([])
const categoryFilter = ref('')
const detailVisible = ref(false)
const currentReport = ref<AnalysisReport | null>(null)
const applyVisible = ref(false)
const applyReportId = ref<number>(0)
const applyChanges = ref<Array<{ field_name: string; old_value?: string | null; new_value?: string | null }>>([])

const createForm = reactive({
  message_id: 1,
  title: '',
  category: 'general',
})

const compare = reactive({ left: 0, right: 0 })
const compareResult = ref<any>(null)

const applyForm = reactive({
  product_id: 1,
})

async function loadReports() {
  const { data } = await listReports(categoryFilter.value || undefined)
  reports.value = data
}

async function createFromMessage() {
  try {
    await createReportFromMessage({
      message_id: createForm.message_id,
      title: createForm.title || undefined,
      category: createForm.category,
    })
    ElMessage.success('报告已生成')
    await loadReports()
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '生成失败')
  }
}

async function viewReport(reportId: number) {
  const { data } = await getReport(reportId)
  currentReport.value = data
  detailVisible.value = true
}

function openApply(reportId: number) {
  applyReportId.value = reportId
  applyChanges.value = []
  applyVisible.value = true
}

async function previewApply() {
  try {
    const { data } = await previewReportApply(applyReportId.value, { product_id: applyForm.product_id })
    applyChanges.value = data.changes
    if (!data.changes.length) {
      ElMessage.info('没有可变更字段')
    }
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '预览失败')
  }
}

async function confirmApply() {
  try {
    const fields = applyChanges.value.map((x) => x.field_name)
    await confirmReportApply(applyReportId.value, { product_id: applyForm.product_id, fields })
    ElMessage.success('回填成功')
    applyVisible.value = false
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '回填失败')
  }
}

async function revertApply() {
  try {
    await revertReportApply(applyReportId.value, applyForm.product_id)
    ElMessage.success('已撤销')
    await previewApply()
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '撤销失败')
  }
}

function pickCompareLeft(id: number) {
  compare.left = id
}

function pickCompareRight(id: number) {
  compare.right = id
}

async function runCompare() {
  try {
    const { data } = await compareReports(compare.left, compare.right)
    compareResult.value = data
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '对比失败')
  }
}

loadReports()
</script>
