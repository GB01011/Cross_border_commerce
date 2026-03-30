import http from './http'

export interface DataAssetItem {
  id: number
  category: 'company' | 'other'
  file_name: string
  file_url: string
  file_type?: string | null
  file_size: number
  note?: string | null
  created_at: string
}

export interface CrawledDataItem {
  snapshot_id: string
  task_id: number
  run_id: number
  platform: string
  captured_at: string
  asin?: string | null
  title?: string | null
  price?: number | null
  rating?: number | null
  review_count?: number | null
  main_image?: string | null
  category?: string | null
  source_url?: string | null
}

export function uploadDataAsset(payload: { category: 'company' | 'other'; file: File; note?: string }) {
  const formData = new FormData()
  formData.append('category', payload.category)
  formData.append('file', payload.file)
  if (payload.note) formData.append('note', payload.note)
  return http.post<DataAssetItem>('/database/assets/upload', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
}

export function listDataAssets(params: { category: 'company' | 'other'; page: number; size: number }) {
  return http.get<{ items: DataAssetItem[]; total: number; page: number; size: number }>('/database/assets', {
    params,
  })
}

export function listCrawledData(params: { scope: 'all' | 'latest'; page: number; size: number; task_id?: number }) {
  return http.get<{ items: CrawledDataItem[]; total: number; page: number; size: number }>('/competitors/crawled', {
    params,
  })
}
