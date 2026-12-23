import request, { getApiErrorMessage } from '@/utils/request'
import type { AIModelChoice } from './aiAccess'

export type AIProviderType =
  | 'codex'
  | 'openai'
  | 'openrouter'
  | 'deepseek'
  | 'siliconflow'
  | 'groq'
  | 'bailian'
  | 'aliyun'
  | 'moonshot'
  | 'minimax'
  | 'zhipu'
  | 'ollama'
  | 'custom'

export interface AIProviderPreset {
  label: string
  base_url: string
  model: string
  support_level?: string
  capabilities?: {
    chat?: boolean
    json?: boolean
    tools?: boolean
  }
}

export interface LocalCodexProviderDefaults {
  name: string
  provider_type: AIProviderType
  base_url: string
  model: string
  ready: boolean
  status_message: string
}

export interface AIProviderConfig {
  id: number
  name: string
  provider_type: AIProviderType
  base_url: string
  model: string
  enabled: boolean
  is_default: boolean
  temperature: number
  timeout_seconds: number
  has_api_key: boolean
  runtime_id?: string | null
  reasoning_effort?: string | null
  api_key_masked?: string
  diagnostics?: Array<Record<string, string>>
  created_at?: string
  updated_at?: string
}

export interface AIProviderPayload extends Omit<AIModelChoice, 'provider_id'> {
  name?: string
  provider_type?: AIProviderType
  base_url?: string
  api_key?: string
  model?: string
  enabled?: boolean
  is_default?: boolean
  temperature?: number
  timeout_seconds?: number
}

export interface AITestCase {
  id: number
  name: string
  source_type: string
  source_id?: string
  method: string
  url: string
  headers: Record<string, any>
  request_body?: string
  assertions: any[]
  expected: Record<string, any>
  priority: string
  category: string
  status: string
  provider?: Record<string, any>
  raw_case?: Record<string, any>
  last_run_status?: string
  last_run_summary?: string
  last_run_result?: Record<string, any>
  last_run_at?: string
  created_at?: string
  updated_at?: string
  curl?: string
}

export interface AIResultEnvelope<T = any> {
  success: boolean
  data: T
  message?: string
  error?: string
  detail?: string
  provider_error?: string
}

export const AI_REQUEST_CONFIG = { timeout: 240000, netproxySilentError: true } as any
export const AI_TEST_CASE_RUN_REQUEST_CONFIG = {
  ...AI_REQUEST_CONFIG,
  timeout: 50 * 30 * 1000 + 60_000,
} as any
const AI_SILENT_REQUEST_CONFIG = { netproxySilentError: true } as any

const getEnvelopeMessage = (value: any) => {
  if (!value) return ''
  const data = value?.response?.data || value?.data || value
  return data?.provider_error || data?.message || data?.error || data?.detail || value?.message || ''
}

export const getAIErrorMessage = (error: any, fallback = 'AI 请求失败') => {
  return String(getEnvelopeMessage(error) || getApiErrorMessage(error, fallback) || fallback)
}

export const isAIEnvelopeFailure = (result: any) => {
  return Boolean(result && typeof result === 'object' && result.success === false)
}

