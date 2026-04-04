import http from './http'

export interface LoraModelProfile {
  id: number
  profile_name: string
  base_model: string
  dataset_name: string
  status: string
  adapter_path?: string | null
  metrics_json?: Record<string, any> | null
  created_by: string
  created_at: string
  updated_at: string
}

export interface LoraTrainTask {
  id: number
  profile_name: string
  base_model: string
  dataset_name: string
  epochs: number
  batch_size: number
  learning_rate: number
  status: string
  progress: number
  queue_mode?: string | null
  stage_logs?: Array<{ ts: string; stage: string; message: string }> | null
  result_payload?: Record<string, any> | null
  error_message?: string | null
  created_by: string
  created_at: string
  started_at?: string | null
  ended_at?: string | null
}

export interface ModelTuningOverview {
  selected_model: string
  models: string[]
  profiles: LoraModelProfile[]
}

export function getModelTuningOverview() {
  return http.get<ModelTuningOverview>('/model-tuning/overview')
}

export function selectServingModel(model_name: string) {
  return http.put<ModelTuningOverview>('/model-tuning/models/select', { model_name })
}

export function listLoraTrainTasks() {
  return http.get<LoraTrainTask[]>('/model-tuning/train-tasks')
}

export function getLoraTrainTask(taskId: number) {
  return http.get<LoraTrainTask>(`/model-tuning/train-tasks/${taskId}`)
}

export function createLoraTrainTask(payload: {
  profile_name: string
  base_model: string
  dataset_name: string
  epochs: number
  batch_size: number
  learning_rate: number
}) {
  return http.post<LoraTrainTask>('/model-tuning/train-tasks', payload)
}
