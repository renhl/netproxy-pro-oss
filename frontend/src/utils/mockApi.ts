import request from './request'
import { API_CONFIG } from '@/config/api'
import { AI_REQUEST_CONFIG } from '@/utils/aiApi'

export interface MockRule {
  id?: number
  project_id?: number
  name: string
  description?: string
  method: string
  url_pattern: string
  
  // 请求Mock配置
  mock_request_headers?: Record<string, any>
  mock_request_params?: Record<string, any>
  mock_request_body?: string
  
  // 响应Mock配置
  mock_type?: string
  mock_response_status: number
  mock_response_headers?: Record<string, any>
  mock_response_params?: Record<string, any>
  mock_response_body?: string
  
  // 原始请求信息
  original_request_headers?: Record<string, any>
  original_request_body?: string
  original_response_headers?: Record<string, any>
  original_response_body?: string
  
  // 高级配置
  delay_ms?: number
  priority?: number
  source?: string
  is_enabled?: boolean | number
  
  // 统计信息
  hit_count?: number
  last_hit_at?: string
  
  // 时间戳
  created_at?: string
  updated_at?: string
}

export interface MockRuleQuery {
  project_id?: number
  method?: string
  enabled?: boolean
  source?: string
  search?: string
  page?: number
  size?: number
}

export interface BatchOperation {
  rule_ids: number[]
  operation: 'enable' | 'disable' | 'delete'
}

export interface CurlImport {
  curl_command: string
  name?: string
  description?: string
}

import type { AIModelChoice } from './aiAccess'

export interface AIGenerate extends AIModelChoice {
  description: string
  generate_type: 'request_params' | 'response_params' | 'both'
  provider_id?: number
  preview_only?: boolean
}

export interface MockStats {
  total: number
  enabled: number
  disabled: number
  sources: Record<string, number>
}

export const mockApi = {
  // 获取 Mock 规则列表
  async getRules(params: MockRuleQuery = {}) {
    const response = await request.get(API_CONFIG.ENDPOINTS.MOCK.RULES, { params })
    return response.data
  },

  // 获取单个 Mock 规则
  async getRule(id: number) {
    const response = await request.get(API_CONFIG.ENDPOINTS.MOCK.RULE_BY_ID(id))
    return response.data
  },

  // 创建 Mock 规则
  async createRule(data: MockRule, options?: { silentError?: boolean }) {
    const config = options?.silentError ? ({ netproxySilentError: true } as any) : undefined
    const response = await request.post(API_CONFIG.ENDPOINTS.MOCK.RULES, data, config)
    return response.data
  },

  // 更新 Mock 规则
  async updateRule(id: number, data: Partial<MockRule>, options?: { silentError?: boolean }) {
    const config = options?.silentError ? ({ netproxySilentError: true } as any) : undefined
    const response = await request.put(API_CONFIG.ENDPOINTS.MOCK.RULE_BY_ID(id), data, config)
    if (response.data?.success === false) throw new Error(response.data.message || 'Mock 规则更新失败')
    return response.data
  },

  // 删除 Mock 规则
  async deleteRule(id: number) {
    const response = await request.delete(API_CONFIG.ENDPOINTS.MOCK.RULE_BY_ID(id))
    return response.data
  },

  // 批量操作
  async batchOperation(data: BatchOperation) {
    const response = await request.post(API_CONFIG.ENDPOINTS.MOCK.BATCH_OPERATION, data)
    return response.data
  },

  // 从监控创建规则
  async createRuleFromMonitor(requestId: number, name: string, description?: string) {
    const response = await request.post(API_CONFIG.ENDPOINTS.MOCK.FROM_MONITOR, {
      request_id: requestId,
      name,
      description
    })
    return response.data
  },

  // 从cURL创建规则
  async createRuleFromCurl(data: CurlImport) {
    const response = await request.post(API_CONFIG.ENDPOINTS.MOCK.FROM_CURL, data)
    return response.data
  },

  // AI 生成 Mock 数据
  async aiGenerate(ruleId: number, data: AIGenerate, signal?: AbortSignal) {
    if (data.preview_only) {
      const capability = await request.get('/mock/ai-capabilities', { ...AI_REQUEST_CONFIG, signal })
      if (capability.data?.data?.preview_only !== true) throw new Error('当前后端不支持无写入预览，请更新后端后重试')
      if ((data.model || data.runtime_id || data.reasoning_effort) && capability.data?.data?.model_selection !== true) throw new Error('当前后端不支持选择模型，请更新完整应用')
    }
    const response = await request.post(API_CONFIG.ENDPOINTS.MOCK.AI_GENERATE(ruleId), data, {
      ...AI_REQUEST_CONFIG,
      signal,
      netproxySilentError: true,
    } as any)
    return response.data
  },

  // 获取统计信息
  async getStats(projectId: number = 1): Promise<MockStats> {
    const response = await request.get(API_CONFIG.ENDPOINTS.MOCK.STATS, {
      params: { project_id: projectId }
    })
    return response.data
  }
}
