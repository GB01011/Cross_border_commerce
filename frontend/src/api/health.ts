import http from './http'

export function getCapabilities() {
  return http.get<{
    status: string
    version: string
    features: {
      reports: boolean
      audit: boolean
      rag_branch: boolean
      rag_context_window: boolean
      auth_users: boolean
    }
  }>('/health/capabilities')
}
