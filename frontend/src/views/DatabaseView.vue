<template>
  <div>
    <el-card>
      <template #header>
        <div style="display: flex; justify-content: space-between; align-items: center">
          <span>数据库中心</span>
          <el-radio-group v-model="section" @change="onSectionChange">
            <el-radio-button label="company">公司数据</el-radio-button>
            <el-radio-button label="crawled">爬取之后的数据</el-radio-button>
            <el-radio-button label="other">其他</el-radio-button>
          </el-radio-group>
        </div>
      </template>

      <div v-if="section === 'company' || section === 'other'">
        <div style="display: flex; gap: 12px; margin-bottom: 12px; align-items: center">
          <el-upload :show-file-list="true" :auto-upload="false" :limit="1" :on-change="onAssetFileChange">
            <el-button type="primary">选择文件</el-button>
          </el-upload>
          <el-input v-model="assetNote" placeholder="备注（可选）" style="max-width: 300px" />
          <el-button :disabled="!assetFile" :loading="assetUploading" @click="uploadAsset">上传</el-button>
        </div>

        <el-table :data="assets" border v-loading="assetsLoading">
          <el-table-column prop="file_name" label="文件名" min-width="220" />
          <el-table-column prop="file_type" label="类型" min-width="120" />
          <el-table-column label="大小(KB)" width="110">
            <template #default="{ row }">{{ (row.file_size / 1024).toFixed(2) }}</template>
          </el-table-column>
          <el-table-column prop="created_at" label="上传时间" min-width="180" />
          <el-table-column label="访问" width="120">
            <template #default="{ row }">
              <el-link :href="row.file_url" target="_blank" type="primary">打开</el-link>
            </template>
          </el-table-column>
        </el-table>

        <div style="display: flex; justify-content: flex-end; margin-top: 12px">
          <el-pagination
            background
            layout="prev, pager, next, total"
            :total="assetPager.total"
            :page-size="assetPager.size"
            :current-page="assetPager.page"
            @current-change="loadAssets"
          />
        </div>
      </div>

      <div v-else>
        <div style="display: flex; gap: 12px; margin-bottom: 12px; align-items: center; flex-wrap: wrap">
          <el-select v-model="crawledScope" style="width: 180px" @change="loadCrawled(1)">
            <el-option label="抓取的全部数据" value="all" />
            <el-option label="最新爬取的数据" value="latest" />
          </el-select>
          <el-select v-model="selectedTaskId" clearable placeholder="按任务过滤（可选）" style="width: 240px" @change="loadCrawled(1)">
            <el-option v-for="task in taskOptions" :key="task.id" :label="`${task.id} - ${task.name}`" :value="task.id" />
          </el-select>
          <el-button @click="loadCrawled(1)">刷新</el-button>
        </div>

        <el-table :data="crawled" border v-loading="crawledLoading">
          <el-table-column prop="captured_at" label="爬取时间" min-width="180" />
          <el-table-column prop="task_id" label="任务ID" width="90" />
          <el-table-column prop="run_id" label="RunID" width="90" />
          <el-table-column prop="asin" label="ASIN" min-width="140" />
          <el-table-column prop="title" label="标题" min-width="240" />
          <el-table-column label="价格" width="100">
            <template #default="{ row }">{{ row.price ?? '-' }}</template>
          </el-table-column>
          <el-table-column label="评分" width="90">
            <template #default="{ row }">{{ row.rating ?? '-' }}</template>
          </el-table-column>
          <el-table-column label="评论数" width="90">
            <template #default="{ row }">{{ row.review_count ?? '-' }}</template>
          </el-table-column>
          <el-table-column label="来源" width="120">
            <template #default="{ row }">
              <el-link v-if="row.source_url" :href="row.source_url" target="_blank" type="primary">跳转</el-link>
              <span v-else>-</span>
            </template>
          </el-table-column>
        </el-table>

        <div style="display: flex; justify-content: flex-end; margin-top: 12px">
          <el-pagination
            background
            layout="prev, pager, next, total"
            :total="crawledPager.total"
            :page-size="crawledPager.size"
            :current-page="crawledPager.page"
            @current-change="loadCrawled"
          />
        </div>
      </div>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import { listCompetitorTasks } from '../api/competitors'
import { listCrawledData, listDataAssets, uploadDataAsset, type CrawledDataItem, type DataAssetItem } from '../api/database'

type SectionType = 'company' | 'crawled' | 'other'

const route = useRoute()
const router = useRouter()

const section = ref<SectionType>((route.params.section as SectionType) || 'company')

const assetsLoading = ref(false)
const assetUploading = ref(false)
const assets = ref<DataAssetItem[]>([])
const assetFile = ref<File | null>(null)
const assetNote = ref('')
const assetPager = reactive({ page: 1, size: 20, total: 0 })

const crawledLoading = ref(false)
const crawled = ref<CrawledDataItem[]>([])
const crawledScope = ref<'all' | 'latest'>('all')
const selectedTaskId = ref<number | undefined>()
const crawledPager = reactive({ page: 1, size: 20, total: 0 })
const taskOptions = ref<Array<{ id: number; name: string }>>([])

function onSectionChange(value: SectionType) {
  router.push(`/database/${value}`)
  if (value === 'crawled') {
    loadTaskOptions()
    loadCrawled(1)
    return
  }
  loadAssets(1)
}

function onAssetFileChange(uploadFile: any) {
  assetFile.value = uploadFile.raw || null
}

async function loadAssets(page = assetPager.page) {
  if (section.value === 'crawled') return
  assetsLoading.value = true
  try {
    assetPager.page = page
    const { data } = await listDataAssets({
      category: section.value as 'company' | 'other',
      page: assetPager.page,
      size: assetPager.size,
    })
    assets.value = data.items
    assetPager.total = data.total
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '数据加载失败')
  } finally {
    assetsLoading.value = false
  }
}

async function uploadAsset() {
  if (!assetFile.value) {
    ElMessage.warning('请先选择文件')
    return
  }
  assetUploading.value = true
  try {
    await uploadDataAsset({
      category: section.value as 'company' | 'other',
      file: assetFile.value,
      note: assetNote.value || undefined,
    })
    ElMessage.success('上传成功')
    assetFile.value = null
    assetNote.value = ''
    await loadAssets(1)
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '上传失败')
  } finally {
    assetUploading.value = false
  }
}

async function loadTaskOptions() {
  try {
    const { data } = await listCompetitorTasks()
    taskOptions.value = data.items.map((item) => ({ id: item.id, name: item.name }))
  } catch {
    taskOptions.value = []
  }
}

async function loadCrawled(page = crawledPager.page) {
  if (section.value !== 'crawled') return
  crawledLoading.value = true
  try {
    crawledPager.page = page
    const { data } = await listCrawledData({
      scope: crawledScope.value,
      task_id: selectedTaskId.value,
      page: crawledPager.page,
      size: crawledPager.size,
    })
    crawled.value = data.items
    crawledPager.total = data.total
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '爬取数据加载失败')
  } finally {
    crawledLoading.value = false
  }
}

if (section.value === 'crawled') {
  loadTaskOptions()
  loadCrawled(1)
} else {
  loadAssets(1)
}

watch(
  () => route.params.section,
  (value) => {
    const next = (value as SectionType) || 'company'
    section.value = next
    if (next === 'crawled') {
      loadTaskOptions()
      loadCrawled(1)
      return
    }
    loadAssets(1)
  },
)
</script>
