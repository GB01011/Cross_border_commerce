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
  parent_session_id?: number | null
  context_window: number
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
  structured_output?: Record<string, any> | null
  model_name?: string | null
  duration_ms?: number | null
  created_at: string
}

export interface RagAskTask {
  id: number
  session_id: number
  question: string
  analysis_mode: 'general' | 'product_insight' | 'sales_ads' | 'profit' | 'compliance'
  status: 'running' | 'success' | 'failed' | 'stopped'
  progress: number
  stage_logs?: Array<Record<string, any>> | null
  answer?: string | null
  citations?: Array<{ file_id?: number; file_name: string; chunk_index?: number; score?: number; excerpt: string }> | null
  trace_payload?: Record<string, any> | null
  error_message?: string | null
  elapsed_ms?: number | null
  created_at: string
  updated_at: string
}

export interface AnalysisTemplate {
  id: number
  name: string
  category: 'general' | 'product_insight' | 'sales_ads' | 'profit' | 'compliance'
  prompt_prefix: string
  output_schema?: Record<string, any> | null
  enabled: boolean
  created_at: string
  updated_at: string
}

export interface ComplianceRule {
  id: number
  platform: string
  region: string
  rule_code: string
  rule_name: string
  description: string
  keyword_hints?: string[] | null
  enabled: boolean
  created_at: string
  updated_at: string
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

export function updateRagContextWindow(sessionId: number, contextWindow: number) {
  return http.put<RagSession>(`/rag/sessions/${sessionId}/context-window`, { context_window: contextWindow })
}

export function branchRagSession(sessionId: number, payload: { source_message_id: number; title?: string }) {
  return http.post<RagSession>(`/rag/sessions/${sessionId}/branch`, payload)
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
    template_id?: number
    file_ids?: number[]
    file_types?: string[]
    quote_message_ids?: number[]
  },
) {
  return http.post<{
    session_id: number
    answer: string
    model_name: string
    elapsed_ms: number
    citations: Array<{ file_id?: number; file_name: string; chunk_index?: number; score?: number; excerpt: string }>
    trace_payload?: Record<string, any> | null
    structured_output?: Record<string, any> | null
  }>(`/rag/sessions/${sessionId}/ask`, payload, { timeout: 6 * 60 * 1000 })
}

export function askRagAsync(
  sessionId: number,
  payload: {
    question: string
    analysis_mode?: 'general' | 'product_insight' | 'sales_ads' | 'profit' | 'compliance'
    template_id?: number
    file_ids?: number[]
    file_types?: string[]
    quote_message_ids?: number[]
  },
) {
  return http.post<RagAskTask>(`/rag/sessions/${sessionId}/ask-async`, payload)
}

export function getRagAskTask(taskId: number) {
  return http.get<RagAskTask>(`/rag/ask-tasks/${taskId}`)
}

export function stopRagAskTask(taskId: number) {
  return http.post<RagAskTask>(`/rag/ask-tasks/${taskId}/stop`)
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

export function listAnalysisTemplates(category?: string) {
  const suffix = category ? `?category=${encodeURIComponent(category)}` : ''
  return http.get<AnalysisTemplate[]>(`/rag/templates${suffix}`)
}

export function createAnalysisTemplate(payload: {
  name: string
  category: 'general' | 'product_insight' | 'sales_ads' | 'profit' | 'compliance'
  prompt_prefix: string
  output_schema?: Record<string, any> | null
  enabled?: boolean
}) {
  return http.post<AnalysisTemplate>('/rag/templates', payload)
}

export function updateAnalysisTemplate(templateId: number, payload: Partial<Omit<AnalysisTemplate, 'id' | 'created_at' | 'updated_at'>>) {
  return http.put<AnalysisTemplate>(`/rag/templates/${templateId}`, payload)
}

export function deleteAnalysisTemplate(templateId: number) {
  return http.delete<{ id: number; status: string }>(`/rag/templates/${templateId}`)
}

export function listComplianceRules(params?: { platform?: string; region?: string }) {
  const query = new URLSearchParams()
  if (params?.platform) query.set('platform', params.platform)
  if (params?.region) query.set('region', params.region)
  const suffix = query.toString() ? `?${query.toString()}` : ''
  return http.get<ComplianceRule[]>(`/rag/compliance-rules${suffix}`)
}

export function createComplianceRule(payload: {
  platform: string
  region: string
  rule_code: string
  rule_name: string
  description: string
  keyword_hints?: string[]
  enabled?: boolean
}) {
  return http.post<ComplianceRule>('/rag/compliance-rules', payload)
}

export function updateComplianceRule(ruleId: number, payload: Partial<Omit<ComplianceRule, 'id' | 'created_at' | 'updated_at'>>) {
  return http.put<ComplianceRule>(`/rag/compliance-rules/${ruleId}`, payload)
}

export function deleteComplianceRule(ruleId: number) {
  return http.delete<{ id: number; status: string }>(`/rag/compliance-rules/${ruleId}`)
}
