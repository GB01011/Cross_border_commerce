import http from './http'

export function listAuditLogs(params?: { actor?: string; action?: string; limit?: number }) {
  const query = new URLSearchParams()
  if (params?.actor) query.set('actor', params.actor)
  if (params?.action) query.set('action', params.action)
  if (params?.limit) query.set('limit', String(params.limit))
  const suffix = query.toString() ? `?${query.toString()}` : ''
  return http.get<
    Array<{
      id: number
      actor: string
      action: string
      target_type: string
      target_id: string
      detail_json?: Record<string, any> | null
      created_at: string
    }>
  >(`/audit/logs${suffix}`)
}
