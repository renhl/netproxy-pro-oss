import { decodeHtmlEntities } from './jsonDisplay'

export interface RequestBodyDisplaySource {
  request_body?: unknown
  request_body_kind?: unknown
  request_content_type?: unknown
  headers?: Record<string, unknown> | null
}

export type DisplayRequestBody = string | Record<string, unknown> | unknown[] | null

const getHeaderValue = (headers: Record<string, unknown> | null | undefined, name: string) => {
  if (!headers) return ''
  const target = name.toLowerCase()
  const match = Object.entries(headers).find(([key]) => key.toLowerCase() === target)
  if (!match || match[1] === undefined || match[1] === null) return ''
  return String(match[1])
}

export const getRequestContentType = (request: RequestBodyDisplaySource | null | undefined) => {
  if (!request) return ''
  const value = request.request_content_type || getHeaderValue(request.headers, 'content-type')
  return String(value || '').split(';')[0].trim().toLowerCase()
}

export const getRequestBody = (request: RequestBodyDisplaySource | null | undefined) => {
  if (!request || request.request_body_kind === 'binary' || !request.request_body) return null
  const body = decodeHtmlEntities(String(request.request_body))
  return body || null
}

export const safeDecodeURIComponent = (value: string) => {
  try {
    return decodeURIComponent(value)
  } catch {
    return value
  }
}

export const decodeNestedFormValue = (value: string): unknown => {
  let decoded = decodeHtmlEntities(value)
  for (let index = 0; index < 2 && /%[0-9a-f]{2}/i.test(decoded); index += 1) {
    const next = safeDecodeURIComponent(decoded)
    if (next === decoded) break
    decoded = next
  }

  const trimmed = decoded.trim()
  if (!trimmed) return decoded
  if (!/^[\[{]/.test(trimmed)) return decoded

  try {
    return JSON.parse(trimmed)
  } catch {
    return decoded
  }
}

export const looksLikeFormUrlEncodedBody = (body: string) => {
  return /(?:^|&)[^=&\s]+=[\s\S]*/.test(body)
}

export const decodeFormUrlEncodedBody = (body: string) => {
  const params = new URLSearchParams(body)
  const entries = Array.from(params.entries())
  if (entries.length === 0) return null

  return entries.reduce<Record<string, unknown>>((result, [key, value]) => {
    const decodedValue = decodeNestedFormValue(value)
    if (Object.prototype.hasOwnProperty.call(result, key)) {
      const current = result[key]
      result[key] = Array.isArray(current) ? [...current, decodedValue] : [current, decodedValue]
    } else {
      result[key] = decodedValue
    }
    return result
  }, {})
}

export const getDisplayRequestBody = (request: RequestBodyDisplaySource | null | undefined): DisplayRequestBody => {
  const body = getRequestBody(request)
  if (!body) return null

  const contentType = getRequestContentType(request)
  if (contentType.includes('application/x-www-form-urlencoded') || looksLikeFormUrlEncodedBody(body)) {
    const decodedForm = decodeFormUrlEncodedBody(body)
    if (decodedForm && Object.keys(decodedForm).length > 0) return decodedForm
  }

  if (/%[0-9a-f]{2}/i.test(body)) {
    const decoded = safeDecodeURIComponent(body)
    if (decoded !== body) return decodeNestedFormValue(decoded) as DisplayRequestBody
  }

  return body
}
