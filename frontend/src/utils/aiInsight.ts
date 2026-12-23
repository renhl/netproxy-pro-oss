export type AIInsightTone = 'success' | 'warning' | 'danger' | 'info'

export interface AIInsightFinding {
  title: string
  detail: string
  evidence: string
  suggestion: string
  confidence: number | null
  group: string
}

export interface AIInsightMetric {
  label: string
  value: string
  tone: AIInsightTone
}

export interface AIInsight {
  summary: string
  providerText: string
  source: string
  sourceLabel: string
  providerError: string
  providerDiagnostics: Record<string, any>[]
  healthScore: number | null
  severity: string
  findings: AIInsightFinding[]
  recommendations: string[]
  cases: Record<string, any>[]
  metrics: AIInsightMetric[]
}

const isRecord = (value: unknown): value is Record<string, any> => (
  Boolean(value) && typeof value === 'object' && !Array.isArray(value)
)

const textValue = (value: unknown): string => {
  if (typeof value === 'string') return value.trim()
  if (typeof value === 'number' || typeof value === 'boolean') return String(value)
  return ''
}

const compactRecord = (value: unknown): string => {
  if (!isRecord(value)) return textValue(value)
  return Object.entries(value)
    .filter(([, item]) => ['string', 'number', 'boolean'].includes(typeof item))
    .slice(0, 5)
    .map(([key, item]) => `${key}: ${String(item)}`)
    .join(' · ')
}

const finiteNumber = (value: unknown): number | null => {
  if (value === null || value === undefined || value === '' || typeof value === 'boolean') return null
  const parsed = typeof value === 'number' ? value : Number(value)
  return Number.isFinite(parsed) ? parsed : null
}

const firstText = (record: Record<string, any>, keys: string[]): string => {
  for (const key of keys) {
    const text = textValue(record[key])
    if (text) return text
  }
  return ''
}

const detailFromRecord = (record: Record<string, any>): string => {
  const direct = firstText(record, ['message', 'summary', 'description'])
  if (direct) return direct

  const parts: string[] = []
  const status = record.response_status ?? record.status_code ?? record.status
  const duration = finiteNumber(record.response_time ?? record.duration_ms)
  if (status !== undefined && status !== null && status !== '') parts.push(`HTTP ${status}`)
  if (duration !== null) parts.push(`${Math.round(duration)}ms`)
  const method = textValue(record.method)
  if (method) parts.unshift(method.toUpperCase())
  return parts.join(' · ')
}

const FINDING_GROUPS: Array<[string, string]> = [
  ['likely_causes', '可能原因'],
  ['error_clusters', '错误聚类'],
  ['flow_findings', '链路发现'],
  ['findings', '关键发现'],
  ['slow_requests', '慢请求'],
  ['suspicious_patterns', '异常模式'],
  ['regression_risks', '回归风险'],
  ['risks', '风险'],
]

const toFinding = (value: unknown, index: number, group: string): AIInsightFinding | null => {
  if (typeof value === 'string' || typeof value === 'number') {
    const detail = textValue(value)
    if (!detail) return null
    return { title: `${group} ${index + 1}`, detail, evidence: '', suggestion: '', confidence: null, group }
  }
  if (!isRecord(value)) return null

  const title = firstText(value, ['title', 'likely_reason', 'name', 'path', 'domain', 'url']) || `${group} ${index + 1}`
  const evidence = compactRecord(value.evidence)
  const suggestion = firstText(value, ['suggestion', 'recommendation', 'action', 'next_step'])
  const detail = detailFromRecord(value) || (evidence ? '' : suggestion || compactRecord(value))
  const rawConfidence = finiteNumber(value.confidence)
  const confidence = rawConfidence === null ? null : Math.max(0, Math.min(1, rawConfidence))
  return { title, detail, evidence, suggestion, confidence, group }
}

const collectFindings = (data: Record<string, any>): AIInsightFinding[] => {
  const findings: AIInsightFinding[] = []
  const seen = new Set<string>()
  for (const [key, label] of FINDING_GROUPS) {
    const values = Array.isArray(data[key]) ? data[key] : []
    values.forEach((value, index) => {
      const finding = toFinding(value, index, label)
      if (!finding) return
      const signature = `${finding.title}\n${finding.detail}\n${finding.evidence}`
      if (seen.has(signature)) return
      seen.add(signature)
      findings.push(finding)
    })
  }
  return findings.slice(0, 12)
}

const collectRecommendations = (data: Record<string, any>): string[] => {
  const values = ['recommendations', 'request_fixes', 'backend_checks']
    .flatMap((key) => Array.isArray(data[key]) ? data[key] : [])
    .map((item) => isRecord(item)
      ? firstText(item, ['suggestion', 'recommendation', 'action', 'message', 'title'])
      : textValue(item))
    .filter(Boolean)
  return [...new Set(values)].slice(0, 10)
}

