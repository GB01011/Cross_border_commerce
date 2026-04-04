import http from './http'

export interface AgentWorkflowTask {
  id: number
  competitor_task_id: number
  product_id: number
  model_name: string
  question?: string | null
  status: 'queued' | 'running' | 'success' | 'failed'
  progress: number
  stage_logs?: Array<{ ts: string; stage: string; message: string }> | null
  result_payload?: Record<string, any> | null
  error_message?: string | null
  created_at: string
  started_at?: string | null
  ended_at?: string | null
}

export function createAgentWorkflowTask(payload: {
  competitor_task_id: number
  product_id: number
  model_name?: string
  question?: string
  report_title?: string
  report_category?: string
}) {
  return http.post<AgentWorkflowTask>('/agent-workflow/tasks', payload)
}

export function listAgentWorkflowTasks() {
  return http.get<AgentWorkflowTask[]>('/agent-workflow/tasks')
}

export function getAgentWorkflowTask(taskId: number) {
  return http.get<AgentWorkflowTask>(`/agent-workflow/tasks/${taskId}`)
}
