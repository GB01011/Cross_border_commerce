<template>
  <el-card>
    <template #header>
      <div style="display: flex; justify-content: space-between; align-items: center">
        <span>图搜图与多模态（第六批）</span>
        <div style="display: flex; gap: 8px">
          <el-button :loading="diagLoading" @click="loadDiagnostics">刷新诊断</el-button>
          <el-button :loading="rebuildLoading" @click="rebuild">执行索引</el-button>
        </div>
      </div>
    </template>

    <el-alert type="info" :closable="false" style="margin-bottom: 12px">
      先为产品主图建立 CLIP 向量索引，再上传查询图进行相似检索。
    </el-alert>

    <el-form inline style="margin-bottom: 10px">
      <el-form-item label="索引模式">
        <el-select v-model="rebuildMode" style="width: 140px">
          <el-option label="全量(all)" value="all" />
          <el-option label="缺失(missing)" value="missing" />
          <el-option label="变更(changed)" value="changed" />
        </el-select>
      </el-form-item>
      <el-form-item label="限制数量">
        <el-input-number v-model="rebuildLimit" :min="0" :max="5000" />
      </el-form-item>
      <el-form-item label="产品ID列表">
        <el-input v-model="rebuildIdsText" placeholder="仅changed可选，示例: 1,2,3" style="width: 280px" />
      </el-form-item>
    </el-form>

    <el-form inline style="margin-bottom: 10px">
      <el-form-item label="查询图片">
        <el-upload :auto-upload="false" :limit="1" :show-file-list="true" :on-change="onFileChange" accept=".jpg,.jpeg,.png,.webp">
          <el-button type="primary">选择图片</el-button>
        </el-upload>
      </el-form-item>
      <el-form-item label="TopK">
        <el-input-number v-model="topK" :min="1" :max="50" />
      </el-form-item>
      <el-form-item label="偏移量">
        <el-input-number v-model="offset" :min="0" :max="10000" />
      </el-form-item>
      <el-form-item label="阈值">
        <el-input-number v-model="threshold" :min="-1" :max="1" :step="0.05" />
      </el-form-item>
      <el-form-item>
        <el-button type="success" :loading="searchLoading" :disabled="!queryFile" @click="search">开始检索</el-button>
      </el-form-item>
    </el-form>

    <el-descriptions :column="4" border style="margin-bottom: 12px" v-if="diagnostics">
      <el-descriptions-item label="模型就绪">{{ diagnostics.open_clip_ready ? '是' : '否' }}</el-descriptions-item>
      <el-descriptions-item label="模型名">{{ diagnostics.model_name }}</el-descriptions-item>
      <el-descriptions-item label="索引条数">{{ diagnostics.indexed_count }}</el-descriptions-item>
      <el-descriptions-item label="缓存大小">{{ diagnostics.query_cache_size }}</el-descriptions-item>
    </el-descriptions>

    <el-descriptions :column="4" border style="margin-bottom: 12px" v-if="stats">
      <el-descriptions-item label="模式">{{ stats.mode }}</el-descriptions-item>
      <el-descriptions-item label="产品总数">{{ stats.total_products }}</el-descriptions-item>
      <el-descriptions-item label="处理数量">{{ stats.processed }}</el-descriptions-item>
      <el-descriptions-item label="已索引">{{ stats.indexed }}</el-descriptions-item>
      <el-descriptions-item label="跳过">{{ stats.skipped }}</el-descriptions-item>
      <el-descriptions-item label="失败">{{ stats.failed }}</el-descriptions-item>
    </el-descriptions>

    <el-descriptions :column="5" border style="margin-bottom: 12px" v-if="searchMeta">
      <el-descriptions-item label="命中条数">{{ searchMeta.count }}</el-descriptions-item>
      <el-descriptions-item label="候选总数">{{ searchMeta.total_candidates }}</el-descriptions-item>
      <el-descriptions-item label="偏移量">{{ searchMeta.offset }}</el-descriptions-item>
      <el-descriptions-item label="缓存命中">{{ searchMeta.cache_hit ? '是' : '否' }}</el-descriptions-item>
      <el-descriptions-item label="耗时(ms)">{{ searchMeta.elapsed_ms }}</el-descriptions-item>
    </el-descriptions>

    <el-table :data="results" border>
      <el-table-column label="主图" width="110">
        <template #default="{ row }">
          <el-image v-if="row.image_url" :src="row.image_url" style="width: 56px; height: 56px" fit="cover" />
          <span v-else>-</span>
        </template>
      </el-table-column>
      <el-table-column prop="product_id" label="产品ID" width="100" />
      <el-table-column prop="sku_code" label="SKU" width="150" />
      <el-table-column prop="title_zh" label="标题" min-width="260" />
      <el-table-column prop="similarity" label="相似度" width="130" />
    </el-table>
  </el-card>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { ElMessage, type UploadFile } from 'element-plus'

import {
  fetchMultimodalDiagnostics,
  rebuildImageIndex,
  searchSimilarImage,
  type MultimodalDiagnosticsResponse,
  type RebuildImageIndexResponse,
  type SearchSimilarImageResponse,
  type SimilarImageItem,
} from '../api/multimodal'

const rebuildLoading = ref(false)
const diagLoading = ref(false)
const searchLoading = ref(false)
const queryFile = ref<File | null>(null)
const rebuildMode = ref<'all' | 'missing' | 'changed'>('missing')
const rebuildLimit = ref<number>(0)
const rebuildIdsText = ref('')
const topK = ref(8)
const offset = ref(0)
const threshold = ref(0.2)
const results = ref<SimilarImageItem[]>([])
const stats = ref<RebuildImageIndexResponse | null>(null)
const diagnostics = ref<MultimodalDiagnosticsResponse | null>(null)
const searchMeta = ref<SearchSimilarImageResponse | null>(null)

function onFileChange(file: UploadFile) {
  queryFile.value = (file.raw as File) || null
}

async function rebuild() {
  rebuildLoading.value = true
  try {
    const parsedIds = rebuildIdsText.value
      .split(',')
      .map((x) => Number(x.trim()))
      .filter((x) => Number.isInteger(x) && x > 0)

    const { data } = await rebuildImageIndex({
      limit: rebuildLimit.value > 0 ? rebuildLimit.value : undefined,
      mode: rebuildMode.value,
      product_ids: parsedIds.length ? parsedIds : undefined,
    })
    stats.value = data
    if (data.failed > 0 && data.errors?.length) {
      ElMessage.warning(`索引完成，但有 ${data.failed} 条失败，示例: ${data.errors[0]}`)
    } else {
      ElMessage.success(`索引完成，处理 ${data.processed} 条，新增/更新 ${data.indexed} 条`)
    }
    await loadDiagnostics()
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '重建索引失败')
  } finally {
    rebuildLoading.value = false
  }
}

async function loadDiagnostics() {
  diagLoading.value = true
  try {
    const { data } = await fetchMultimodalDiagnostics()
    diagnostics.value = data
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '加载诊断失败')
  } finally {
    diagLoading.value = false
  }
}

async function search() {
  if (!queryFile.value) {
    ElMessage.warning('请先选择查询图片')
    return
  }
  searchLoading.value = true
  try {
    const { data } = await searchSimilarImage({
      image: queryFile.value,
      top_k: topK.value,
      offset: offset.value,
      threshold: threshold.value,
    })
    searchMeta.value = data
    results.value = data.items || []
    ElMessage.success(`检索完成，命中 ${data.count} 条`)
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '图片检索失败')
  } finally {
    searchLoading.value = false
  }
}

void loadDiagnostics()
</script>
