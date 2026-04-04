import http from './http'

export function getQualityOverview() {
  return http.get<{
    accuracy_avg: number
    stability_fail_rate: number
    explainability_citation_rate: number
    performance_p95_ms: number
    sample_size: number
  }>('/quality/overview')
}

export function listQualityReviews() {
  return http.get<
    Array<{
      id: number
      report_id: number
      reviewer: string
      accuracy_score: number
      explainability_score: number
      comment?: string | null
      created_at: string
    }>
  >('/quality/reviews')
}

export function createQualityReview(payload: {
  report_id: number
  accuracy_score: number
  explainability_score: number
  comment?: string
}) {
  return http.post('/quality/reviews', payload)
}
