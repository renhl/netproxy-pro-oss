import { ref } from 'vue'
import { secureAIRequest } from './aiAccess'
export interface AIExtension { id: string; kind: 'skill' | 'mcp' | 'plan'; name: string; revision: number; hash: string; enabled: boolean; document?: string; references?: {name: string; content: string}[]; warnings?: string[]; [key: string]: any }
export const extensionRevision = ref(0)
export const extensionChanged = () => { extensionRevision.value++ }
const base = '/ai/extensions'
export const extensionApi = {
  list: (): Promise<AIExtension[]> => secureAIRequest('get', `${base}/resources`),
  save: (kind: string, value: any, id?: string, revision?: number): Promise<AIExtension> => secureAIRequest('post', `${base}/resources`, { kind, value, id, revision, confirmed: true }),
  preview: (source: any) => secureAIRequest('post', `${base}/import-preview`, source),
  import: (preview_id: string) => secureAIRequest('post', `${base}/import-commit`, { preview_id, confirmed: true }),
  remove: (row: AIExtension) => secureAIRequest('post', `${base}/resources/${row.id}/delete`, { revision: row.revision, confirmed: true }),
  export: (id: string) => secureAIRequest('get', `${base}/resources/${id}/export`),
  versions: (id: string) => secureAIRequest('get', `${base}/resources/${id}/versions`),
  restore: (row: AIExtension, target_revision: number) => secureAIRequest('post', `${base}/resources/${row.id}/restore`, { revision: row.revision, target_revision, confirmed: true }),
  resolvePlan: (row: AIExtension) => secureAIRequest('get', `${base}/plans/${row.id}/resolve?revision=${row.revision}`),
  discover: (row: AIExtension, signal?: AbortSignal, plan: any = {}) => secureAIRequest('post', `${base}/mcp/discover`, { resource_id: row.id, revision: row.revision, confirmed: true, ...plan }, signal),
  collect: (row: AIExtension, catalog_id: string, tool: string, args: any, signal?: AbortSignal, plan: any = {}) => secureAIRequest('post', `${base}/mcp/collect`, { resource_id: row.id, revision: row.revision, catalog_id, tool, arguments: args, confirmed: true, ...plan }, signal),
  prepare: (data: any) => secureAIRequest('post', `${base}/prepare`, data),
  analyze: (data: any, signal?: AbortSignal) => secureAIRequest('post', `${base}/analyze`, { ...data, confirmed: true }, signal, 240000),
}
export const mcpWarning = (row: AIExtension) => `${row.transport === 'workspace' ? `读取项目：${row.root}` : row.transport === 'http' ? `连接服务：${row.url}` : `启动程序：${row.command}\n参数：${JSON.stringify(row.args || [])}`}\n本机第三方进程以当前用户权限运行，不是只读沙箱。服务声明“只读”不代表已验证；只连接可信服务。不会调用模型，但服务自身可能产生费用或修改外部数据。`
