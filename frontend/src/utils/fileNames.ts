const WINDOWS_RESERVED_NAMES = new Set([
  'con',
  'prn',
  'aux',
  'nul',
  'com1',
  'com2',
  'com3',
  'com4',
  'com5',
  'com6',
  'com7',
  'com8',
  'com9',
  'lpt1',
  'lpt2',
  'lpt3',
  'lpt4',
  'lpt5',
  'lpt6',
  'lpt7',
  'lpt8',
  'lpt9',
])

export const sanitizeDownloadFilePart = (value: unknown, fallback = '数据'): string => {
  const rawText = String(value ?? '')
    .trim()
    .replace(/[\\/:*?"<>|]/g, '-')

  const text = Array.from(rawText, char => (char.charCodeAt(0) < 32 ? '-' : char))
    .join('')
    .replace(/\s+/g, ' ')
    .replace(/[-. ]+$/g, '')
    .replace(/^[-. ]+/g, '')
    .slice(0, 80)

  const safeText = text || fallback
  return WINDOWS_RESERVED_NAMES.has(safeText.toLowerCase()) ? `${safeText}-文件` : safeText
}

export const formatDownloadTimestamp = (date = new Date()): string => {
  const pad = (value: number) => String(value).padStart(2, '0')
  return [
    date.getFullYear(),
    pad(date.getMonth() + 1),
    pad(date.getDate()),
  ].join('') + '-' + [
    pad(date.getHours()),
    pad(date.getMinutes()),
    pad(date.getSeconds()),
  ].join('')
}

export const buildDownloadFileName = ({
  prefix,
  extension,
  title = '',
  date = new Date(),
}: {
  prefix: string
  extension: string
  title?: string
  date?: Date
}): string => {
  const safePrefix = sanitizeDownloadFilePart(prefix, '下载')
  const safeTitle = title ? sanitizeDownloadFilePart(title, '') : ''
  const safeExtension = sanitizeDownloadFilePart(extension, 'dat').replace(/^\.+/, '') || 'dat'
  const timestamp = formatDownloadTimestamp(date)
  const nameParts = safeTitle ? [safePrefix, safeTitle, timestamp] : [safePrefix, timestamp]
  return `${nameParts.join('-')}.${safeExtension}`
}

export const buildTrafficExportFileName = (format: 'json' | 'har', date = new Date()): string => {
  return buildDownloadFileName({
    prefix: '抓包记录',
    extension: format,
    date,
  })
}

export const buildJsonViewerFileName = (title = 'JSON 数据', date = new Date()): string => {
  return buildDownloadFileName({
    prefix: 'JSON 数据',
    title,
    extension: 'json',
    date,
  })
}
