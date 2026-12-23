/**
 * API 配置文件
 * 统一管理所有API端点，避免路径重复问题
 */

// API 基础配置
export const API_CONFIG = {
  // 基础URL - 由request工具的baseURL处理，这里不需要/api前缀
  BASE_URL: '',
  
  // API 端点定义
  ENDPOINTS: {
    // Mock 相关API
    MOCK: {
      RULES: '/mock/rules',
      RULE_BY_ID: (id: number) => `/mock/rules/${id}`,
      BATCH_OPERATION: '/mock/rules/batch',
      FROM_MONITOR: '/mock/rules/from-monitor',
      FROM_CURL: '/mock/rules/from-curl',
      AI_GENERATE: (id: number) => `/mock/rules/${id}/ai-generate`,
      STATS: '/mock/stats'
    },
    
    // 请求监控相关API
    REQUESTS: {
      LIST: '/requests',
      BY_ID: (id: number) => `/requests/${id}`,
      SAVE_TO_MOCK: '/requests/save-to-mock'
    },
    
    // 代理相关API
    PROXY: {
      STATUS: '/proxy/status',
      START: '/proxy/start',
      STOP: '/proxy/stop',
      CONFIG: '/proxy/config'
    },
    
    // 环境管理API
    ENVIRONMENTS: {
      LIST: '/environments',
      BY_ID: (id: number) => `/environments/${id}`,
      SWITCH: '/environments/switch'
    },
    
    // 场景测试API
    SCENARIOS: {
      LIST: '/scenarios',
      BY_ID: (id: number) => `/scenarios/${id}`,
      RUN: (id: number) => `/scenarios/${id}/run`
    },
    
    // WebSocket相关 (注意：WebSocket不走/api前缀)
    WEBSOCKET: {
      STATUS: '/ws/status',  // 直接路径，不经过request工具
      CONNECT: '/ws'         // WebSocket连接路径
    }
  }
}

/**
 * 获取完整的API URL
 * @param endpoint API端点
 * @param params 路径参数
 * @returns 完整的API URL
 */
export const getApiUrl = (endpoint: string, params?: Record<string, any>): string => {
  let url = API_CONFIG.BASE_URL + endpoint
  
  // 替换路径参数
  if (params) {
    Object.entries(params).forEach(([key, value]) => {
      url = url.replace(`{${key}}`, String(value))
    })
  }
  
  return url
}

/**
 * 构建查询参数
 * @param params 查询参数对象
 * @returns 查询参数字符串
 */
export const buildQueryParams = (params: Record<string, any>): string => {
  const searchParams = new URLSearchParams()
  
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') {
      searchParams.append(key, String(value))
    }
  })
  
  const queryString = searchParams.toString()
  return queryString ? `?${queryString}` : ''
}

/**
 * API路径验证函数
 * 用于开发时检查API路径是否正确
 */
export const validateApiPath = (path: string): boolean => {
  // 检查是否有重复的/api前缀
  if (path.includes('/api/api/')) {
    console.error(`❌ API路径错误: 检测到重复的/api前缀 - ${path}`)
    return false
  }
  
  // 检查是否以/api开头（在使用request工具时不应该包含）
  if (path.startsWith('/api/')) {
    console.warn(`⚠️  API路径警告: 使用request工具时不需要/api前缀 - ${path}`)
  }
  
  return true
}

// 开发环境下的API路径检查
if (import.meta.env.DEV) {
  // 检查所有预定义的端点
  const checkEndpoints = (obj: any, prefix = '') => {
    Object.entries(obj).forEach(([key, value]) => {
      if (typeof value === 'string') {
        validateApiPath(value)
      } else if (typeof value === 'function') {
        // 对于函数类型的端点，用示例参数测试
        try {
          const testPath = value(1)
          validateApiPath(testPath)
        } catch (error) {
          // 忽略测试错误
        }
      } else if (typeof value === 'object') {
        checkEndpoints(value, `${prefix}${key}.`)
      }
    })
  }
  
  checkEndpoints(API_CONFIG.ENDPOINTS)
}
