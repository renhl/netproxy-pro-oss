export type QueryParamsPayload = Record<string, string | string[]>

export const buildQueryParamsPayload = (url: string): QueryParamsPayload | null => {
  if (!url) return null

  let parsedUrl: URL
  try {
    parsedUrl = new URL(url, 'http://netproxy.local')
  } catch {
    return null
  }

  const payload: QueryParamsPayload = {}
  parsedUrl.searchParams.forEach((value, key) => {
    const existing = payload[key]
    if (existing === undefined) {
      payload[key] = value
    } else if (Array.isArray(existing)) {
      existing.push(value)
    } else {
      payload[key] = [existing, value]
    }
  })

  return Object.keys(payload).length ? payload : null
}

export const buildQueryParamsJson = (url: string): string | null => {
  const payload = buildQueryParamsPayload(url)
  return payload ? JSON.stringify(payload, null, 2) : null
}
