<template>
  <el-card>
    <template #header>系统设置与用户管理（第九批增强）</template>

    <el-alert type="info" :closable="false" style="margin-bottom: 10px">
      当前先提供多用户多角色基础版：admin / manager / analyst / viewer。
    </el-alert>

    <el-form inline style="margin-bottom: 10px">
      <el-form-item label="账号"><el-input v-model="form.username" style="width: 160px" /></el-form-item>
      <el-form-item label="密码"><el-input v-model="form.password" type="password" show-password style="width: 180px" /></el-form-item>
      <el-form-item label="角色">
        <el-select v-model="form.role" style="width: 140px">
          <el-option label="admin" value="admin" />
          <el-option label="manager" value="manager" />
          <el-option label="analyst" value="analyst" />
          <el-option label="viewer" value="viewer" />
        </el-select>
      </el-form-item>
      <el-button type="primary" @click="create">新增用户</el-button>
      <el-button @click="load">刷新</el-button>
    </el-form>

    <el-table :data="users" border size="small">
      <el-table-column prop="id" label="ID" width="80" />
      <el-table-column prop="username" label="账号" width="180" />
      <el-table-column prop="role" label="角色" width="140" />
      <el-table-column label="启用" width="110">
        <template #default="{ row }">
          <el-switch :model-value="row.enabled" @change="toggleEnabled(row)" />
        </template>
      </el-table-column>
      <el-table-column label="操作" width="220">
        <template #default="{ row }">
          <el-select v-model="row.role" style="width: 120px" @change="changeRole(row)">
            <el-option label="admin" value="admin" />
            <el-option label="manager" value="manager" />
            <el-option label="analyst" value="analyst" />
            <el-option label="viewer" value="viewer" />
          </el-select>
        </template>
      </el-table-column>
    </el-table>

    <el-divider />
    <h3>审计日志</h3>
    <el-form inline style="margin-bottom: 10px">
      <el-form-item label="操作人"><el-input v-model="auditFilter.actor" style="width: 160px" /></el-form-item>
      <el-form-item label="动作"><el-input v-model="auditFilter.action" style="width: 180px" /></el-form-item>
      <el-form-item label="条数"><el-input-number v-model="auditFilter.limit" :min="20" :max="1000" /></el-form-item>
      <el-button @click="loadAuditLogs">查询日志</el-button>
    </el-form>

    <el-table :data="auditLogs" border size="small" max-height="300">
      <el-table-column prop="id" label="ID" width="80" />
      <el-table-column prop="actor" label="操作人" width="140" />
      <el-table-column prop="action" label="动作" width="180" />
      <el-table-column prop="target_type" label="目标类型" width="120" />
      <el-table-column prop="target_id" label="目标ID" width="120" />
      <el-table-column prop="created_at" label="时间" min-width="200" />
    </el-table>

    <el-divider />
    <h3>模型与LoRA微调任务（第九批）</h3>
    <el-alert type="success" :closable="false" style="margin-bottom: 10px">
      当前为第9批最小闭环：可切换服务模型、提交微调任务、查看任务日志与产物信息。
    </el-alert>

    <el-form inline style="margin-bottom: 10px">
      <el-form-item label="当前服务模型">
        <el-select v-model="selectedModel" style="width: 260px" filterable>
          <el-option v-for="m in availableModels" :key="m" :label="m" :value="m" />
        </el-select>
      </el-form-item>
      <el-button type="primary" @click="saveModelSelection">保存模型</el-button>
      <el-button @click="loadModelTuning">刷新模型信息</el-button>
    </el-form>

    <el-form inline style="margin-bottom: 10px">
      <el-form-item label="配置名">
        <el-input v-model="trainForm.profile_name" style="width: 180px" placeholder="例如 company-style-v1" />
      </el-form-item>
      <el-form-item label="基础模型">
        <el-select v-model="trainForm.base_model" style="width: 220px" filterable>
          <el-option v-for="m in availableModels" :key="m" :label="m" :value="m" />
        </el-select>
      </el-form-item>
      <el-form-item label="数据集名">
        <el-input v-model="trainForm.dataset_name" style="width: 180px" placeholder="csv/语料标识" />
      </el-form-item>
      <el-form-item label="Epochs">
        <el-input-number v-model="trainForm.epochs" :min="1" :max="20" />
      </el-form-item>
      <el-form-item label="Batch">
        <el-input-number v-model="trainForm.batch_size" :min="1" :max="64" />
      </el-form-item>
      <el-form-item label="LR">
        <el-input-number v-model="trainForm.learning_rate" :min="0.000001" :max="1" :step="0.0001" :precision="6" />
      </el-form-item>
      <el-button type="warning" @click="createTrainTask">开始训练</el-button>
      <el-button @click="loadTrainTasks">刷新任务</el-button>
    </el-form>

    <el-table :data="trainTasks" border size="small" max-height="320">
      <el-table-column prop="id" label="TaskID" width="90" />
      <el-table-column prop="profile_name" label="配置名" width="180" />
      <el-table-column prop="base_model" label="基础模型" min-width="180" />
      <el-table-column prop="dataset_name" label="数据集" width="140" />
      <el-table-column prop="status" label="状态" width="110" />
      <el-table-column prop="progress" label="进度" width="110" />
      <el-table-column prop="queue_mode" label="队列" width="90" />
      <el-table-column prop="created_by" label="创建人" width="120" />
      <el-table-column label="操作" width="140">
        <template #default="{ row }">
          <el-button link type="primary" @click="refreshTask(row.id)">刷新</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-table :data="modelProfiles" border size="small" max-height="240" style="margin-top: 12px">
      <el-table-column prop="id" label="ProfileID" width="100" />
      <el-table-column prop="profile_name" label="配置名" width="180" />
      <el-table-column prop="base_model" label="基础模型" min-width="180" />
      <el-table-column prop="dataset_name" label="数据集" width="140" />
      <el-table-column prop="status" label="状态" width="100" />
      <el-table-column prop="adapter_path" label="Adapter路径" min-width="200" />
    </el-table>
  </el-card>
