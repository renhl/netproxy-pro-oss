import { decodeHtmlEntities } from './jsonDisplay'

export interface CurlRequestData {
  method?: string | null
  url?: string | null
  headers?: Record<string, unknown> | null
  request_body?: string | null
  request_body_kind?: string | null
}

export const decodeCurlHtmlEntities = (value: unknown): string => {
  if (value === undefined || value === null) return ''
  return decodeHtmlEntities(String(value))
}

export const shellQuote = (value: unknown): string => `'${decodeCurlHtmlEntities(value).replace(/'/g, "'\\''")}'`

export const buildCurlCommand = (request: CurlRequestData): string => {
  const method = decodeCurlHtmlEntities(request.method || 'GET').toUpperCase() || 'GET'
  const url = decodeCurlHtmlEntities(request.url || '')
  const lines = [
    `curl --request ${shellQuote(method)}`,
    `  --url ${shellQuote(url)}`
  ]

  Object.entries(request.headers || {}).forEach(([key, value]) => {
    if (value === undefined || value === null) return
    lines.push(`  --header ${shellQuote(`${key}: ${value}`)}`)
  })

  const requestBody = decodeCurlHtmlEntities(request.request_body || '')
  if (request.request_body_kind === 'binary') {
    lines.push('  # 二进制请求体未写入命令，请手动补充 --data-binary @/path/to/file')
  } else if (requestBody) {
    lines.push(`  --data-raw ${shellQuote(requestBody)}`)
  }

  return lines.join(' \\\n')
}
