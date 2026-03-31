import http from './http'

export interface RagModelResponse {
  selected_model: string
  models: string[]
}

export interface RagSession {
  id: number
  title: string
  scope_mode: 'files_only' | 'hybrid'
  selected_model: string
  status: string
  total_files: number
  profit_config_json?: { field_mapping: Record<string, string>; terms: Record<string, number> } | null
  profit_config_source?: string | null
  created_at: string
  updated_at: string
  last_active_at: string
}

export interface RagFile {
  id: number
  session_id: number
  filename: string
  file_type: string
  file_size: number
  status: string
  created_at: string
}

export interface RagMessage {
  id: number
  session_id: number
  role: 'user' | 'assistant'
  content: string
  citations?: Array<{
    file_id?: number
    file_name: string
    chunk_index?: number
    score?: number
    excerpt: string
  }> | null
  trace_payload?: Record<string, any> | null
  model_name?: string | null
  duration_ms?: number | null
  created_at: string
}

export function listRagModels() {
  return http.get<RagModelResponse>('/rag/models')
}

export function createRagSession(payload: {
  title?: string
  scope_mode: 'files_only' | 'hybrid'
  selected_model: string
}) {
  return http.post<RagSession>('/rag/sessions', payload)
}

export function listRagSessions() {
  return http.get<RagSession[]>('/rag/sessions')
}

export function getRagSession(sessionId: number) {
  return http.get<RagSession>(`/rag/sessions/${sessionId}`)
}

export function renameRagSession(sessionId: number, title: string) {
  return http.put<RagSession>(`/rag/sessions/${sessionId}/rename`, { title })
}

export function stopRagSession(sessionId: number) {
  return http.post<{ session_id: number; status: string }>(`/rag/sessions/${sessionId}/stop`)
}

export function retryRagSession(sessionId: number) {
  return http.post<{ session_id: number; status: string }>(`/rag/sessions/${sessionId}/retry`)
}

export function deleteRagSession(sessionId: number) {
  return http.delete<{ session_id: number; status: string }>(`/rag/sessions/${sessionId}`)
}

export function listRagFiles(sessionId: number) {
  return http.get<RagFile[]>(`/rag/sessions/${sessionId}/files`)
}

export function uploadRagFiles(sessionId: number, files: File[]) {
  const formData = new FormData()
  files.forEach((file) => formData.append('files', file))
  return http.post<RagFile[]>(`/rag/sessions/${sessionId}/files`, formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: 10 * 60 * 1000,
  })
}

export function askRag(
  sessionId: number,
  payload: {
    question: string
    analysis_mode?: 'general' | 'product_insight' | 'sales_ads' | 'profit' | 'compliance'
  },
) {
  return http.post<{
    session_id: number
    answer: string
    model_name: string
    elapsed_ms: number
    citations: Array<{ file_id?: number; file_name: string; chunk_index?: number; score?: number; excerpt: string }>
    trace_payload?: Record<string, any> | null
  }>(`/rag/sessions/${sessionId}/ask`, payload, { timeout: 6 * 60 * 1000 })
}

export function listRagMessages(sessionId: number) {
  return http.get<RagMessage[]>(`/rag/sessions/${sessionId}/messages`)
}

export function exportRagReport(sessionId: number, format: 'excel' | 'word') {
  return http.post<{ file_url: string; format: 'excel' | 'word' }>(`/rag/sessions/${sessionId}/export?export_format=${format}`)
}

export function getProfitConfig(sessionId: number) {
  return http.get<{ session_id: number; config: { field_mapping: Record<string, string>; terms: Record<string, number> }; source: string }>(
    `/rag/sessions/${sessionId}/profit-config`,
  )
}

export function saveProfitConfig(
  sessionId: number,
  payload: { field_mapping: Record<string, string>; terms: Record<string, number> },
) {
  return http.put<{ session_id: number; config: { field_mapping: Record<string, string>; terms: Record<string, number> }; source: string }>(
    `/rag/sessions/${sessionId}/profit-config`,
    payload,
  )
}

export function uploadProfitConfig(sessionId: number, file: File) {
  const formData = new FormData()
  formData.append('file', file)
  return http.post<{ session_id: number; config: { field_mapping: Record<string, string>; terms: Record<string, number> }; source: string }>(
    `/rag/sessions/${sessionId}/profit-config/upload`,
    formData,
    { headers: { 'Content-Type': 'multipart/form-data' } },
  )
}
