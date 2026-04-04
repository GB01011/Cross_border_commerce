<template>
  <el-card>
    <template #header>质量评测面板（第六批）</template>

    <el-row :gutter="12" style="margin-bottom: 12px">
      <el-col :span="6"><el-statistic title="准确率均分(A)" :value="overview.accuracy_avg" /></el-col>
      <el-col :span="6"><el-statistic title="稳定性失败率(D)%" :value="overview.stability_fail_rate" /></el-col>
      <el-col :span="6"><el-statistic title="可解释性命中率(B)%" :value="overview.explainability_citation_rate" /></el-col>
      <el-col :span="6"><el-statistic title="性能P95毫秒(C)" :value="overview.performance_p95_ms" /></el-col>
    </el-row>

    <el-alert type="info" :closable="false" style="margin-bottom: 10px">
      当前样本数：{{ overview.sample_size }}，优先级已按 A/D/B/C 设计。
    </el-alert>

    <el-form inline style="margin-bottom: 10px">
      <el-form-item label="报告ID"><el-input-number v-model="reviewForm.report_id" :min="1" /></el-form-item>
      <el-form-item label="准确率(1-5)"><el-input-number v-model="reviewForm.accuracy_score" :min="1" :max="5" /></el-form-item>
      <el-form-item label="可解释性(1-5)"><el-input-number v-model="reviewForm.explainability_score" :min="1" :max="5" /></el-form-item>
      <el-form-item label="备注"><el-input v-model="reviewForm.comment" style="width: 280px" /></el-form-item>
      <el-button type="primary" @click="submitReview">提交评分</el-button>
      <el-button @click="reload">刷新</el-button>
    </el-form>

    <el-table :data="reviews" border size="small" max-height="360">
      <el-table-column prop="id" label="ID" width="70" />
      <el-table-column prop="report_id" label="报告ID" width="90" />
      <el-table-column prop="reviewer" label="评分人" width="120" />
      <el-table-column prop="accuracy_score" label="准确率" width="90" />
      <el-table-column prop="explainability_score" label="可解释性" width="100" />
      <el-table-column prop="comment" label="备注" min-width="180" />
      <el-table-column prop="created_at" label="时间" min-width="180" />
    </el-table>
  </el-card>
</template>

<script setup lang="ts">
import { reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'

import { createQualityReview, getQualityOverview, listQualityReviews } from '../api/quality'

const overview = reactive({
  accuracy_avg: 0,
  stability_fail_rate: 0,
  explainability_citation_rate: 0,
  performance_p95_ms: 0,
  sample_size: 0,
})

const reviews = ref<any[]>([])
const reviewForm = reactive({
  report_id: 1,
  accuracy_score: 4,
  explainability_score: 4,
  comment: '',
})

async function reload() {
  const [{ data: o }, { data: r }] = await Promise.all([getQualityOverview(), listQualityReviews()])
  Object.assign(overview, o)
  reviews.value = r
}

async function submitReview() {
  try {
    await createQualityReview(reviewForm)
    ElMessage.success('评分已提交')
    await reload()
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '提交失败')
  }
}

reload()
</script>
