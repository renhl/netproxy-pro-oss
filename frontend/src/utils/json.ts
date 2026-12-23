/**
 * JSON工具函数
 */

/**
 * 检查字符串是否为有效的JSON
 */
export function isValidJson(str: string): boolean {
  try {
    JSON.parse(str)
    return true
  } catch (error) {
    return false
  }
}

/**
 * 格式化 JSON 字符串
 */
export function formatJson(json: string | object, indent: number = 2): string {
  try {
    if (typeof json === 'string') {
      const parsed = JSON.parse(json)
      return JSON.stringify(parsed, null, indent)
    } else {
      return JSON.stringify(json, null, indent)
    }
  } catch (error) {
    return String(json)
  }
}

/**
 * 压缩 JSON 字符串
 */
export function minifyJson(json: string | object): string {
  try {
    if (typeof json === 'string') {
      const parsed = JSON.parse(json)
      return JSON.stringify(parsed)
    } else {
      return JSON.stringify(json)
    }
  } catch (error) {
    return String(json)
  }
}

/**
 * 安全地解析JSON
 */
export function safeParseJson(str: string, defaultValue: any = null): any {
  try {
    return JSON.parse(str)
  } catch (error) {
    return defaultValue
  }
}

/**
 * 获取JSON数据的类型
 */
export function getJsonType(data: any): string {
  if (data === null) return 'null'
  if (Array.isArray(data)) return 'array'
  if (typeof data === 'object') return 'object'
  return typeof data
}

/**
 * 计算JSON数据的大小（字节）
 */
export function getJsonSize(data: any): number {
  try {
    const jsonString = typeof data === 'string' ? data : JSON.stringify(data)
    return new Blob([jsonString]).size
  } catch (error) {
    return 0
  }
}

/**
 * 格式化文件大小
 */
export function formatFileSize(bytes: number): string {
  if (bytes === 0) return '0 B'
  
  const k = 1024
  const sizes = ['B', 'KB', 'MB', 'GB']
  const i = Math.floor(Math.log(bytes) / Math.log(k))
  
  return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i]
}

/**
 * 深度克隆JSON对象
 */
export function deepClone<T>(obj: T): T {
  try {
    return JSON.parse(JSON.stringify(obj))
  } catch (error) {
    console.error('Deep clone failed:', error)
    return obj
  }
}

/**
 * 比较两个JSON对象是否相等
 */
export function isJsonEqual(obj1: any, obj2: any): boolean {
  try {
    return JSON.stringify(obj1) === JSON.stringify(obj2)
  } catch (error) {
    return false
  }
}

/**
 * 提取JSON中的指定路径的值
 */
export function getJsonValue(obj: any, path: string): any {
  try {
    return path.split('.').reduce((current, key) => {
      return current && current[key] !== undefined ? current[key] : undefined
    }, obj)
  } catch (error) {
    return undefined
  }
}

/**
 * 设置JSON中的指定路径的值
 */
export function setJsonValue(obj: any, path: string, value: any): any {
  try {
    const keys = path.split('.')
    const lastKey = keys.pop()
    const target = keys.reduce((current, key) => {
      if (!current[key] || typeof current[key] !== 'object') {
        current[key] = {}
      }
      return current[key]
    }, obj)
    
    if (lastKey) {
      target[lastKey] = value
    }
    
    return obj
  } catch (error) {
    console.error('Set JSON value failed:', error)
    return obj
  }
}

/**
 * 验证JSON Schema（简单版本）
 */
export function validateJsonSchema(data: any, schema: any): { valid: boolean; errors: string[] } {
  const errors: string[] = []
  
  try {
    // 简单的类型验证
    if (schema.type) {
      const actualType = getJsonType(data)
      if (actualType !== schema.type) {
        errors.push(`期望类型为 ${schema.type}，实际为 ${actualType}`)
      }
    }
    
    // 数组长度验证
    if (schema.type === 'array' && schema.maxItems && Array.isArray(data)) {
      if (data.length > schema.maxItems) {
        errors.push(`数组长度 ${data.length} 超过最大值 ${schema.maxItems}`)
      }
    }
    
    if (schema.type === 'array' && schema.minItems && Array.isArray(data)) {
      if (data.length < schema.minItems) {
        errors.push(`数组长度 ${data.length} 小于最小值 ${schema.minItems}`)
      }
    }
    
    // 字符串长度验证
    if (schema.type === 'string' && typeof data === 'string') {
      if (schema.maxLength && data.length > schema.maxLength) {
        errors.push(`字符串长度 ${data.length} 超过最大值 ${schema.maxLength}`)
      }
      if (schema.minLength && data.length < schema.minLength) {
        errors.push(`字符串长度 ${data.length} 小于最小值 ${schema.minLength}`)
      }
    }
    
    return {
      valid: errors.length === 0,
      errors
    }
  } catch (error) {
    return {
      valid: false,
      errors: ['Schema 校验失败：' + String(error)]
    }
  }
}
