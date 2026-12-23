import type { MockRule } from './mockApi'

type Actions = {
  'analyze-traffic': string
  'export-requests': 'json' | 'har'
  'mock-draft': MockRule
}
type Handler<K extends keyof Actions> = (payload: Actions[K]) => unknown | Promise<unknown>
const handlers = new Map<keyof Actions, Handler<any>>()
const listeners = new Set<() => void>()

/** Page lifetimes own their handlers; unregistering an old page cannot remove a new one. */
export const registerWorkbenchAction = <K extends keyof Actions>(name: K, handler: Handler<K>) => {
  handlers.set(name, handler)
  listeners.forEach(notify => notify())
  return () => { if (handlers.get(name) === handler) handlers.delete(name) }
}

/** Wait for a lazy-loaded page to mount, not for an arbitrary 200ms timer. */
export const runWorkbenchAction = async <K extends keyof Actions>(name: K, payload: Actions[K], signal?: AbortSignal) => {
  if (signal?.aborted) throw new Error('操作已取消')
  if (!handlers.has(name)) {
    await new Promise<void>((resolve, reject) => {
      const cleanup = () => {
        clearTimeout(timeout)
        listeners.delete(ready)
        signal?.removeEventListener('abort', cancel)
      }
      const ready = () => { if (handlers.has(name)) { cleanup(); resolve() } }
      const cancel = () => { cleanup(); reject(new Error('操作已取消')) }
      const timeout = setTimeout(() => { cleanup(); reject(new Error('目标页面尚未就绪，请重试')) }, 10000)
      listeners.add(ready)
      signal?.addEventListener('abort', cancel, { once: true })
      ready()
    })
  }
  if (signal?.aborted) throw new Error('操作已取消')
  const handler = handlers.get(name)
  if (!handler) throw new Error('目标页面已关闭，请重新打开后重试')
  return handler(payload)
}
