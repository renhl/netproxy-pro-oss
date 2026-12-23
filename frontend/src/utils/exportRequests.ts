export interface ExportableRequestData {
  id?: string | number | null
  request_body_truncated?: boolean
  response_body_truncated?: boolean
}

export interface HydrateRequestsForExportOptions<T extends ExportableRequestData> {
  requests: T[]
  getCachedRequest?: (id: string | number) => T | null | undefined
  fetchRequestDetail: (id: string | number) => Promise<T | null | undefined>
  onError?: (request: T, error: unknown) => void
}

export interface HydrateRequestsForExportResult<T extends ExportableRequestData> {
  requests: T[]
  hydratedCount: number
  failedCount: number
  remainingTruncatedCount: number
}

export const isExportRequestPayloadTruncated = (request: ExportableRequestData | null | undefined) => {
  return Boolean(request?.request_body_truncated || request?.response_body_truncated)
}

export const hydrateRequestsForExport = async <T extends ExportableRequestData>({
  requests,
  getCachedRequest,
  fetchRequestDetail,
  onError
}: HydrateRequestsForExportOptions<T>): Promise<HydrateRequestsForExportResult<T>> => {
  const hydratedRequests: T[] = []
  let hydratedCount = 0
  let failedCount = 0

  for (const request of requests) {
    const requestId = request.id
    if (!isExportRequestPayloadTruncated(request) || requestId === undefined || requestId === null) {
      hydratedRequests.push(request)
      continue
    }

    try {
      const detail = await fetchRequestDetail(requestId)
      const cached = getCachedRequest?.(requestId)
      const complete = [detail, cached, request].find((candidate) => {
        return candidate && !isExportRequestPayloadTruncated(candidate)
      })
      const hydrated = complete || detail || cached || request
      if (complete) {
        hydratedCount += 1
      } else {
        failedCount += 1
        const reason = detail
          ? '请求详情仍为截断预览'
          : '请求详情不可用'
        onError?.(request, new Error(reason))
      }
      hydratedRequests.push(hydrated)
    } catch (error) {
      const cached = getCachedRequest?.(requestId)
      const fallback = cached || request
      if (!isExportRequestPayloadTruncated(fallback)) {
        hydratedCount += 1
      } else {
        failedCount += 1
        onError?.(request, error)
      }
      hydratedRequests.push(fallback)
    }
  }

  return {
    requests: hydratedRequests,
    hydratedCount,
    failedCount,
    remainingTruncatedCount: hydratedRequests.filter(isExportRequestPayloadTruncated).length
  }
}
