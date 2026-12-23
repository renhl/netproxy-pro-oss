export const REQUEST_EDITOR_METHODS = ['GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD', 'OPTIONS'] as const

export type RequestEditorMethod = typeof REQUEST_EDITOR_METHODS[number]

const isPrimitiveHeaderValue = (value: unknown) => {
  return ['string', 'number', 'boolean'].includes(typeof value)
}

export const normalizeRequestEditorMethod = (method: string): RequestEditorMethod => {
  const normalized = String(method || '').trim().toUpperCase()
  if (!REQUEST_EDITOR_METHODS.includes(normalized as RequestEditorMethod)) {
    throw new Error(`请求方法必须是 ${REQUEST_EDITOR_METHODS.join('/')} 之一`)
  }
  return normalized as RequestEditorMethod
}

export const validateRequestEditorUrl = (url: string): string => {
  const trimmed = String(url || '').trim()
  if (!trimmed) throw new Error('请输入 URL')

  let parsed: URL
  try {
    parsed = new URL(trimmed)
  } catch {
    throw new Error('URL 必须是完整的 http/https 地址')
  }

  if (!['http:', 'https:'].includes(parsed.protocol) || !parsed.host) {
    throw new Error('URL 必须是完整的 http/https 地址')
  }

  return trimmed
}

export const parseRequestEditorHeaders = (text: string): Record<string, string> => {
  const trimmed = String(text || '').trim()
  if (!trimmed) return {}

  let parsed: unknown
  try {
    parsed = JSON.parse(trimmed)
  } catch {
    throw new Error('请求头不是合法 JSON')
  }

  if (!parsed || Array.isArray(parsed) || typeof parsed !== 'object') {
    throw new Error('请求头必须是 JSON 对象')
  }

  const headers: Record<string, string> = {}
  Object.entries(parsed as Record<string, unknown>).forEach(([rawName, rawValue]) => {
    const name = rawName.trim()
    if (!name) throw new Error('请求头名称不能为空')
    if (rawValue === undefined || rawValue === null) return

    if (Array.isArray(rawValue)) {
      const values = rawValue.filter((value) => value !== undefined && value !== null)
      if (!values.every(isPrimitiveHeaderValue)) {
        throw new Error(`请求头 ${name} 的数组值只能包含字符串、数字或布尔值`)
      }
      headers[name] = values.map(String).join(', ')
      return
    }

    if (!isPrimitiveHeaderValue(rawValue)) {
      throw new Error(`请求头 ${name} 的值必须是字符串、数字、布尔值或这些类型的数组`)
    }
    headers[name] = String(rawValue)
  })

  return headers
}
