import dayjs from 'dayjs'
import utc from 'dayjs/plugin/utc'
import timezone from 'dayjs/plugin/timezone'

// 扩展dayjs插件
dayjs.extend(utc)
dayjs.extend(timezone)

/**
 * 统一的时间格式化工具
 * 解决时区时差问题
 */

/**
 * 格式化时间戳（秒）为本地时间
 * @param timestamp 时间戳（秒）
 * @param format 格式字符串，默认为 'YYYY-MM-DD HH:mm:ss'
 * @returns 格式化后的时间字符串
 */
export const formatTimestamp = (timestamp: number, format: string = 'YYYY-MM-DD HH:mm:ss'): string => {
  if (timestamp === undefined || timestamp === null || Number.isNaN(timestamp)) return '-'
  // 将秒时间戳转换为毫秒，然后转换为本地时间
  return dayjs.unix(timestamp).format(format)
}

/**
 * 格式化ISO日期字符串为本地时间
 * @param dateString ISO日期字符串
 * @param format 格式字符串，默认为 'YYYY-MM-DD HH:mm:ss'
 * @returns 格式化后的时间字符串
 */
export const formatDateTime = (dateString: string, format: string = 'YYYY-MM-DD HH:mm:ss'): string => {
  if (!dateString) return '-'
  // 解析ISO字符串并转换为本地时间
  return dayjs(dateString).format(format)
}

/**
 * 格式化毫秒时间戳为本地时间
 * @param timestamp 时间戳（毫秒）
 * @param format 格式字符串，默认为 'YYYY-MM-DD HH:mm:ss'
 * @returns 格式化后的时间字符串
 */
export const formatMillisTimestamp = (timestamp: number, format: string = 'YYYY-MM-DD HH:mm:ss'): string => {
  if (timestamp === undefined || timestamp === null || Number.isNaN(timestamp)) return '-'
  return dayjs(timestamp).format(format)
}

/**
 * 获取当前时间戳（秒）
 * @returns 当前时间戳（秒）
 */
export const getCurrentTimestamp = (): number => {
  return dayjs().unix()
}

/**
 * 获取当前时间戳（毫秒）
 * @returns 当前时间戳（毫秒）
 */
export const getCurrentMillisTimestamp = (): number => {
  return dayjs().valueOf()
}

/**
 * 计算时间差（人性化显示）
 * @param startTime 开始时间（ISO字符串或时间戳）
 * @param endTime 结束时间（ISO字符串或时间戳），默认为当前时间
 * @returns 时间差描述
 */
export const getTimeDifference = (startTime: string | number, endTime?: string | number): string => {
  const start = typeof startTime === 'string' ? dayjs(startTime) : dayjs.unix(startTime)
  const end = endTime ? (typeof endTime === 'string' ? dayjs(endTime) : dayjs.unix(endTime)) : dayjs()
  
  const diffInSeconds = end.diff(start, 'second')
  
  if (diffInSeconds < 60) {
    return `${diffInSeconds}秒`
  } else if (diffInSeconds < 3600) {
    return `${Math.floor(diffInSeconds / 60)}分钟`
  } else if (diffInSeconds < 86400) {
    return `${Math.floor(diffInSeconds / 3600)}小时`
  } else {
    return `${Math.floor(diffInSeconds / 86400)}天`
  }
}

/**
 * 格式化相对时间（如：2分钟前）
 * @param time 时间（ISO字符串或时间戳）
 * @returns 相对时间描述
 */
export const formatRelativeTime = (time: string | number): string => {
  const target = typeof time === 'string' ? dayjs(time) : dayjs.unix(time)
  const now = dayjs()
  
  const diffInSeconds = now.diff(target, 'second')
  
  if (diffInSeconds < 60) {
    return '刚刚'
  } else if (diffInSeconds < 3600) {
    return `${Math.floor(diffInSeconds / 60)}分钟前`
  } else if (diffInSeconds < 86400) {
    return `${Math.floor(diffInSeconds / 3600)}小时前`
  } else if (diffInSeconds < 2592000) { // 30天
    return `${Math.floor(diffInSeconds / 86400)}天前`
  } else {
    return target.format('YYYY-MM-DD')
  }
}

/**
 * 验证时间字符串是否有效
 * @param timeString 时间字符串
 * @returns 是否有效
 */
export const isValidTime = (timeString: string): boolean => {
  return dayjs(timeString).isValid()
}

/**
 * 将本地时间转换为UTC时间戳（用于发送到后端）
 * @param localTime 本地时间字符串
 * @returns UTC时间戳（秒）
 */
export const localTimeToUTCTimestamp = (localTime: string): number => {
  return dayjs(localTime).utc().unix()
}

/**
 * 将UTC时间戳转换为本地时间
 * @param utcTimestamp UTC时间戳（秒）
 * @param format 格式字符串
 * @returns 本地时间字符串
 */
export const utcTimestampToLocalTime = (utcTimestamp: number, format: string = 'YYYY-MM-DD HH:mm:ss'): string => {
  return dayjs.unix(utcTimestamp).format(format)
}