export const aiApi = {
  async assertWorkbenchSupport(signal?: AbortSignal, modelSelection = false) {
    try {
      const result = await request.get('/ai/capabilities', { ...AI_REQUEST_CONFIG, signal })
      if (result.data?.data?.local_only_provider_id !== 0 || result.data?.data?.reviewed_scenario_context !== true || modelSelection && result.data?.data?.model_selection !== true) throw new Error('unsupported')
    } catch (error) {
      if (signal?.aborted) throw error
      throw new Error('AI 助手需要新版后端。请重启源码后端或安装新版应用；本次尚未调用模型。')
    }
  },

  async getProviderPresets() {
    const res = await request.get('/ai/provider-presets')
    return res.data as AIResultEnvelope<Record<AIProviderType, AIProviderPreset>>
  },

  async getCodexDefaults() {
    const res = await request.get('/ai/codex-defaults')
    return res.data as AIResultEnvelope<LocalCodexProviderDefaults | null>
  },

  async listProviders() {
    const res = await request.get('/ai/providers', AI_SILENT_REQUEST_CONFIG)
    return res.data as AIResultEnvelope<AIProviderConfig[]>
  },

  async createProvider(payload: AIProviderPayload) {
    const res = await request.post('/ai/providers', payload)
    return res.data as AIResultEnvelope<AIProviderConfig>
  },

  async updateProvider(id: number, payload: AIProviderPayload) {
    const res = await request.put(`/ai/providers/${id}`, payload)
    return res.data as AIResultEnvelope<AIProviderConfig>
  },

  async deleteProvider(id: number) {
    const res = await request.delete(`/ai/providers/${id}`)
    return res.data
  },

  async testProvider(id: number) {
    const res = await request.post(`/ai/providers/${id}/test`, undefined, AI_REQUEST_CONFIG)
    return res.data
  },

  async generateTestCases(payload: AIModelChoice & { request: Record<string, any>; provider_id?: number; objective?: string }, signal?: AbortSignal) {
    const res = await request.post('/ai/generate-test-cases', payload, { ...AI_REQUEST_CONFIG, signal })
    return res.data
  },

  async saveTestCases(payload: {
    cases: Record<string, any>[]
    source_type?: string
    source_id?: string
    provider?: Record<string, any>
  }) {
    const res = await request.post('/ai/test-cases', payload)
    return res.data as AIResultEnvelope<AITestCase[]>
  },

  async saveAndRunTestCases(payload: {
    cases: Record<string, any>[]
    source_type?: string
    source_id?: string
    provider?: Record<string, any>
    timeout_seconds?: number
  }) {
    const res = await request.post('/ai/test-cases/save-and-run', payload, AI_TEST_CASE_RUN_REQUEST_CONFIG)
    return res.data as AIResultEnvelope<{
      cases: AITestCase[]
      results: Record<string, any>[]
      summary: { total: number; passed: number; failed: number }
    }>
  },

  async listTestCases(params?: { status?: string; source_type?: string; keyword?: string; limit?: number }) {
    const res = await request.get('/ai/test-cases', { params })
    return res.data as AIResultEnvelope<AITestCase[]>
  },

  async getTestCase(id: number) {
    const res = await request.get(`/ai/test-cases/${id}`)
    return res.data as AIResultEnvelope<AITestCase>
  },

  async deleteTestCase(id: number) {
    const res = await request.delete(`/ai/test-cases/${id}`, AI_SILENT_REQUEST_CONFIG)
    return res.data
  },

  async runTestCase(id: number, payload?: { timeout_seconds?: number }) {
    const res = await request.post(`/ai/test-cases/${id}/run`, payload || {}, AI_TEST_CASE_RUN_REQUEST_CONFIG)
    return res.data
  },

  async runTestCasesBatch(payload: { ids: number[]; timeout_seconds?: number }) {
    const res = await request.post('/ai/test-cases/run-batch', payload, AI_TEST_CASE_RUN_REQUEST_CONFIG)
    return res.data
  },

  async analyzeRequestError(payload: AIModelChoice & { request: Record<string, any>; provider_id?: number }, signal?: AbortSignal) {
    const res = await request.post('/ai/analyze-request-error', payload, { ...AI_REQUEST_CONFIG, signal })
    return res.data
  },

  async analyzeTraffic(payload: AIModelChoice & { requests: Record<string, any>[]; provider_id?: number; scope?: string }, signal?: AbortSignal) {
    const res = await request.post('/ai/analyze-traffic', payload, { ...AI_REQUEST_CONFIG, signal })
    return res.data
  },

  async searchTraffic(payload: { query: string; requests: Record<string, any>[]; provider_id?: number }) {
    const res = await request.post('/ai/search-traffic', payload, AI_REQUEST_CONFIG)
    return res.data
  },

  async routeCommand(payload: AIModelChoice & { command: string; app_context?: Record<string, any>; provider_id?: number }, signal?: AbortSignal) {
    await aiApi.assertWorkbenchSupport(signal, Boolean(payload.model || payload.runtime_id || payload.reasoning_effort))
    const res = await request.post('/ai/command', payload, { ...AI_REQUEST_CONFIG, timeout: 15000, signal })
    return res.data
  },

  async generateMockRule(payload: AIModelChoice & { requirement: string; request?: Record<string, any>; provider_id?: number }, signal?: AbortSignal) {
    const res = await request.post('/ai/generate-mock-rule', payload, {
      ...AI_REQUEST_CONFIG,
      signal,
      netproxySilentError: true,
    } as any)
    return res.data
  },

  async getScenarioContext(id: number, signal?: AbortSignal) {
    const res = await request.get(`/ai/scenario-context/${id}`, { ...AI_REQUEST_CONFIG, signal })
    return res.data as AIResultEnvelope<Record<string, any>>
  },

  async analyzeScenario(payload: AIModelChoice & { scenario_id: number; recording_id?: number; provider_id?: number; context?: Record<string, any> }, signal?: AbortSignal) {
    const res = await request.post('/ai/analyze-scenario', payload, { ...AI_REQUEST_CONFIG, signal })
    return res.data
  },
}
