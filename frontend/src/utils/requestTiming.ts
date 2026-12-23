const toRequestRecord = (request: unknown): Record<string, unknown> => (
  request && typeof request === 'object' ? request as Record<string, unknown> : {}
)

export const TIMING_FIELD_GROUPS = {
  requestStart: ['request_start_timestamp', 'request_started_at', 'request_start_time', 'request.timestamp_start', 'request.timestampStart', 'flow.request.timestamp_start', 'timings.startedDateTime', 'timings.requestStart', 'timings.request_start', 'time_info.requestStart', 'time_info.request_start'],
  requestEnd: ['request_end_timestamp', 'request_completed_at', 'request_end_time', 'request.timestamp_end', 'request.timestampEnd', 'flow.request.timestamp_end', 'timings.requestEnd', 'timings.request_end', 'time_info.requestEnd', 'time_info.request_end'],
  responseStart: ['response_start_timestamp', 'response_started_at', 'response_start_time', 'response.timestamp_start', 'response.timestampStart', 'flow.response.timestamp_start', 'timings.responseStart', 'timings.response_start', 'time_info.responseStart', 'time_info.response_start'],
  responseEnd: ['response_end_timestamp', 'response_completed_at', 'response_end_time', 'response.timestamp_end', 'response.timestampEnd', 'flow.response.timestamp_end', 'timings.responseEnd', 'timings.response_end', 'time_info.responseEnd', 'time_info.response_end'],
  serverStart: ['server_start_timestamp', 'connection_start_timestamp', 'connect_start_timestamp', 'server_conn.timestamp_start', 'serverConn.timestampStart', 'flow.server_conn.timestamp_start', 'timings.serverStart', 'timings.server_start', 'timings.connectStart', 'timings.connect_start', 'timing.serverStart', 'time_info.serverStart', 'time_info.server_start', 'time_info.connectStart', 'time_info.connect_start'],
  serverTcpSetup: ['server_tcp_setup_timestamp', 'tcp_setup_timestamp', 'connection_established_timestamp', 'connect_end_timestamp', 'server_conn.timestamp_tcp_setup', 'serverConn.timestampTcpSetup', 'flow.server_conn.timestamp_tcp_setup', 'timings.tcpSetup', 'timings.tcp_setup', 'timings.connectEnd', 'timings.connect_end', 'timing.tcpSetup', 'time_info.tcpSetup', 'time_info.tcp_setup', 'time_info.connectEnd', 'time_info.connect_end'],
  serverTlsSetup: ['server_tls_setup_timestamp', 'tls_setup_timestamp', 'ssl_setup_timestamp', 'tls_established_timestamp', 'server_conn.timestamp_tls_setup', 'serverConn.timestampTlsSetup', 'flow.server_conn.timestamp_tls_setup', 'timings.tlsSetup', 'timings.tls_setup', 'timings.sslSetup', 'timings.ssl_setup', 'timing.tlsSetup', 'time_info.tlsSetup', 'time_info.tls_setup', 'time_info.tls_end'],
  dnsStart: ['dns_start_timestamp', 'server_conn.timestamp_dns_start', 'serverConn.timestampDnsStart', 'flow.server_conn.timestamp_dns_start', 'timings.dnsStart', 'timings.dns_start', 'timing.dnsStart', 'time_info.dnsStart', 'time_info.dns_start', 'har.timings.dnsStart'],
  dnsEnd: ['dns_end_timestamp', 'server_conn.timestamp_dns_end', 'serverConn.timestampDnsEnd', 'flow.server_conn.timestamp_dns_end', 'timings.dnsEnd', 'timings.dns_end', 'timing.dnsEnd', 'time_info.dnsEnd', 'time_info.dns_end', 'har.timings.dnsEnd'],
  dns: ['dns_time', 'dns_ms', 'time_dns', 'timing_dns', 'timings.dns', 'timing.dns', 'har.timings.dns'],
  connect: ['connect_time', 'connect_ms', 'time_connect', 'timing_connect', 'tcp_ms', 'tcp_time', 'timings.connect', 'timing.connect', 'har.timings.connect'],
  tls: ['tls_time', 'tls_ms', 'ssl_time', 'ssl_ms', 'time_ssl', 'timing_ssl', 'tls_handshake_ms', 'timings.ssl', 'timings.tls', 'timings.tls_handshake', 'har.timings.ssl'],
  send: ['request_time', 'request_ms', 'request_duration', 'send_ms', 'time_send', 'timing_send', 'timings.send', 'timings.request', 'timing.send', 'har.timings.send'],
  wait: ['latency', 'ttfb', 'ttfb_ms', 'wait_time', 'wait_ms', 'time_wait', 'timing_wait', 'timings.wait', 'timings.ttfb', 'timing.wait', 'har.timings.wait'],
  receive: ['response_transfer_time', 'response_ms', 'receive_ms', 'download_time', 'download_ms', 'time_receive', 'timing_receive', 'timings.receive', 'timings.response', 'timing.receive', 'har.timings.receive'],
} as const

export const normalizeDurationMs = (value: unknown): number | null => {
  if (value === undefined || value === null || value === '') return null
  if (typeof value === 'number') return Number.isFinite(value) && value >= 0 ? value : null
  if (typeof value === 'string') {
    const trimmed = value.trim()
    if (!trimmed || !/^\d+(\.\d+)?$/.test(trimmed)) return null
    const numericValue = Number(trimmed)
    return Number.isFinite(numericValue) && numericValue >= 0 ? numericValue : null
  }
  return null
}

