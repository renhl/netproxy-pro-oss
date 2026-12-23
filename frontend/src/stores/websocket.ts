import { defineStore } from 'pinia'
import { ref, reactive } from 'vue'
import { resolveBackendUrl, resolveWebSocketUrl } from '@/utils/request'

export interface RequestData {
  id: string
  method: string
  url: string
  domain: string
  path: string
  headers: Record<string, string>
  request_body: string
  request_body_kind?: 'text' | 'binary' | string
  request_content_type?: string
  request_body_size?: number
  request_body_truncated?: boolean
  request_body_available?: boolean
  response_status?: number
  response_headers?: Record<string, string>
  response_body?: string
  response_body_truncated?: boolean
  response_body_available?: boolean
  response_body_kind?: 'text' | 'image' | string
  response_content_type?: string
  response_body_size?: number
  response_image_data_url?: string
  response_image_preview_url?: string
  response_image_preview_skipped?: boolean
  response_image_preview_reason?: string
  response_time?: number
  timestamp: number
  status: 'pending' | 'completed' | 'error'
  source?: string
  replayed_from?: string
  replay_original_url?: string
  replay_error?: string
  resolved_ip?: string
  remote_ip?: string
  server_ip?: string
  client_ip?: string
  client_address?: string
  client_addr?: string
  remote_address?: string
  server_address?: string
  upstream_address?: string
  source_address?: string
  host?: string
  authority?: string
  server_name?: string
  protocol?: string
  scheme?: string
  tls_established?: boolean
  tls_version?: string
  cipher_suite?: string
  alpn?: string
  sni?: string
  request_start_timestamp?: number
  request_end_timestamp?: number
  response_start_timestamp?: number
  response_end_timestamp?: number
  server_start_timestamp?: number
  server_tcp_setup_timestamp?: number
  server_tls_setup_timestamp?: number
  dns_start_timestamp?: number
  dns_end_timestamp?: number
  dns_ms?: number
  connect_ms?: number
  tls_ms?: number
  request_ms?: number
  wait_ms?: number
  response_ms?: number
  timings?: Record<string, unknown>
}

