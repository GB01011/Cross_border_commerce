import http from './http'

export interface LoginPayload {
  username: string
  password: string
}

export interface LoginResponse {
  access_token: string
  token_type: string
}

export function login(payload: LoginPayload) {
  return http.post<LoginResponse>('/auth/login', payload)
}
