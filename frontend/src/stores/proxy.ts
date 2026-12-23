import { defineStore } from 'pinia'
import { ref } from 'vue'
import { useWebSocketStore } from './websocket'
import request, { getApiErrorMessage } from '@/utils/request'

type ProxyResult = { success: boolean; message?: string; isRunning?: boolean; host?: string; port?: number }
const silent = { netproxySilentError: true } as any

export const useProxyStore = defineStore('proxy', () => {
  const isRunning = ref(false)
  const host = ref('127.0.0.1')
  const port = ref(8889)
  const statusKnown = ref(false)
  const statusError = ref('尚未获取代理状态')
  const operationPending = ref(false)
  const wsStore = useWebSocketStore()
  let revision = 0
  let statusPromise: Promise<ProxyResult> | null = null

  const setAddress = (data: any) => {
    if (typeof data?.host === 'string' && data.host.trim()) host.value = data.host
    const nextPort = Number(data?.port)
    if (Number.isInteger(nextPort) && nextPort >= 1 && nextPort <= 65535) port.value = nextPort
  }
  const snapshot = (message?: string): ProxyResult => ({ success: true, message, isRunning: isRunning.value, host: host.value, port: port.value })
  const markUnknown = (message: string): ProxyResult => {
    statusKnown.value = false
    statusError.value = message
    return { success: false, message }
  }
  // Shared, silent, single-flight polling. A stale read cannot overwrite a later write.
  const fetchStatus = (): Promise<ProxyResult> => {
    if (operationPending.value) return Promise.resolve({ success: false, message: '代理操作进行中' })
    if (statusPromise) return statusPromise
    const version = revision
    const task = (async (): Promise<ProxyResult> => {
      try {
        const response = await request.get('/proxy/status', silent)
        if (version !== revision) return { success: false, message: '代理状态已变化，等待下次刷新' }
        const data = response.data
        if (data?.success === false || typeof data?.is_running !== 'boolean') return markUnknown(data?.message || '代理状态响应无效')
        isRunning.value = data.is_running
        setAddress(data)
        statusKnown.value = true
        statusError.value = ''
        return snapshot('获取代理状态成功')
      } catch (error) {
        if (version !== revision) return { success: false, message: '代理状态已变化' }
        return markUnknown(getApiErrorMessage(error, '获取代理状态失败'))
      }
    })()
    statusPromise = task
    void task.finally(() => { if (statusPromise === task) statusPromise = null })
    return task
  }
  const getProxyStatus = fetchStatus
  const mutate = async (operation: () => Promise<ProxyResult>): Promise<ProxyResult> => {
    if (operationPending.value) return { success: false, message: '代理操作正在进行，请稍候' }
    operationPending.value = true
    revision++
    statusPromise = null
    statusKnown.value = false
    try { return await operation() }
    catch (error) { return markUnknown(getApiErrorMessage(error, '代理操作失败')) }
    finally { revision++; statusPromise = null; operationPending.value = false }
  }
  const startProxy = () => mutate(async () => {
    const response = await request.post('/proxy/start', { host: host.value, port: port.value }, silent)
    if (response.data?.success !== true) return markUnknown(response.data?.message || '代理启动失败')
    isRunning.value = true
    statusKnown.value = true
    statusError.value = ''
    return snapshot(response.data.message || '代理已启动')
  })
  const stopProxy = () => mutate(async () => {
    const response = await request.post('/proxy/stop', undefined, silent)
    if (response.data?.success !== true) return markUnknown(response.data?.message || '代理停止失败')
    isRunning.value = false
    statusKnown.value = true
    statusError.value = ''
    return snapshot(response.data.message || '代理已停止')
  })
  const getProxyStatusWS = () => wsStore.sendMessage({ type: 'get_proxy_status' })
  const getProxyConfig = async () => {
    try {
      const response = await request.get('/proxy/config', silent)
      if (!response.data || response.data.success === false) return null
      setAddress(response.data)
      return response.data
    } catch { return null }
  }
  const updateProxyConfig = (newHost: string, newPort: number) => mutate(async () => {
    const response = await request.put('/proxy/config', { host: newHost, port: newPort }, silent)
    if (response.data?.success === false) return markUnknown(response.data.message || '代理配置更新失败')
    setAddress({ host: newHost, port: newPort })
    return { success: true, message: '代理配置更新成功' }
  })
  return { isRunning, host, port, statusKnown, statusError, operationPending, startProxy, stopProxy, getProxyStatusWS, getProxyStatus, fetchStatus, getProxyConfig, updateProxyConfig }
})
