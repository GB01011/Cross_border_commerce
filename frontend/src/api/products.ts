import http from './http'

export type ProductStatus = 'draft' | 'active' | 'inactive'
export type ProductStatusFilter = 'all' | ProductStatus

export interface ProductItem {
  id: number
  sku_code: string
  title_zh: string
  title_en?: string | null
  price: number
  currency: 'CNY' | 'USD'
  stock: number
  status: ProductStatus
  main_image_url?: string | null
  image_urls?: string[] | null
  description?: string | null
  created_at: string
  updated_at: string
}

export interface ProductListResponse {
  items: ProductItem[]
  total: number
  page: number
  size: number
}

export interface ProductPayload {
  sku_code: string
  title_zh: string
  title_en?: string | null
  price: number
  currency: 'CNY' | 'USD'
  stock: number
  status: ProductStatus
  main_image_url?: string | null
  image_urls?: string[] | null
  description?: string | null
}

export interface ImportResponse {
  created_count: number
  failed_rows: string[]
  failed_file_url?: string | null
}

export interface ImportPreviewResponse {
  headers: string[]
  sample_rows: Record<string, any>[]
  suggested_mapping: Record<string, string>
}

export function getProducts(params: { page: number; size: number; search?: string; status: ProductStatusFilter }) {
  return http.get<ProductListResponse>('/products', { params })
}

export function createProduct(payload: ProductPayload) {
  return http.post<ProductItem>('/products', payload)
}

export function updateProduct(id: number, payload: Partial<ProductPayload>) {
  return http.put<ProductItem>(`/products/${id}`, payload)
}

export function deleteProduct(id: number) {
  return http.delete(`/products/${id}`)
}

export function uploadProductImage(file: File) {
  const formData = new FormData()
  formData.append('file', file)
  return http.post<{ file_url: string }>('/products/upload-image', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
}

export function importProducts(file: File) {
  const formData = new FormData()
  formData.append('file', file)
  return http.post<ImportResponse>('/products/import', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
}

export function previewImportProducts(file: File) {
  const formData = new FormData()
  formData.append('file', file)
  return http.post<ImportPreviewResponse>('/products/import/preview', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
}

export function commitImportProducts(file: File, mapping: Record<string, string>) {
  const formData = new FormData()
  formData.append('file', file)
  formData.append('mapping_json', JSON.stringify(mapping))
  return http.post<ImportResponse>('/products/import/commit', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
}

export interface ImportTemplateItem {
  id: number
  name: string
  mapping: Record<string, string>
  created_at: string
  updated_at: string
}

export function listImportTemplates() {
  return http.get<ImportTemplateItem[]>('/products/import/templates')
}

export function saveImportTemplate(payload: { name: string; mapping: Record<string, string> }) {
  return http.post<ImportTemplateItem>('/products/import/templates', payload)
}
