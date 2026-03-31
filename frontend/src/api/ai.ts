import http from './http'

export type AITargetField = 'title_zh_opt' | 'title_en' | 'bullet_points' | 'description' | 'seo_keywords'

export interface AIModelResponse {
  selected_model: string
  models: string[]
}

export interface AIGenerateRequest {
  product_id: number
  model_name?: string
  language: 'zh-en'
  length_mode: 'short' | 'standard'
  target_fields: AITargetField[]
}

export interface AIGenerateResult {
  title_zh_opt?: string | null
  title_en?: string | null
  bullet_points?: string[] | null
  description?: string | null
  seo_keywords?: string[] | null
}

export interface AITask {
  id: number
  product_id: number
  model_name: string
  language: string
  length_mode: string
  target_fields: string[]
  status: string
  stage_logs?: Array<{ ts: string; stage: string; message: string }> | null
  result_payload?: Record<string, any> | null
  error_message?: string | null
  created_at: string
  started_at?: string | null
  ended_at?: string | null
}

export function listAIModels() {
  return http.get<AIModelResponse>('/ai/models')
}

export function selectAIModel(model_name: string) {
  return http.put<AIModelResponse>('/ai/models/select', { model_name })
}

export function generateAISync(payload: AIGenerateRequest) {
  return http.post<AIGenerateResult>('/ai/generate-sync', payload)
}

export function generateAIAsync(payload: AIGenerateRequest) {
  return http.post<AITask>('/ai/generate-async', payload)
}

export function getAITask(taskId: number) {
  return http.get<AITask>(`/ai/tasks/${taskId}`)
}

export function applyAITask(taskId: number) {
  return http.post<{ task_id: number; product_id: number; updated_fields: string[] }>(`/ai/tasks/${taskId}/apply`)
}
