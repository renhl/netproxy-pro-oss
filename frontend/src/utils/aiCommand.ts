import type { MockRule } from './mockApi'

export interface AICommandAction {
  intent: 'NAVIGATE' | 'TOGGLE_PROXY' | 'CLEAR_TRAFFIC' | 'ANALYZE_TRAFFIC' | 'EXPORT_HAR' | 'CREATE_MOCK' | 'CHAT'
  params: Record<string, string>
  explanation: string
  source?: string
}

export const COMMAND_PATHS: Record<string, string> = {
  '/monitor': '实时抓包', '/mock': 'Mock 规则', '/scenario-test': '场景回放',
  '/ai-cases': 'AI 用例库', '/environments': '环境配置', '/settings': '系统设置',
  '/settings?section=proxy': '代理与端口', '/settings?section=ai': 'AI 能力',
  '/settings?section=certificate': 'HTTPS 证书',
}
const settingsPaths: Record<string, string> = {
  proxy: '/settings?section=proxy', ai: '/settings?section=ai', certificate: '/settings?section=certificate',
}
const action = (intent: AICommandAction['intent'], params: Record<string, string>, explanation: string): AICommandAction =>
  ({ intent, params, explanation, source: 'local_rule' })
const chat = (message = '未识别明确操作，请换一种说法或使用快速访问。') => action('CHAT', { message }, message)

// English tokens must match words: "ca" must never match "cases" or "capture".
const has = (text: string, words: string[]) => words.some(word => /[\u3400-\u9fff]/.test(word)
  ? text.includes(word)
  : new RegExp(`\\b${word.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}\\b`, 'i').test(text))

