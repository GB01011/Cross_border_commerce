import http from './http'

export interface SimilarImageItem {
  product_id: number
  sku_code: string
  title_zh: string
  image_url?: string | null
  similarity: number
}

export interface RebuildImageIndexPayload {
  limit?: number
  mode?: 'all' | 'missing' | 'changed'
  product_ids?: number[]
}

export interface RebuildImageIndexResponse {
  mode: string
  total_products: number
  processed: number
  indexed: number
  skipped: number
  failed: number
  errors: string[]
}

export interface SearchSimilarImagePayload {
  image: File
  top_k?: number
  offset?: number
  threshold?: number
}

export interface SearchSimilarImageResponse {
  top_k: number
  offset: number
  threshold: number
  count: number
  total_candidates: number
  cache_hit: boolean
  elapsed_ms: number
  items: SimilarImageItem[]
}

export interface MultimodalDiagnosticsResponse {
  open_clip_ready: boolean
  indexed_count: number
  model_name: string
  pretrained_name: string
  query_cache_size: number
}

export function rebuildImageIndex(payload: RebuildImageIndexPayload = {}) {
  const form = new FormData()
  if (typeof payload.limit === 'number' && payload.limit > 0) {
    form.append('limit', String(payload.limit))
  }
  if (payload.mode) {
    form.append('mode', payload.mode)
  }
  if (payload.product_ids?.length) {
    form.append('product_ids', payload.product_ids.join(','))
  }
  return http.post<RebuildImageIndexResponse>('/multimodal/index/rebuild', form)
}

export function upsertImageIndex(productIds: number[]) {
  const form = new FormData()
  form.append('product_ids', productIds.join(','))
  return http.post<RebuildImageIndexResponse>('/multimodal/index/upsert', form)
}

export function fetchMultimodalDiagnostics() {
  return http.get<MultimodalDiagnosticsResponse>('/multimodal/diagnostics')
}

export function searchSimilarImage(payload: SearchSimilarImagePayload) {
  const form = new FormData()
  form.append('image', payload.image)
  if (typeof payload.top_k === 'number') {
    form.append('top_k', String(payload.top_k))
  }
  if (typeof payload.offset === 'number' && payload.offset >= 0) {
    form.append('offset', String(payload.offset))
  }
  if (typeof payload.threshold === 'number') {
    form.append('threshold', String(payload.threshold))
  }
  return http.post<SearchSimilarImageResponse>('/multimodal/search-image', form)
}
