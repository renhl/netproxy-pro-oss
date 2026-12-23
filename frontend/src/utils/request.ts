import axios from 'axios'
import { ElMessage } from 'element-plus'
import { validateApiPath } from '@/config/api'

const normalizeBaseUrl = (value: string) => value.replace(/\/+$/, '')

export const resolveApiBaseURL = () => {
  const envBase = String(import.meta.env.VITE_API_BASE_URL || '').trim()
  if (envBase) {
    const normalized = normalizeBaseUrl(envBase)
    return normalized.endsWith('/api') ? normalized : `${normalized}/api`
  }

  if (typeof window === 'undefined') return '/api'

  const { protocol, port } = window.location
  if (protocol === 'file:') return 'http://127.0.0.1:8090/api'
  if (port === '8090') return '/api'

  return '/api'
}

export const resolveApiUrl = (path: string) => {
  if (/^https?:\/\//i.test(path)) return path
  const base = resolveApiBaseURL()
  const cleanPath = path.replace(/^\/+/, '')
  const apiPath = cleanPath.startsWith('api/') ? cleanPath.slice(4) : cleanPath
  return `${base}/${apiPath.replace(/^\/+/, '')}`
}

export const resolveBackendUrl = (path: string) => {
  if (/^https?:\/\//i.test(path)) return path
  const base = resolveApiBaseURL().replace(/\/api$/i, '')
  const cleanPath = path.startsWith('/') ? path : `/${path}`
  return `${base}${cleanPath}`
}

export const resolveWebSocketUrl = (path = '/ws') => {
  const envWs = String(import.meta.env.VITE_WS_BASE_URL || '').trim()
  if (envWs) {
    return `${normalizeBaseUrl(envWs)}${path.startsWith('/') ? path : `/${path}`}`
  }

  const backendUrl = resolveBackendUrl(path)
  if (/^https?:\/\//i.test(backendUrl)) {
    return backendUrl.replace(/^http:/i, 'ws:').replace(/^https:/i, 'wss:')
  }

  if (typeof window === 'undefined') {
    return `ws://127.0.0.1:8090${path.startsWith('/') ? path : `/${path}`}`
  }

  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  const host = window.location.host || '127.0.0.1:8090'
  const cleanPath = backendUrl.startsWith('/') ? backendUrl : `/${backendUrl}`
  return `${protocol}//${host}${cleanPath}`
}

export const apiFetch = (path: string, init?: RequestInit) => fetch(resolveApiUrl(path), init)

const stringifyApiErrorDetail = (value: any) => {
  if (value === undefined || value === null || value === '') return ''
  if (typeof value === 'string') return value
  if (Array.isArray(value)) {
    return value
      .map((item) => stringifyApiErrorDetail(item?.msg || item?.message || item))
      .filter(Boolean)
      .join('；')
  }
  if (typeof value === 'object') {
    return value.msg || value.message || value.error || JSON.stringify(value)
  }
  return String(value)
}

export const getApiErrorMessage = (error: any, fallback = '请求失败') => {
  const text = String(error?.message || '').toLowerCase()
  if (error?.code === 'ECONNABORTED' || text.includes('timeout')) {
    return String(error?.config?.url || '').includes('/ai/')
      ? '请求超时：AI 服务商可能仍在响应，请稍后重试或调大服务商超时时间'
      : '请求超时，请检查服务连接；写入操作请先确认结果，避免重复提交'
  }

  const data = error?.response?.data
  if (data) {
    const detail = data.detail || data.message || data.error || data.provider_error
    if (detail) return stringifyApiErrorDetail(detail)
    if (typeof data === 'string') return data
  }

  if (error?.request) {
    return '后端连接暂不可用，请确认 NetProxy Pro 服务已启动，并检查接口地址与端口配置'
  }

  return error?.message || fallback
}

const normalizeRequestPath = (url?: string) => {
  if (!url || /^https?:\/\//i.test(url)) return url
  return url.replace(/^\/?api(?=\/|$)/i, '')
}

export const installGlobalApiBridges = () => {
  if (typeof window === 'undefined') return

  const backendRoot = resolveApiBaseURL().replace(/\/api$/i, '')
  axios.defaults.baseURL = backendRoot || undefined

  const bridgeKey = '__netproxyFetchBaseBridgeInstalled'
  if ((window as any)[bridgeKey]) return

  const nativeFetch = window.fetch.bind(window)
  window.fetch = ((input: RequestInfo | URL, init?: RequestInit) => {
    if (typeof input === 'string') {
      if (input.startsWith('/api/')) {
        return nativeFetch(resolveApiUrl(input), init)
      }
      if (input.startsWith('/ws/')) {
        return nativeFetch(resolveBackendUrl(input), init)
      }
    } else if (input instanceof URL) {
      const value = input.toString()
      const apiPrefix = `${input.origin}/api/`
      if (input.origin === window.location.origin && value.startsWith(apiPrefix)) {
        return nativeFetch(resolveApiUrl(value.slice(input.origin.length)), init)
      }
    }
    return nativeFetch(input, init)
  }) as typeof window.fetch

  ;(window as any)[bridgeKey] = true
}

// 创建axios实例
const request = axios.create({
  baseURL: resolveApiBaseURL(),
  timeout: 10000,
  headers: {
    'Content-Type': 'application/json'
  }
})

// 请求拦截器
request.interceptors.request.use(
  (config) => {
    config.url = normalizeRequestPath(config.url)
    if (import.meta.env.DEV && config.url) {
      validateApiPath(config.url)
    }
    return config
  },
  (error) => {
    console.error('Request error:', error)
    return Promise.reject(error)
  }
)

// 响应拦截器
request.interceptors.response.use(
  (response) => response,
  (error) => {
    const silentError = Boolean((error.config as any)?.netproxySilentError)
    if (silentError || axios.isCancel(error)) return Promise.reject(error)
    console.error('Response error:', error)

    if (error.response) {
      const { status, data } = error.response
      const msgMap: Record<number, string> = {
        400: data.detail || '请求参数错误',
        401: '未授权访问',
        403: '拒绝访问',
        404: '请求的资源不存在',
        500: '服务器内部错误',
        502: '网关错误',
        503: '服务不可用',
        504: '网关超时'
      }
      ElMessage.error(getApiErrorMessage(error, msgMap[status] || '请求失败'))
    } else if (error.request) {
      ElMessage.error(getApiErrorMessage(error, '网络连接失败，请检查网络'))
    } else {
      ElMessage.error(getApiErrorMessage(error, '请求配置错误'))
    }
    
    return Promise.reject(error)
  }
)

export default request