export const formatResponseTime = (milliseconds: unknown) => {
  const normalizedDuration = normalizeDurationMs(milliseconds)
  return normalizedDuration === null ? '-' : `${normalizedDuration}ms`
}

export const getNestedFieldValue = (source: Record<string, unknown>, fieldPath: string): unknown => {
  if (Object.prototype.hasOwnProperty.call(source, fieldPath)) return source[fieldPath]
  if (!fieldPath.includes('.')) return undefined

  return fieldPath.split('.').reduce<unknown>((current, segment) => {
    if (!current || typeof current !== 'object') return undefined
    return (current as Record<string, unknown>)[segment]
  }, source)
}

export const getRawRequestField = (request: unknown, fieldNames: readonly string[]): unknown => {
  const rawRequest = toRequestRecord(request)
  for (const fieldName of fieldNames) {
    const value = getNestedFieldValue(rawRequest, fieldName)
    if (value !== undefined && value !== null && value !== '') return value
  }
  return undefined
}

export const normalizeTimestampSeconds = (value: unknown): number | null => {
  if (value === undefined || value === null || value === '') return null
  if (typeof value === 'number' && Number.isFinite(value) && value >= 0) {
    return value > 1_000_000_000_000 ? value / 1000 : value
  }
  if (typeof value === 'string') {
    const trimmed = value.trim()
    if (!trimmed) return null
    if (/^\d+(\.\d+)?$/.test(trimmed)) return normalizeTimestampSeconds(Number(trimmed))
    const parsed = Date.parse(trimmed)
    return Number.isNaN(parsed) ? null : parsed / 1000
  }
  return null
}

export const getOverviewDurationField = (request: unknown, fieldNames: readonly string[]) => {
  const value = getRawRequestField(request, fieldNames)
  if (value === undefined) return '-'
  if (typeof value === 'number') return formatResponseTime(value)
  if (typeof value === 'string') {
    const trimmed = value.trim()
    if (/^-?\d+(\.\d+)?$/.test(trimmed)) {
      return formatResponseTime(trimmed)
    }
  }
  return String(value)
}

export const getTimingTimestamp = (request: unknown, fieldNames: readonly string[]) => {
  return normalizeTimestampSeconds(getRawRequestField(request, fieldNames))
}

export const getDerivedTimingDuration = (request: unknown, startFields: readonly string[], endFields: readonly string[]) => {
  const start = getTimingTimestamp(request, startFields)
  const end = getTimingTimestamp(request, endFields)
  if (start === null || end === null || end < start) return '-'
  return formatResponseTime(Math.max(0, Math.round((end - start) * 1000)))
}

export const getTimingDurationField = (
  request: unknown,
  fieldNames: readonly string[],
  startFields: readonly string[] = [],
  endFields: readonly string[] = []
) => {
  const explicitValue = getOverviewDurationField(request, fieldNames)
  if (explicitValue !== '-') return explicitValue
  if (!startFields.length || !endFields.length) return '-'
  return getDerivedTimingDuration(request, startFields, endFields)
}

export const getTimingDnsDuration = (request: unknown) => (
  getTimingDurationField(request, TIMING_FIELD_GROUPS.dns, TIMING_FIELD_GROUPS.dnsStart, TIMING_FIELD_GROUPS.dnsEnd)
)

export const getTimingConnectDuration = (request: unknown) => (
  getTimingDurationField(
    request,
    TIMING_FIELD_GROUPS.connect,
    [...TIMING_FIELD_GROUPS.dnsEnd, ...TIMING_FIELD_GROUPS.serverStart],
    TIMING_FIELD_GROUPS.serverTcpSetup
  )
)

export const getTimingTlsDuration = (request: unknown) => (
  getTimingDurationField(
    request,
    TIMING_FIELD_GROUPS.tls,
    [...TIMING_FIELD_GROUPS.serverTcpSetup, ...TIMING_FIELD_GROUPS.serverStart],
    TIMING_FIELD_GROUPS.serverTlsSetup
  )
)

const getResponseTimeDurationMs = (request: unknown) => normalizeDurationMs(toRequestRecord(request).response_time)

export const getTimingTotalDuration = (request: unknown) => {
  const responseTimeDuration = getResponseTimeDurationMs(request)
  if (responseTimeDuration !== null) return formatResponseTime(responseTimeDuration)
  return getDerivedTimingDuration(request, TIMING_FIELD_GROUPS.requestStart, TIMING_FIELD_GROUPS.responseEnd)
}

export const getTimingWaitDuration = (request: unknown) => {
  const waitDuration = getTimingDurationField(request, TIMING_FIELD_GROUPS.wait, TIMING_FIELD_GROUPS.requestEnd, TIMING_FIELD_GROUPS.responseStart)
  if (waitDuration !== '-') return waitDuration
  const totalDuration = getTimingTotalDuration(request)
  return totalDuration !== '-' ? totalDuration : '-'
}

export const getTimingTotalDurationMs = (request: unknown) => {
  const responseTimeDuration = getResponseTimeDurationMs(request)
  if (responseTimeDuration !== null) return responseTimeDuration
  const start = getTimingTimestamp(request, TIMING_FIELD_GROUPS.requestStart)
  const end = getTimingTimestamp(request, TIMING_FIELD_GROUPS.responseEnd)
  if (start === null || end === null || end < start) return null
  return Math.max(0, Math.round((end - start) * 1000))
}