</template>

<script setup lang="ts">
import { reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'

import { createUser, listUsers, updateUser } from '../api/auth'
import { listAuditLogs } from '../api/audit'
import {
  createLoraTrainTask,
  getLoraTrainTask,
  getModelTuningOverview,
  listLoraTrainTasks,
  selectServingModel,
  type LoraModelProfile,
  type LoraTrainTask,
} from '../api/model_tuning'

const users = ref<Array<{ id: number; username: string; role: string; enabled: boolean }>>([])
const form = reactive({
  username: '',
  password: '',
  role: 'analyst',
})
const auditFilter = reactive({
  actor: '',
  action: '',
  limit: 100,
})
const auditLogs = ref<Array<{ id: number; actor: string; action: string; target_type: string; target_id: string; created_at: string }>>([])
const selectedModel = ref('')
const availableModels = ref<string[]>([])
const modelProfiles = ref<LoraModelProfile[]>([])
const trainTasks = ref<LoraTrainTask[]>([])
const trainForm = reactive({
  profile_name: '',
  base_model: '',
  dataset_name: '',
  epochs: 3,
  batch_size: 4,
  learning_rate: 0.0002,
})

async function load() {
  try {
    const { data } = await listUsers()
    users.value = data
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '加载用户失败')
  }
}

async function create() {
  if (!form.username || !form.password) {
    ElMessage.warning('请填写账号密码')
    return
  }
  try {
    await createUser({ username: form.username, password: form.password, role: form.role })
    form.username = ''
    form.password = ''
    form.role = 'analyst'
    ElMessage.success('用户已创建')
    await load()
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '创建失败')
  }
}

async function toggleEnabled(row: { id: number; role: string; enabled: boolean }) {
  try {
    await updateUser(row.id, { enabled: !row.enabled })
    await load()
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '更新失败')
  }
}

async function changeRole(row: { id: number; role: string }) {
  try {
    await updateUser(row.id, { role: row.role })
    ElMessage.success('角色已更新')
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '更新失败')
  }
}

async function loadAuditLogs() {
  try {
    const { data } = await listAuditLogs({
      actor: auditFilter.actor || undefined,
      action: auditFilter.action || undefined,
      limit: auditFilter.limit,
    })
    auditLogs.value = data
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '加载审计日志失败')
  }
}

async function loadModelTuning() {
  try {
    const { data } = await getModelTuningOverview()
    selectedModel.value = data.selected_model
    availableModels.value = data.models || []
    modelProfiles.value = data.profiles || []
    if (!trainForm.base_model) {
      trainForm.base_model = data.selected_model
    }
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '加载模型配置失败')
  }
}

async function saveModelSelection() {
  if (!selectedModel.value) {
    ElMessage.warning('请先选择模型')
    return
  }
  try {
    const { data } = await selectServingModel(selectedModel.value)
    selectedModel.value = data.selected_model
    availableModels.value = data.models || []
    modelProfiles.value = data.profiles || []
    ElMessage.success('服务模型已更新')
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '模型切换失败')
  }
}

async function loadTrainTasks() {
  try {
    const { data } = await listLoraTrainTasks()
    trainTasks.value = data
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '加载训练任务失败')
  }
}

async function createTrainTask() {
  if (!trainForm.profile_name || !trainForm.base_model || !trainForm.dataset_name) {
    ElMessage.warning('请填写训练配置名、基础模型和数据集名')
    return
  }
  try {
    const { data } = await createLoraTrainTask({
      profile_name: trainForm.profile_name,
      base_model: trainForm.base_model,
      dataset_name: trainForm.dataset_name,
      epochs: trainForm.epochs,
      batch_size: trainForm.batch_size,
      learning_rate: trainForm.learning_rate,
    })
    ElMessage.success(`训练任务已提交 #${data.id}`)
    await loadTrainTasks()
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '创建训练任务失败')
  }
}

async function refreshTask(taskId: number) {
  try {
    const { data } = await getLoraTrainTask(taskId)
    const idx = trainTasks.value.findIndex((item) => item.id === taskId)
    if (idx >= 0) {
      trainTasks.value[idx] = data
    } else {
      trainTasks.value.unshift(data)
    }
    if (data.status === 'success') {
      await loadModelTuning()
    }
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '刷新任务失败')
  }
}

load()
loadAuditLogs()
loadModelTuning()
loadTrainTasks()
</script>

