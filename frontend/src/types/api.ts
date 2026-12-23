// API相关的类型定义

export interface ApiInterface {
  id: number
  project_id?: number
  name: string
  description?: string
  method: string
  url: string
  path: string
  category?: string
  tags?: string[]
  status?: boolean
  is_mock_enabled?: boolean
  request_headers?: Record<string, any>
  request_params?: Record<string, any>
  request_body?: string
  request_body_type?: string
  response_status?: number
  response_headers?: Record<string, any>
  response_body?: string
  created_at?: string
  updated_at?: string
  import_source?: string
  import_file?: string
  import_data?: any
}

// 用于编辑的接口类型（id可选）
export interface EditableApiInterface extends Omit<ApiInterface, 'id'> {
  id?: number
}

export interface Project {
  id: number
  name: string
  description?: string
  created_at?: string
  updated_at?: string
}

export interface Collection {
  id: number
  name: string
  description?: string
  project_id: number
  interfaces?: ApiInterface[]
  import_source?: string
  import_file?: string
  import_data?: any
  created_at?: string
  updated_at?: string
}

export interface GeneratedData {
  request_params?: Record<string, any>
  request_body?: string
  response_body?: string
  response_headers?: Record<string, any>
}
