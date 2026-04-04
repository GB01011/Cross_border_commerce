import http from './http'

export interface CompetitorTaskPayload {
  name: string
  platform: 'amazon'
  asin_inputs: string[]
  link_inputs: string[]
  keyword_inputs: string[]
  interval_minutes: number
  max_items: number
  retry_times: number
  use_playwright: boolean
  crawl_engine: 'scrapy' | 'adapter'
}

export interface CompetitorTaskItem extends CompetitorTaskPayload {
  id: number
  is_running: boolean
  scheduler_enabled: boolean
  status: string
  last_run_at?: string | null
  next_run_at?: string | null
  stopped_at?: string | null
  created_at: string
  updated_at: string
}

export interface CompetitorTaskRun {
  id: number
  task_id: number
  status: string
  total_count: number
  success_count: number
  failed_count: number
  message?: string | null
  started_at: string
  ended_at?: string | null
}

export function createCompetitorTask(payload: CompetitorTaskPayload) {
  return http.post<CompetitorTaskItem>('/competitors/tasks', payload)
}

export function listCompetitorTasks() {
  return http.get<{ items: CompetitorTaskItem[]; total: number }>('/competitors/tasks')
}

export function startCompetitorTask(taskId: number) {
  return http.post(`/competitors/tasks/${taskId}/start`)
}

export function stopCompetitorTask(taskId: number) {
  return http.post(`/competitors/tasks/${taskId}/stop`)
}

export function runCompetitorTask(taskId: number) {
  return http.post(`/competitors/tasks/${taskId}/run`)
}

export function listCompetitorRuns(taskId: number) {
  return http.get<CompetitorTaskRun[]>(`/competitors/tasks/${taskId}/runs`)
}
