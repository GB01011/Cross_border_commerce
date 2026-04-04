import http from './http'

export interface AnalysisReport {
  id: number
  session_id?: number | null
  source_message_id: number
  title: string
  category: string
  summary: string
  structured_json?: Record<string, any> | null
  created_by: string
  created_at: string
  updated_at: string
}

export function createReportFromMessage(payload: { message_id: number; title?: string; category?: string }) {
  return http.post<AnalysisReport>('/reports/from-rag-message', payload)
}

export function listReports(category?: string) {
  const suffix = category ? `?category=${encodeURIComponent(category)}` : ''
  return http.get<AnalysisReport[]>(`/reports${suffix}`)
}

export function getReport(reportId: number) {
  return http.get<AnalysisReport>(`/reports/${reportId}`)
}

export function compareReports(leftId: number, rightId: number) {
  return http.get<{
    left_report_id: number
    right_report_id: number
    added_keys: string[]
    removed_keys: string[]
    changed_keys: string[]
  }>(`/reports/compare/${leftId}/${rightId}`)
}

export function previewReportApply(reportId: number, payload: { product_id: number; mapping?: Record<string, string> }) {
  return http.post<{
    report_id: number
    product_id: number
    changes: Array<{ field_name: string; old_value?: string | null; new_value?: string | null }>
  }>(`/reports/${reportId}/apply-preview`, payload)
}

export function confirmReportApply(reportId: number, payload: { product_id: number; fields?: string[] }) {
  return http.post<{ report_id: number; product_id: number; applied_fields: string[] }>(`/reports/${reportId}/apply-confirm`, payload)
}

export function revertReportApply(reportId: number, productId: number) {
  return http.post<{ report_id: number; product_id: number; applied_fields: string[] }>(
    `/reports/${reportId}/apply-revert?product_id=${productId}`,
  )
}