const collectCases = (data: Record<string, any>): Record<string, any>[] => {
  for (const key of ['cases', 'test_cases', 'generated_cases']) {
    const cases = Array.isArray(data[key]) ? data[key].filter(isRecord) : []
    if (cases.length) return cases
  }
  return []
}

const severityLabel = (severity: string): string => ({
  critical: '严重',
  high: '高',
  medium: '中',
  low: '低',
}[severity] || severity)

const severityTone = (severity: string): AIInsightTone => {
  if (severity === 'critical' || severity === 'high') return 'danger'
  if (severity === 'medium') return 'warning'
  if (severity === 'low') return 'success'
  return 'info'
}

const providerStatusLabel = (status: string, source: string): string => {
  if (source !== 'ai') {
    if (status === 'not_configured') return '未配置服务商'
    if (status.startsWith('fallback') || status === 'api_error') return '调用失败，已使用本地兜底'
    return '本地结果'
  }
  const retried = status.includes('retry')
  if (status.startsWith('ok_repaired')) return retried ? '重试成功，结构已补全' : '结构已补全'
  if (status.startsWith('ok')) return retried ? '重试成功' : '结构已校验'
  return '结果已返回'
}

export const normalizeAIInsight = (value: unknown): AIInsight => {
  const data = isRecord(value) ? value : {}
  const provider = isRecord(data.provider) ? data.provider : null
  const source = textValue(data.source) || 'local_fallback'
  const providerStatus = textValue(data.provider_status)
  const repaired = source === 'ai' && providerStatus.startsWith('ok_repaired')
  const sourceLabel = source === 'ai' ? (repaired ? 'AI 生成 · 本地补全' : 'AI 生成') : source === 'local_rule' ? '本地规则 · 未调用模型' : '本地兜底'
  const providerText = provider
    ? [textValue(provider.name), textValue(provider.model), providerStatusLabel(providerStatus, source)].filter(Boolean).join(' · ')
    : source === 'local_rule' ? '本次选择仅本地规则，未发送到模型服务' : source === 'ai' ? '模型已返回结果，未附服务商信息' : '未配置服务商，当前为本地规则兜底结果'
  const healthValue = finiteNumber(data.health_score ?? data.scenario_health)
  const healthScore = healthValue === null ? null : Math.round(Math.max(0, Math.min(100, healthValue)))
  const severity = textValue(data.severity).toLowerCase()
  const findings = collectFindings(data)
  const recommendations = collectRecommendations(data)
  const cases = collectCases(data)
  const metrics: AIInsightMetric[] = []

  if (healthScore !== null) {
    metrics.push({ label: '健康度', value: `${healthScore}/100`, tone: healthScore >= 80 ? 'success' : healthScore >= 60 ? 'warning' : 'danger' })
  }
  if (severity) metrics.push({ label: '严重度', value: severityLabel(severity), tone: severityTone(severity) })
  if (findings.length) metrics.push({ label: '关键发现', value: String(findings.length), tone: findings.length > 3 ? 'warning' : 'info' })
  if (cases.length) metrics.push({ label: '建议用例', value: String(cases.length), tone: 'success' })

  return {
    summary: textValue(data.summary) || textValue(data.health?.summary) || 'AI 分析完成',
    providerText,
    source,
    sourceLabel,
    providerError: textValue(data.provider_error),
    providerDiagnostics: Array.isArray(data.provider_diagnostics) ? data.provider_diagnostics.filter(isRecord) : [],
    healthScore,
    severity,
    findings,
    recommendations,
    cases,
    metrics,
  }
}

export const buildAIInsightText = (insight: AIInsight): string => {
  const lines = ['AI 分析摘要', insight.summary]
  if (insight.healthScore !== null) lines.push(`健康度：${insight.healthScore}/100`)
  if (insight.severity) lines.push(`严重度：${severityLabel(insight.severity)}`)
  lines.push(`来源：${insight.sourceLabel} · ${insight.providerText}`)

  if (insight.findings.length) {
    lines.push('', '关键发现')
    insight.findings.forEach((finding, index) => {
      lines.push(`${index + 1}. ${finding.title}`)
      if (finding.detail) lines.push(`   结论：${finding.detail}`)
      if (finding.evidence && finding.evidence !== finding.detail) lines.push(`   证据：${finding.evidence}`)
      if (finding.suggestion) lines.push(`   处理：${finding.suggestion}`)
      if (finding.confidence !== null) lines.push(`   置信度：${Math.round(finding.confidence * 100)}%`)
    })
  }

  if (insight.recommendations.length) {
    lines.push('', '建议')
    insight.recommendations.forEach((item, index) => lines.push(`${index + 1}. ${item}`))
  }

  if (insight.cases.length) {
    lines.push('', '可执行测试用例')
    insight.cases.forEach((item, index) => {
      const priority = textValue(item.priority)
      const name = textValue(item.name) || textValue(item.id) || `用例 ${index + 1}`
      lines.push(`${index + 1}. ${priority ? `[${priority}] ` : ''}${name}`)
    })
  }

  return lines.join('\n')
}
