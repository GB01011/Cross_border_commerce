import http from './http'

export interface LoginPayload {
  username: string
  password: string
}

export interface LoginResponse {
  access_token: string
  token_type: string
  username: string
  role: string
}

export function login(payload: LoginPayload) {
  return http.post<LoginResponse>('/auth/login', payload)
}

export function listUsers() {
  return http.get<Array<{ id: number; username: string; role: string; enabled: boolean }>>('/auth/users')
}

export function createUser(payload: { username: string; password: string; role: string }) {
  return http.post<{ id: number; username: string; role: string; enabled: boolean }>('/auth/users', payload)
}

export function updateUser(userId: number, payload: { password?: string; role?: string; enabled?: boolean }) {
  return http.put<{ id: number; username: string; role: string; enabled: boolean }>(`/auth/users/${userId}`, payload)
}