export const buildLocalAICommand = (command: string): AICommandAction => {
  const text = command.trim().toLowerCase()
  if (!text || /不要|别(?:再|去)?|取消|勿|\b(?:don't|do not|cancel|never)\b/.test(text)) return { ...chat('未执行操作；如需导航，请使用快速访问。'), source: 'local_guard' }
  const mock = has(text, ['mock', '规则'])
  const create = has(text, ['创建', '生成', '新增', '模拟', '返回', '拦截', 'create', 'generate'])
  if (mock && create) return action('CREATE_MOCK', { requirement: command.trim() }, '生成可编辑 Mock 草稿，默认不启用')
  const traffic = has(text, ['流量', '请求', '抓包', 'traffic', 'requests', 'capture'])
  if (has(text, ['清空', 'clear']) && (traffic || /^(清空|clear)$/.test(text))) {
    return action('CLEAR_TRAFFIC', {}, '清空全部抓包记录（包括持久化历史），不是仅清空筛选结果')
  }
  if (has(text, ['导出', 'export']) && (traffic || has(text, ['har']))) return action('EXPORT_HAR', {}, '导出当前筛选后的抓包为 HAR')
  if (/^(?:导出|export|har)$/.test(text)) return action('EXPORT_HAR', {}, '导出当前筛选后的抓包为 HAR')
  if (has(text, ['start proxy', '启动代理', '开始代理'])) return action('TOGGLE_PROXY', { action: 'start' }, '启动抓包代理服务，不自动修改系统代理')
  if (has(text, ['stop proxy', '停止代理', '关闭代理'])) return action('TOGGLE_PROXY', { action: 'stop' }, '停止抓包代理服务；已配置代理的设备可能断网')
  const settings = has(text, ['settings', 'config', 'configure', 'setup', 'change', 'modify', '配置', '设置', '修改', '调整', '变更'])
  if (settings && has(text, ['ai', 'openai', 'provider', 'model', 'api key', '模型', '服务商', '密钥'])) {
    return action('NAVIGATE', { path: '/settings?section=ai' }, '打开 AI 能力设置')
  }
  if ((settings && has(text, ['proxy', 'port', '代理', '端口'])) || has(text, ['监听地址', '局域网设备', '移动设备抓包'])) {
    return action('NAVIGATE', { path: '/settings?section=proxy' }, '打开代理与端口设置')
  }
  if (has(text, ['certificate', 'cert', 'ca', 'https', 'trust', '证书', '信任'])) {
    return action('NAVIGATE', { path: '/settings?section=certificate' }, '打开 HTTPS 证书设置')
  }
  if (settings && !has(text, ['环境', 'environment'])) return action('NAVIGATE', { path: '/settings' }, '打开系统设置')
  if (mock) return action('NAVIGATE', { path: '/mock' }, '打开 Mock 规则')
  if (has(text, ['场景', '回放', '录制', 'scenario'])) return action('NAVIGATE', { path: '/scenario-test' }, '打开场景回放')
  if (has(text, ['用例', 'case', 'cases'])) return action('NAVIGATE', { path: '/ai-cases' }, '打开 AI 用例库')
  if (has(text, ['环境', 'environment'])) return action('NAVIGATE', { path: '/environments' }, '打开环境配置')
  if (traffic || has(text, ['monitor', '监控'])) {
    if (has(text, ['分析', '诊断', 'analyze'])) return action('ANALYZE_TRAFFIC', { scope: 'monitor_filtered' }, '分析当前筛选后的抓包流量')
    return action('NAVIGATE', { path: '/monitor' }, '打开实时抓包')
  }
  return chat()
}

/** AI output is data, never an arbitrary route or executable action. */
export const normalizeAICommandAction = (value: unknown): AICommandAction => {
  if (!value || typeof value !== 'object') return chat()
  const raw = value as Record<string, unknown>
  const p = raw.params && typeof raw.params === 'object' ? raw.params as Record<string, unknown> : {}
  const intent = String(raw.intent || '').toUpperCase()
  let result: AICommandAction
  if (intent === 'NAVIGATE' || intent === 'OPEN_SETTINGS') {
    const path = intent === 'OPEN_SETTINGS' ? settingsPaths[String(p.section)] || '/settings' : String(p.path || '')
    if (!Object.prototype.hasOwnProperty.call(COMMAND_PATHS, path)) return chat('命令包含不支持的页面，请使用左侧导航。')
    result = action('NAVIGATE', { path }, `打开${COMMAND_PATHS[path]}`)
  } else if (intent === 'TOGGLE_PROXY' && (p.action === 'start' || p.action === 'stop')) {
    result = buildLocalAICommand(p.action === 'start' ? '启动代理' : '停止代理')
  } else if (intent === 'CLEAR_TRAFFIC') result = buildLocalAICommand('清空流量')
  else if (intent === 'EXPORT_HAR') result = buildLocalAICommand('导出 HAR')
  else if (intent === 'CREATE_MOCK' && typeof p.requirement === 'string' && p.requirement.trim()) {
    result = action('CREATE_MOCK', { requirement: p.requirement.trim() }, '生成可编辑 Mock 草稿，默认不启用')
  } else if (intent === 'ANALYZE_TRAFFIC') {
    const scope = ['monitor_filtered', 'monitor_all', 'monitor_errors'].includes(String(p.scope)) ? String(p.scope) : 'monitor_filtered'
    const label = scope === 'monitor_all' ? '全部' : scope === 'monitor_errors' ? '异常' : '当前筛选后的'
    result = action('ANALYZE_TRAFFIC', { scope }, `分析${label}抓包流量`)
  } else return chat(typeof p.message === 'string' ? p.message : undefined)
  return { ...result, source: typeof raw.source === 'string' ? raw.source : 'ai' }
}

export const commandRisk = (command: AICommandAction): string => {
  if (command.intent === 'CLEAR_TRAFFIC') return '此操作会删除全部抓包历史，无法撤销。Mock 规则和测试用例不会被删除。'
  if (command.intent === 'TOGGLE_PROXY') return '这会改变代理服务状态，请确认不会影响正在使用代理的设备。'
  if (command.intent === 'ANALYZE_TRAFFIC' || command.intent === 'CREATE_MOCK') return '此操作可能调用已配置的 AI 服务；请确认输入和抓包中没有不应发送的敏感信息。'
  return ''
}

const finiteNumber = (value: unknown, fallback: number, min: number, max: number) => {
  const number = Number(value)
  return value !== null && value !== '' && Number.isFinite(number) ? Math.min(max, Math.max(min, Math.round(number))) : fallback
}
export const buildMockRuleFromRequirement = (requirement: string): MockRule => {
  const text = requirement.trim()
  const url = text.match(/https?:\/\/[^\s，,。；;]+/i)?.[0]?.replace(/[?#].*$/, '')
  const withoutUrl = text.replace(/https?:\/\/\S+/gi, '')
  const path = withoutUrl.match(/\/[A-Za-z0-9._~:@%+{}*-][A-Za-z0-9._~:/?&=%+{}*-]*/)?.[0]?.replace(/[?#].*$/, '')
  const method = text.match(/\b(GET|POST|PUT|DELETE|PATCH|HEAD|OPTIONS)\b/i)?.[1]?.toUpperCase()
    || (/登录|注册|login|register/i.test(text) ? 'POST' : 'GET')
  const statusText = withoutUrl.replace(/\/[A-Za-z0-9_./*{}?=&:-]+/g, '')
  const status = Number(statusText.match(/(?:返回|状态码|响应|status(?:\s+code)?)\s*[:：为]?\s*([1-5]\d{2})/i)?.[1] || statusText.match(/\b([1-5]\d{2})\b(?!\s*(?:条|个|毫秒|秒|ms\b|s\b|records?\b))/i)?.[1] || 200)
  const pattern = url || path || (/登录|login/i.test(text) ? '*login*' : '*')
  return {
    name: `AI Mock - ${method} ${pattern}`.slice(0, 80), description: text, method, url_pattern: pattern,
    mock_type: 'response', mock_response_status: status,
    mock_response_headers: { 'Content-Type': 'application/json' },
    mock_response_body: JSON.stringify({ success: status < 400, code: status >= 400 ? status : 0, message: 'Mock 响应', data: null }, null, 2),
    delay_ms: 0, priority: 100, source: 'ai', is_enabled: false,
  }
}
export const normalizeGeneratedMockRule = (value: unknown, fallback: MockRule): MockRule => {
  const raw = value && typeof value === 'object' ? value as Record<string, any> : {}
  const body = raw.mock_response_body ?? fallback.mock_response_body
  const method = String(raw.method || fallback.method).toUpperCase()
  return {
    ...fallback,
    name: String(raw.name || fallback.name).slice(0, 100),
    description: String(raw.description || fallback.description || ''),
    method: ['GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD', 'OPTIONS'].includes(method) ? method : fallback.method,
    url_pattern: String(raw.url_pattern || fallback.url_pattern),
    mock_type: ['request', 'response', 'both'].includes(raw.mock_type) ? raw.mock_type : 'response',
    mock_request_headers: raw.mock_request_headers || fallback.mock_request_headers,
    mock_request_params: raw.mock_request_params || fallback.mock_request_params,
    mock_request_body: raw.mock_request_body ?? fallback.mock_request_body,
    mock_response_status: finiteNumber(raw.mock_response_status, fallback.mock_response_status, 100, 599),
    mock_response_headers: raw.mock_response_headers || fallback.mock_response_headers,
    mock_response_params: raw.mock_response_params || fallback.mock_response_params,
    mock_response_body: typeof body === 'string' ? body : JSON.stringify(body, null, 2),
    delay_ms: finiteNumber(raw.delay_ms, 0, 0, 30000), priority: finiteNumber(raw.priority, 100, 0, 1000),
    source: 'ai', is_enabled: false,
  }
}
