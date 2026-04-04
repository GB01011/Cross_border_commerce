<template>
  <router-view />
</template>

<script setup lang="ts">
import { onMounted } from 'vue'
import { ElMessage } from 'element-plus'

import { getCapabilities } from './api/health'

onMounted(async () => {
  try {
    const { data } = await getCapabilities()
    const f = data?.features
    const missing = !f || !f.reports || !f.audit || !f.rag_branch || !f.rag_context_window || !f.auth_users
    if (missing) {
      ElMessage.error('当前后端不是最新版本（缺少第六批能力），请重启到最新后端实例再使用')
    }
  } catch {
    ElMessage.error('无法检测后端能力，请确认后端服务已启动并连接到当前项目实例')
  }
})
</script>
