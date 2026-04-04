<template>
  <div>
    <el-card>
      <template #header>
        <div style="display: flex; justify-content: space-between; align-items: center">
          <span>竞品任务中心</span>
          <el-button type="primary" @click="createDialogVisible = true">新建抓取任务</el-button>
        </div>
      </template>

      <el-table :data="tasks" border v-loading="loadingTasks">
        <el-table-column prop="name" label="任务名" min-width="160" />
        <el-table-column prop="platform" label="平台" width="100" />
        <el-table-column label="引擎" width="110">
          <template #default="{ row }">
            <el-tag :type="row.crawl_engine === 'scrapy' ? 'success' : 'info'">{{ row.crawl_engine }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="输入概览" min-width="260">
          <template #default="{ row }">
            ASIN {{ row.asin_inputs?.length || 0 }} / 链接 {{ row.link_inputs?.length || 0 }} / 关键词
            {{ row.keyword_inputs?.length || 0 }}
          </template>
        </el-table-column>
        <el-table-column label="间隔(分钟)" width="120">
          <template #default="{ row }">{{ row.interval_minutes }}</template>
        </el-table-column>
        <el-table-column label="状态" width="120">
          <template #default="{ row }">
            <el-tag :type="row.status === 'running' ? 'success' : row.status === 'error' ? 'danger' : 'info'">
              {{ row.status }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="280" fixed="right">
          <template #default="{ row }">
            <el-button text type="primary" @click="runNow(row.id)">立即执行</el-button>
            <el-button text type="success" @click="startTask(row.id)">开始定时</el-button>
            <el-button text type="danger" @click="stopTask(row.id)">停止</el-button>
            <el-button text @click="showRuns(row.id)">记录</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog v-model="createDialogVisible" title="新建竞品抓取任务" width="760px">
      <el-form :model="form" label-width="120px">
        <el-form-item label="任务名称">
          <el-input v-model="form.name" placeholder="例如：Amazon口红日抓取" />
        </el-form-item>
        <el-form-item label="平台">
          <el-select v-model="form.platform" style="width: 220px">
            <el-option label="Amazon" value="amazon" />
          </el-select>
        </el-form-item>
        <el-form-item label="ASIN列表">
          <el-input
            v-model="asinText"
            type="textarea"
            :rows="3"
            placeholder="每行一个ASIN，或用逗号分隔"
          />
        </el-form-item>
        <el-form-item label="商品链接列表">
          <el-input
            v-model="linkText"
            type="textarea"
            :rows="3"
            placeholder="每行一个链接，或用逗号分隔"
          />
        </el-form-item>
        <el-form-item label="关键词列表">
          <el-input
            v-model="keywordText"
            type="textarea"
            :rows="3"
            placeholder="每行一个关键词，或用逗号分隔"
          />
        </el-form-item>
        <el-row :gutter="12">
          <el-col :span="8">
            <el-form-item label="抓取引擎">
              <el-select v-model="form.crawl_engine" style="width: 100%">
                <el-option label="Scrapy(主链路)" value="scrapy" />
                <el-option label="Adapter(回退)" value="adapter" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="定时间隔">
              <el-input-number v-model="form.interval_minutes" :min="10" :step="10" style="width: 100%" />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="单次上限">
              <el-input-number v-model="form.max_items" :min="1" :max="50" style="width: 100%" />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="失败重试">
              <el-input-number v-model="form.retry_times" :min="0" :max="2" style="width: 100%" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item label="Playwright增强">
          <el-switch v-model="form.use_playwright" />
          <span style="margin-left: 12px; color: #909399">默认关闭，任务级可选开启</span>
        </el-form-item>
      </el-form>

      <template #footer>
        <el-button @click="createDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="creating" @click="submitTask">创建任务</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="runsDialogVisible" title="任务执行记录" width="820px">
      <el-table :data="runs" border size="small" max-height="420">
        <el-table-column prop="id" label="RunID" width="80" />
        <el-table-column prop="status" label="状态" width="100" />
        <el-table-column prop="total_count" label="总数" width="80" />
        <el-table-column prop="success_count" label="成功" width="80" />
        <el-table-column prop="failed_count" label="失败" width="80" />
        <el-table-column prop="message" label="消息" min-width="180" />
        <el-table-column prop="started_at" label="开始时间" min-width="170" />
        <el-table-column prop="ended_at" label="结束时间" min-width="170" />
      </el-table>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'

import {
  createCompetitorTask,
  listCompetitorRuns,
  listCompetitorTasks,
  runCompetitorTask,
  startCompetitorTask,
  stopCompetitorTask,
  type CompetitorTaskItem,
  type CompetitorTaskPayload,
  type CompetitorTaskRun,
} from '../api/competitors'

const loadingTasks = ref(false)
const creating = ref(false)
const tasks = ref<CompetitorTaskItem[]>([])

const createDialogVisible = ref(false)
const runsDialogVisible = ref(false)
const runs = ref<CompetitorTaskRun[]>([])

const form = reactive<CompetitorTaskPayload>({
  name: '',
  platform: 'amazon',
  asin_inputs: [],
  link_inputs: [],
  keyword_inputs: [],
  interval_minutes: 10,
  max_items: 50,
  retry_times: 2,
  use_playwright: false,
  crawl_engine: 'scrapy',
})

const asinText = ref('')
const linkText = ref('')
const keywordText = ref('')

function parseLines(raw: string) {
  return raw
    .split(/\n|,/)
    .map((item) => item.trim())
    .filter(Boolean)
}

async function loadTasks() {
  loadingTasks.value = true
  try {
    const { data } = await listCompetitorTasks()
    tasks.value = data.items
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '任务加载失败')
  } finally {
    loadingTasks.value = false
  }
}

async function submitTask() {
  form.asin_inputs = parseLines(asinText.value)
  form.link_inputs = parseLines(linkText.value)
  form.keyword_inputs = parseLines(keywordText.value)

  if (!form.name.trim()) {
    ElMessage.warning('请填写任务名称')
    return
  }
  if (!form.asin_inputs.length && !form.link_inputs.length && !form.keyword_inputs.length) {
    ElMessage.warning('请至少输入一种抓取方式')
    return
  }

  creating.value = true
  try {
    await createCompetitorTask(form)
    ElMessage.success('任务创建成功')
    createDialogVisible.value = false
    asinText.value = ''
    linkText.value = ''
    keywordText.value = ''
    form.name = ''
    await loadTasks()
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '创建失败')
  } finally {
    creating.value = false
  }
}

async function runNow(taskId: number) {
  try {
    await runCompetitorTask(taskId)
    ElMessage.success('已触发立即执行')
    await loadTasks()
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '执行失败')
  }
}

async function startTask(taskId: number) {
  try {
    await startCompetitorTask(taskId)
    ElMessage.success('已开始定时抓取')
    await loadTasks()
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '启动失败')
  }
}

async function stopTask(taskId: number) {
  try {
    await stopCompetitorTask(taskId)
    ElMessage.success('已停止抓取')
    await loadTasks()
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '停止失败')
  }
}

async function showRuns(taskId: number) {
  try {
    const { data } = await listCompetitorRuns(taskId)
    runs.value = data
    runsDialogVisible.value = true
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '记录查询失败')
  }
}

loadTasks()
</script>
