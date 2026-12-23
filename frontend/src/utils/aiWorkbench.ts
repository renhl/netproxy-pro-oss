export type AITask = 'home' | 'traffic' | 'error' | 'test-cases' | 'mock' | 'scenario' | 'command' | 'root-cause'
export interface AIContext {
  requests?: Record<string, any>[]
  label?: string
  source?: { type: string; id?: string }
  scope?: string
  scenarioId?: number
  requirement?: string
  skillId?: string
  planId?: string
}
export const AI_TASKS = [
  { id: 'traffic' as AITask, title: '分析流量', description: '找出错误聚类、慢请求和异常链路', icon: '01' },
  { id: 'error' as AITask, title: '诊断请求', description: '围绕一条请求定位原因与下一步', icon: '02' },
  { id: 'test-cases' as AITask, title: '生成用例', description: '从真实请求生成可审核的测试草稿', icon: '03' },
  { id: 'mock' as AITask, title: '生成 Mock', description: '描述预期响应，先预览再编辑规则', icon: '04' },
  { id: 'command' as AITask, title: '快捷命令', description: '导航、导出和代理操作，执行前确认', icon: '05' },
  { id: 'root-cause' as AITask, title: '根因分析', description: '选择 Skill，审核代码与 MCP 证据再分析', icon: '06' },
]
const sensitiveKey = /authorization|cookie|token|secret|password|passwd|api[-_]?key|credential|session|^key$|^pwd$|^x-auth$/i
const mask = '{{REDACTED}}'
const redactObject = (value: any, depth = 0): any => {
  if (depth > 20) return '[嵌套内容已省略]'
  if (Array.isArray(value)) return value.slice(0, 100).map(item => redactObject(item, depth + 1))
  if (value && typeof value === 'object') return Object.fromEntries(Object.entries(value).map(([key, item]) => [key, sensitiveKey.test(key) ? mask : redactObject(item, depth + 1)]))
  return value
}
export const redactAIUrl = (value: unknown): string => {
  const text = String(value || '')
  try {
    const url = new URL(text, 'http://netproxy.invalid')
    url.username = ''; url.password = ''; url.hash = ''
    for (const key of [...url.searchParams.keys()]) if (sensitiveKey.test(key)) url.searchParams.set(key, mask)
    const safeUrl = /^https?:\/\//i.test(text) ? url.href : `${url.pathname}${url.search}`
    return safeUrl.replace(/%7B%7BREDACTED%7D%7D/gi, mask)
  } catch { return '[无法解析的地址已省略]' }
}
const redactBody = (value: unknown): string => {
  if (value === null || value === undefined || value === '') return ''
  if (typeof value !== 'string') return JSON.stringify(redactObject(value)).slice(0, 6000)
  try { return JSON.stringify(redactObject(JSON.parse(value))).slice(0, 6000) } catch {
    // Free text cannot be reliably redacted. It is only included after explicit body opt-in.
    return value.replace(/((?:token|password|secret|api_key|access_key)=)[^&\s]+/gi, `$1${mask}`).slice(0, 6000)
  }
}
/** Whitelist fields, never mutate the captured originals, and bound model input. */
export const prepareAIRequests = (requests: Record<string, any>[], includeBodies: boolean) => requests.slice(-80).map(row => ({
  id: String(row.id || ''), method: String(row.method || 'GET'), url: redactAIUrl(row.url),
  headers: redactObject(row.headers || {}), response_headers: redactObject(row.response_headers || {}),
  response_status: row.response_status, response_time: row.response_time, status: row.status,
  request_body: includeBodies && row.request_body_kind !== 'binary' ? redactBody(row.request_body) : '',
  response_body: includeBodies && !['binary', 'image'].includes(row.response_body_kind) ? redactBody(row.response_body) : '',
  response_body_kind: row.response_body_kind, response_content_type: row.response_content_type,
  request_body_truncated: row.request_body_truncated, response_body_truncated: row.response_body_truncated,
}))
export const AI_OBJECTIVES = ['成功与失败路径', '边界值与参数校验', '鉴权与权限', '响应结构与性能']
export const realRequestWarning = (cases: Record<string, any>[]) => {
  const targets = [...new Set(cases.map(item => {
    try { return new URL(item.url).origin } catch { return '未配置的地址' }
  }))].slice(0, 5)
  const writes = cases.filter(item => !['GET', 'HEAD', 'OPTIONS'].includes(String(item.method || 'GET').toUpperCase())).length
  return `将向 ${targets.join('、')} 发送 ${cases.length} 条真实请求${writes ? `，其中 ${writes} 条可能修改数据` : ''}。请确认目标是已授权的测试环境；关闭页面不会停止已提交的运行。`
}
