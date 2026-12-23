import { ref } from 'vue'
import request from '@/utils/request'
import type { AIProviderConfig } from './aiApi'

export interface AIModelChoice { provider_id?: number; model?: string; runtime_id?: string; reasoning_effort?: string }
export interface AIModel { id: string; name: string; description?: string; hidden?: boolean; is_default?: boolean; reasoning_efforts: string[]; default_reasoning_effort?: string }
export interface AICatalog { models: AIModel[]; fetched_at: number | null; cached: boolean; stale: boolean; warning?: string; source: string; runtime_id?: string; runtime_version?: string }
export interface CodexRuntime { id: string; path: string; version: string; source: string; compatible: boolean; message: string }
export interface SetupJob { id: string; kind: string; status: string; phase: string; message: string; cancellable: boolean; bytes_downloaded: number; size_bytes?: number; verification_url?: string; user_code?: string }
export interface CodexState { runtimes: CodexRuntime[]; current: Partial<CodexRuntime> & { installed: boolean; ready: boolean; logged_in: boolean; login_command?: string }; install: { supported: boolean; version?: string; directory?: string; url?: string; sha256?: string; size_bytes?: number; message: string; official_url?: string }; job?: SetupJob }
export const aiAccessRevision = ref(0)
export const notifyAIAccessChanged = () => { aiAccessRevision.value++ }
export const choiceForProvider = (provider: AIProviderConfig): AIModelChoice => ({ provider_id: provider.id, model: provider.model, runtime_id: provider.runtime_id || '', reasoning_effort: provider.reasoning_effort || '' })
export const invocationFor = (id: number, choice: AIModelChoice) => id !== 0 && choice.provider_id === id ? { ...(choice.model ? { model: choice.model } : {}), runtime_id: choice.runtime_id || '', reasoning_effort: choice.reasoning_effort || '' } : {}
let session: Promise<string> | null = null
const config = { netproxySilentError: true, timeout: 40000 } as any
export const secureAIRequest = async (method: 'get' | 'post', url: string, data?: any, signal?: AbortSignal, timeout = 40000) => {
  try {
    if (!session) session = request.get('/ai/access/session', config).then(result => {
      const token = result.data?.data?.token
      if (typeof token !== 'string' || !token) throw new Error('请更新完整应用后使用 AI 接入管理')
      return token
    }).catch(error => { session = null; throw error })
    const headers = { 'X-NetProxy-AI-Access': await session }
    const response = method === 'get' ? await request.get(url, { ...config, headers, signal, timeout }) : await request.post(url, data, { ...config, headers, signal, timeout })
    if (response.data?.success !== true) throw new Error(response.data?.message || 'AI 管理接口返回异常')
    return response.data.data
  } catch (error: any) { if (error?.response?.status === 403) session = null; throw error }
}
const secure = secureAIRequest
export const aiAccessApi = {
  codex: (id = ''): Promise<CodexState> => secure('get', `/ai/access/codex${id ? `?runtime_id=${encodeURIComponent(id)}` : ''}`),
  models: (providerId?: number, runtimeId?: string, refresh = false): Promise<AICatalog> => secure('get', `/ai/access/models?${new URLSearchParams({ refresh: String(refresh), ...(providerId ? { provider_id: String(providerId) } : {}), ...(runtimeId ? { runtime_id: runtimeId } : {}) })}`),
  start: (action: 'install' | 'login', runtimeId?: string): Promise<SetupJob> => secure('post', '/ai/access/setup', { action, runtime_id: runtimeId || undefined, confirmed: true }),
  job: (): Promise<SetupJob | null> => secure('get', '/ai/access/setup'),
  cancel: (id: string): Promise<SetupJob> => secure('post', `/ai/access/setup/${encodeURIComponent(id)}/cancel`),
}