export const useWebSocketStore = defineStore('websocket', () => {
  const connected = ref(false)
  const ws = ref<WebSocket | null>(null)
  const requests = ref<RequestData[]>([])
  const requestIndex = new Map<string, number>()
  const pendingResponses = new Map<string, Partial<RequestData>>()
  const requestVersions = new Map<string, number>()
  const seenClearIds = new Set<string>()
  let revision = 0
  let dataGeneration = 0
  let refreshSequence = 0
  let clearPromise: Promise<boolean> | null = null
  const selectedRequest = ref<RequestData | null>(null)
  const requestStats = reactive({
    total: 0,
    completed: 0,
    pending: 0,
    error: 0
  })
  const maxClientRequests = 5000
  const isInitialized = ref(false) // 标记是否已初始化数据
  const heartbeatInterval = ref<number | null>(null)
  const reconnectTimer = ref<number | null>(null) // 重连定时器
  const manualDisconnect = ref(false) // 标记是否为手动断开
  const connectionInfo = ref<{
    serverUrl: string
    clientCount: number
    lastConnected: string
  }>({
    serverUrl: '',
    clientCount: 0,
    lastConnected: ''
  })

  // 消息处理器
  const messageHandlers = reactive<Record<string, (message: any) => void>>({})

  // 获取WebSocket服务器地址
  const getWebSocketUrl = () => resolveWebSocketUrl('/ws')

  const rebuildRequestIndex = () => {
    requestIndex.clear()
    requests.value.forEach((request, index) => {
      requestIndex.set(String(request.id), index)
    })
  }

  const normalizeRequestData = (data: Partial<RequestData>): RequestData => {
    const headers = data.headers || {}
    const responseHeaders = data.response_headers || {}
    const responseStatus = data.response_status
    const normalizedStatus = data.status || (
      responseStatus === undefined || responseStatus === null
        ? 'pending'
        : responseStatus >= 400 ? 'error' : 'completed'
    )
    return {
      id: String(data.id || `request-${Date.now()}`),
      method: String(data.method || 'GET').toUpperCase(),
      url: String(data.url || ''),
      domain: String(data.domain || ''),
      path: String(data.path || data.url || '/'),
      headers,
      request_body: data.request_body || '',
      request_body_kind: data.request_body_kind,
      request_content_type: data.request_content_type,
      request_body_size: data.request_body_size,
      request_body_truncated: data.request_body_truncated,
      request_body_available: data.request_body_available,
      response_status: data.response_status,
      response_headers: responseHeaders,
      response_body: data.response_body || '',
      response_body_truncated: data.response_body_truncated,
      response_body_available: data.response_body_available,
      response_body_kind: data.response_body_kind,
      response_content_type: data.response_content_type,
      response_body_size: data.response_body_size,
      response_image_data_url: data.response_image_data_url,
      response_image_preview_url: data.response_image_preview_url,
      response_image_preview_skipped: data.response_image_preview_skipped,
      response_image_preview_reason: data.response_image_preview_reason,
      response_time: data.response_time,
      timestamp: Number(data.timestamp ?? Date.now() / 1000),
      status: normalizedStatus,
      source: data.source,
      replayed_from: data.replayed_from,
      replay_original_url: data.replay_original_url,
      replay_error: data.replay_error,
      resolved_ip: data.resolved_ip,
      remote_ip: data.remote_ip,
      server_ip: data.server_ip,
      client_ip: data.client_ip,
      client_address: data.client_address,
      client_addr: data.client_addr,
      remote_address: data.remote_address,
      server_address: data.server_address,
      upstream_address: data.upstream_address,
      source_address: data.source_address,
      host: data.host,
      authority: data.authority,
      server_name: data.server_name,
      protocol: data.protocol,
      scheme: data.scheme,
      tls_established: data.tls_established,
      tls_version: data.tls_version,
      cipher_suite: data.cipher_suite,
      alpn: data.alpn,
      sni: data.sni,
      request_start_timestamp: data.request_start_timestamp,
      request_end_timestamp: data.request_end_timestamp,
      response_start_timestamp: data.response_start_timestamp,
      response_end_timestamp: data.response_end_timestamp,
      server_start_timestamp: data.server_start_timestamp,
      server_tcp_setup_timestamp: data.server_tcp_setup_timestamp,
      server_tls_setup_timestamp: data.server_tls_setup_timestamp,
      dns_start_timestamp: data.dns_start_timestamp,
      dns_end_timestamp: data.dns_end_timestamp,
      dns_ms: data.dns_ms,
      connect_ms: data.connect_ms,
      tls_ms: data.tls_ms,
      request_ms: data.request_ms,
      wait_ms: data.wait_ms,
      response_ms: data.response_ms,
      timings: data.timings,
    }
  }

  const getRequestBucket = (request: RequestData) => {
    const statusCode = Number(request.response_status || 0)
    if (request.status === 'error' || statusCode >= 400) return 'error'
    if ((statusCode >= 200 && statusCode < 400) || request.status === 'completed') return 'completed'
    return 'pending'
  }

  const resetStats = () => {
    requestStats.total = 0
    requestStats.completed = 0
    requestStats.pending = 0
    requestStats.error = 0
  }

  const addStats = (request: RequestData) => {
    requestStats.total += 1
    requestStats[getRequestBucket(request)] += 1
  }

  const removeStats = (request: RequestData) => {
    requestStats.total = Math.max(0, requestStats.total - 1)
    const bucket = getRequestBucket(request)
    requestStats[bucket] = Math.max(0, requestStats[bucket] - 1)
  }

  const recalculateStats = () => {
    resetStats()
    requests.value.forEach(addStats)
  }

  const updateStatsForMutation = (before: RequestData, after: RequestData) => {
    const beforeBucket = getRequestBucket(before)
    const afterBucket = getRequestBucket(after)
    if (beforeBucket !== afterBucket) {
      requestStats[beforeBucket] = Math.max(0, requestStats[beforeBucket] - 1)
      requestStats[afterBucket] += 1
    }
  }

  const trimClientRequests = () => {
    const overflow = requests.value.length - maxClientRequests
    if (overflow <= 0) return

    const removed = requests.value.splice(0, overflow)
    removed.forEach(item => { removeStats(item); requestVersions.delete(item.id) })
    if (selectedRequest.value && removed.some(item => item.id === selectedRequest.value?.id)) selectedRequest.value = null
    rebuildRequestIndex()
  }

  const dispatchMessageHandlers = (message: any) => {
    Object.values(messageHandlers).forEach(handler => {
      try {
        handler(message)
      } catch (error) {
        console.error('Message handler error:', error)
      }
    })
  }

  // 连接WebSocket
  const connect = () => {
    if (
      ws.value
      && (ws.value.readyState === WebSocket.OPEN || ws.value.readyState === WebSocket.CONNECTING)
    ) {
      return
    }

    // 重置手动断开标志
    manualDisconnect.value = false
    if (reconnectTimer.value) {
      clearTimeout(reconnectTimer.value)
      reconnectTimer.value = null
    }

    try {
      const wsUrl = getWebSocketUrl()
      connectionInfo.value.serverUrl = wsUrl
      const socket = new WebSocket(wsUrl)
      ws.value = socket

      socket.onopen = () => {
        if (ws.value !== socket) return
        connected.value = true
        connectionInfo.value.lastConnected = new Date().toLocaleString()
        sendMessage({ type: 'ping' })

        // 每次重连补齐断线期间遗漏的流量；刷新期间的新消息会合并而非被覆盖。
        forceRefreshRequests(500).catch((error) => {
          console.error('初始化请求列表失败:', error)
        })

        // 获取连接状态信息
        fetchConnectionStatus()

        // 启动心跳
        startHeartbeat()
      }

      socket.onmessage = (event) => {
        if (ws.value !== socket) return
        try {
          const message = JSON.parse(event.data)
          handleMessage(message)
        } catch (error) {
          console.error('❌ 解析WebSocket消息失败:', error)
          console.error('原始消息数据:', event.data)
        }
      }

      socket.onclose = () => {
        if (ws.value !== socket) return
        ws.value = null
        connected.value = false

        // 清理心跳
        stopHeartbeat()

        // 只有在非手动断开的情况下才自动重连
        if (!manualDisconnect.value) {
          // 清理之前的重连定时器
          if (reconnectTimer.value) {
            clearTimeout(reconnectTimer.value)
          }
          reconnectTimer.value = window.setTimeout(() => {
            if (!connected.value && !manualDisconnect.value) {
              connect()
            }
            reconnectTimer.value = null
          }, 3000)
        }
      }

      socket.onerror = (error) => {
        if (ws.value !== socket) return
        console.error('❌ WebSocket错误:', error)
        connected.value = false
      }

    } catch (error) {
      console.error('Error creating WebSocket connection:', error)
    }
  }

  // 断开WebSocket连接
  const disconnect = () => {
    // 设置手动断开标志
    manualDisconnect.value = true

    // 停止心跳
    stopHeartbeat()

    // 清理重连定时器
    if (reconnectTimer.value) {
      clearTimeout(reconnectTimer.value)
      reconnectTimer.value = null
    }

    if (ws.value) {
      ws.value.close(1000, 'Manual disconnect') // 正常关闭
      ws.value = null
    }
    connected.value = false
  }

  // 发送消息
  const sendMessage = (message: any) => {
    if (ws.value && ws.value.readyState === WebSocket.OPEN) {
      ws.value.send(JSON.stringify(message))
    }
  }

  const mergeRequestData = (before: Partial<RequestData>, update: Partial<RequestData>) => {
    const defined = Object.fromEntries(Object.entries(update).filter(([, value]) => value !== undefined))
    const merged = { ...before, ...defined } as Partial<RequestData>
    // A summary refresh must not replace a hydrated body with a truncated preview.
    for (const prefix of ['request', 'response'] as const) {
      if (update[`${prefix}_body_truncated`] && before[`${prefix}_body_truncated`] === false) {
        merged[`${prefix}_body`] = before[`${prefix}_body`]
        merged[`${prefix}_body_truncated`] = false
        merged[`${prefix}_body_size`] = before[`${prefix}_body_size`]
      }
    }
    return merged
  }
  const replaceRequestsList = (requestsList: Partial<RequestData>[], sinceRevision = revision) => {
    const merged = new Map<string, RequestData>()
    for (const item of requestsList) {
      if (!item || item.id == null || item.id === '') continue
      const id = String(item.id)
      const current = getRequestById(id)
      let value = mergeRequestData(merged.get(id) || current || {}, item)
      if (current && (requestVersions.get(id) || 0) > sinceRevision) value = mergeRequestData(value, current)
      value = mergeRequestData(value, pendingResponses.get(id) || {})
      merged.set(id, normalizeRequestData(value))
      pendingResponses.delete(id)
    }
    for (const item of requests.value) {
      if ((requestVersions.get(item.id) || 0) > sinceRevision && !merged.has(item.id)) merged.set(item.id, item)
    }
    requests.value = [...merged.values()].sort((a, b) => a.timestamp - b.timestamp).slice(-maxClientRequests)
    rebuildRequestIndex()
    for (const id of requestVersions.keys()) if (!requestIndex.has(id)) requestVersions.delete(id)
    recalculateStats()
    if (selectedRequest.value) selectedRequest.value = getRequestById(selectedRequest.value.id)
    isInitialized.value = true
  }

  const clearLocalRequests = () => {
    dataGeneration++
    refreshSequence++
    requests.value = []
    requestIndex.clear()
    requestVersions.clear()
    pendingResponses.clear()
    resetStats()
    selectedRequest.value = null
    isInitialized.value = true
  }
  const applyClearConfirmation = (clearId?: string) => {
    if (clearId && seenClearIds.has(clearId)) return
    if (clearId) {
      seenClearIds.add(clearId)
      if (seenClearIds.size > 32) seenClearIds.delete(seenClearIds.values().next().value!)
    }
    clearLocalRequests()
  }

  // 处理接收到的消息
  const handleMessage = (message: any) => {
    switch (message.type) {
      case 'ping':
        // 心跳消息，自动响应pong
        sendMessage({ type: 'pong' })
        break

      case 'pong':
        // 心跳响应
        break

      case 'request':
        // 新请求
        addRequest(message.data)
        break

      case 'response':
        // 请求响应
        updateRequest(message.data)
        break

      case 'requests_list': {
        // 请求列表，按时间戳排序
        const requestsList = message.data
        if (Array.isArray(requestsList)) replaceRequestsList(requestsList)
        break
      }

      case 'requests_cleared':
        // HTTP and WebSocket acknowledge the same clear operation exactly once.
        applyClearConfirmation(message.clear_id)
        break

      case 'proxy_status':
        // 代理状态更新
        // 通知代理store更新状态
        if (message.is_running !== undefined) {
          // 触发代理状态更新事件
          window.dispatchEvent(new CustomEvent('proxy-status-update', {
            detail: {
              isRunning: message.is_running,
              port: message.port || 8889,
              host: message.host || '127.0.0.1'
            }
          }))
        }
        break

      case 'system_message':
        break

      case 'error':
        // 错误消息
        console.error('WebSocket error message:', message.message || message.error || message)
        break

      default:
        break
    }

    dispatchMessageHandlers(message)
  }

  // 添加新请求
  const addRequest = (requestData: Partial<RequestData>) => {
    if (!requestData || requestData.id == null || requestData.id === '') return false
    const requestId = String(requestData.id)
    requestVersions.set(requestId, ++revision)
    const existingIndex = requestIndex.get(requestId) ?? -1
    const pendingResponse = pendingResponses.get(requestId)
    const normalized = normalizeRequestData({ ...requestData, ...(pendingResponse || {}) })

    if (existingIndex >= 0) {
      // 更新现有请求，保持位置不变以避免列表跳动
      const before = requests.value[existingIndex]
      const after = normalizeRequestData(mergeRequestData(mergeRequestData(before, requestData), pendingResponse || {}))
      requests.value[existingIndex] = after
      updateStatsForMutation(before, after)
    } else {
      // 直接添加到末尾，新请求的时间戳应该总是最新的，不需要排序
      // 移除排序以提高性能，避免在请求量大时（700+）导致页面卡顿
      requests.value.push(normalized)
      requestIndex.set(requestId, requests.value.length - 1)
      addStats(normalized)

      trimClientRequests()
    }

    if (pendingResponse) pendingResponses.delete(requestId)
    if (selectedRequest.value?.id === requestId) selectedRequest.value = getRequestById(requestId)
    return true
  }

  // 更新请求
  const updateRequest = (responseData: any) => {
    if (!responseData || responseData.id == null || responseData.id === '') return false
    const requestId = String(responseData.id)
    requestVersions.set(requestId, ++revision)
    const index = requestIndex.get(requestId) ?? -1
    if (index >= 0) {
      // 保持原有时间戳，避免排序变化
      const before = requests.value[index]
      const originalTimestamp = before.timestamp
      const after = normalizeRequestData(mergeRequestData(before, {
        ...responseData,
        timestamp: originalTimestamp // 保持原有时间戳
      }))
      requests.value[index] = after
      updateStatsForMutation(before, after)

      // 如果当前选中的请求被更新，也更新选中状态
      if (selectedRequest.value && String(selectedRequest.value.id) === requestId) {
        selectedRequest.value = after
      }
      return true
    }
    pendingResponses.set(requestId, { ...(pendingResponses.get(requestId) || {}), ...responseData })
    if (pendingResponses.size > maxClientRequests) {
      const oldest = pendingResponses.keys().next().value!
      pendingResponses.delete(oldest)
      if (!requestIndex.has(oldest)) requestVersions.delete(oldest)
    }
    return false
  }

  // 选择请求
  const selectRequest = (request: RequestData) => {
    selectedRequest.value = getRequestById(request.id)
  }

  // 清空请求
  const clearRequests = (): Promise<boolean> => {
    if (clearPromise) return clearPromise
    const generation = dataGeneration
    const task = (async () => {
      const response = await fetch(resolveBackendUrl('/api/requests/'), { method: 'DELETE', signal: AbortSignal.timeout(10000) })
      const payload = await response.json().catch(() => ({}))
      if (!response.ok || payload.success === false) throw new Error(`清空请求列表失败：${payload.detail || payload.message || `HTTP ${response.status}`}`)
      if (payload.clear_id) applyClearConfirmation(payload.clear_id)
      else if (generation === dataGeneration) clearLocalRequests() // Older backends without clear_id.
      return true
    })()
    clearPromise = task
    void task.then(() => { clearPromise = null }, () => { clearPromise = null })
    return task
  }

  // 强制刷新请求列表
  const forceRefreshRequests = async (limit: number = 500) => {
    const sequence = ++refreshSequence
    const generation = dataGeneration
    const sinceRevision = revision
    const encodedLimit = encodeURIComponent(String(Math.min(maxClientRequests, Math.max(1, Number(limit) || 500))))
    const liveResponse = await fetch(resolveBackendUrl(`/api/requests/live?limit=${encodedLimit}`), { signal: AbortSignal.timeout(10000) })
    const livePayload = liveResponse.ok ? await liveResponse.json().catch(() => ({})) : {}
    const liveValid = liveResponse.ok && livePayload.success !== false && Array.isArray(livePayload.requests)
    const liveRequests = liveValid ? livePayload.requests : []
    const apply = (items: Partial<RequestData>[]) => {
      if (sequence !== refreshSequence || generation !== dataGeneration) return false
      replaceRequestsList(items, sinceRevision)
      return true
    }
    if (liveRequests.length > 0) return apply(liveRequests)
    const historyResponse = await fetch(resolveBackendUrl(`/api/requests/?page=1&page_size=${encodedLimit}`), { signal: AbortSignal.timeout(10000) })
    const historyPayload = historyResponse.ok ? await historyResponse.json().catch(() => ({})) : {}
    const historyRequests = Array.isArray(historyPayload.requests) ? historyPayload.requests : historyPayload.data
    if (historyResponse.ok && historyPayload.success !== false && Array.isArray(historyRequests)) return apply(historyRequests)
    // Invalid/missing history is not an empty history. Keep the visible data on failure.
    throw new Error(`刷新请求列表失败：${historyPayload.detail || historyPayload.message || `HTTP ${historyResponse.status}`}`)
  }

  // 获取请求统计
  const getRequestStats = () => {
    return {
      total: requestStats.total,
      completed: requestStats.completed,
      pending: requestStats.pending,
      error: requestStats.error
    }
  }

  const getRequestById = (id: string | number) => {
    const index = requestIndex.get(String(id))
    return index === undefined ? null : requests.value[index] || null
  }

  const upsertRequest = (requestData: Partial<RequestData>) => {
    return addRequest(requestData)
  }

  const fetchRequestDetail = async (id: string | number) => {
    const generation = dataGeneration
    const requestId = String(id)
    const version = requestVersions.get(requestId)
    const response = await fetch(resolveBackendUrl(`/api/requests/${encodeURIComponent(requestId)}`))
    const payload = await response.json().catch(() => ({}))
    if (!response.ok) {
      const detail = payload.detail
      const message = typeof detail === 'string' ? detail : detail?.message
      throw new Error(message || `获取请求详情失败：HTTP ${response.status}`)
    }

    if (generation !== dataGeneration) return null
    if (String(payload.id) !== requestId) throw new Error('请求详情标识不匹配')
    const latest = getRequestById(requestId)
    const detail = latest && requestVersions.get(requestId) !== version ? mergeRequestData(payload, latest) : payload
    addRequest(detail)
    const merged = getRequestById(requestId)
    if (selectedRequest.value && String(selectedRequest.value.id) === requestId) {
      selectedRequest.value = merged
    }
    return merged
  }

  // 按域名分组请求
  const getRequestsByDomain = () => {
    const domainMap = new Map<string, RequestData[]>()

    requests.value.forEach(request => {
      const domain = request.domain
      if (!domainMap.has(domain)) {
        domainMap.set(domain, [])
      }
      domainMap.get(domain)!.push(request)
    })

    return Array.from(domainMap.entries()).map(([domain, requests]) => ({
      domain,
      requests,
      count: requests.length
    }))
  }

  // 添加消息处理器
  const addMessageHandler = (name: string, handler: (message: any) => void) => {
    messageHandlers[name] = handler
  }

  // 移除消息处理器
  const removeMessageHandler = (name: string) => {
    delete messageHandlers[name]
  }

  // 获取连接状态信息
  const fetchConnectionStatus = async () => {
    try {
      const response = await fetch(resolveBackendUrl('/ws/status'))
      if (response.ok) {
        const data = await response.json()
        connectionInfo.value.clientCount = data.connection_count || 0
      }
    } catch (error) {
      console.error('Failed to fetch connection status:', error)
    }
  }

  // 手动刷新连接状态
  const refreshConnectionStatus = () => {
    fetchConnectionStatus()
  }

  // 启动心跳
  const startHeartbeat = () => {
    stopHeartbeat() // 先停止之前的心跳
    heartbeatInterval.value = window.setInterval(() => {
      if (connected.value && ws.value && ws.value.readyState === WebSocket.OPEN) {
        sendMessage({ type: 'ping' })
      }
    }, 30000) // 每30秒发送一次心跳
  }

  // 停止心跳
  const stopHeartbeat = () => {
    if (heartbeatInterval.value) {
      clearInterval(heartbeatInterval.value)
      heartbeatInterval.value = null
    }
  }

  return {
    connected,
    ws,
    requests,
    selectedRequest,
    connectionInfo,
    isInitialized,
    connect,
    disconnect,
    sendMessage,
    selectRequest,
    clearRequests,
    forceRefreshRequests,
    getRequestStats,
    getRequestById,
    upsertRequest,
    fetchRequestDetail,
    getRequestsByDomain,
    addMessageHandler,
    removeMessageHandler,
    refreshConnectionStatus,
    getWebSocketUrl
  }
})
