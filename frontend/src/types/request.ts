// 请求相关的类型定义

export interface NetworkRequest {
  id: string
  method: string
  url: string
  domain: string
  path: string
  headers: Record<string, string>
  request_body: string
  request_body_kind?: 'text' | 'binary' | string
  request_content_type?: string
  request_body_size?: number
  request_body_truncated?: boolean
  request_body_available?: boolean
  response_status?: number
  response_headers?: Record<string, any>
  response_body?: string
  response_body_truncated?: boolean
  response_body_available?: boolean
  response_body_kind?: 'text' | 'image' | string
  response_content_type?: string
  response_body_size?: number
  response_image_data_url?: string
  response_image_preview_url?: string
  response_image_preview_skipped?: boolean
  response_image_preview_reason?: string
  resolved_ip?: string
  remote_ip?: string
  server_ip?: string
  client_ip?: string
  client_address?: string
  client_addr?: string
  remote_address?: string
  server_address?: string
  upstream_address?: string
  source_address?: string
  host?: string
  authority?: string
  server_name?: string
  protocol?: string
  scheme?: string
  tls_established?: boolean
  tls_version?: string
  cipher_suite?: string
  alpn?: string
  sni?: string
  response_time?: number
  request_start_timestamp?: number
  request_end_timestamp?: number
  response_start_timestamp?: number
  response_end_timestamp?: number
  server_start_timestamp?: number
  server_tcp_setup_timestamp?: number
  server_tls_setup_timestamp?: number
  dns_start_timestamp?: number
  dns_end_timestamp?: number
  dns_ms?: number
  connect_ms?: number
  tls_ms?: number
  request_ms?: number
  wait_ms?: number
  response_ms?: number
  timings?: Record<string, unknown>
  timestamp: number
  status: 'pending' | 'completed' | 'error'
  source?: string
  replayed_from?: string
  replay_original_url?: string
  replay_error?: string
}

export interface RequestStats {
  total: number
  completed: number
  pending: number
  error: number
}

export interface MockRule {
  id?: number
  name: string
  method: string
  url_pattern: string
  response_status: number
  response_headers: Record<string, string>
  response_body: string
  delay_ms: number
  is_enabled: boolean
}

export interface ProxyConfig {
  host: string
  port: number
}

export interface SystemProxyStatus {
  isActive: boolean
  lastUpdate?: string
  currentProxy?: string
  system?: string
}

export type MethodType = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE' | 'HEAD' | 'OPTIONS'

// 筛选条件接口
export interface FilterOptions {
  searchKeyword: string
  filterMethod: string
}

// 导出数据格式
export interface ExportRequestData {
  url: string
  method: string
  status: number | string
  domain: string
  timestamp: number
  response_time?: number
}
