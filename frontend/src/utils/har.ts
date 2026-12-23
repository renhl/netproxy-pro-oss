import { decodeHtmlEntities } from './jsonDisplay'

export interface HarRequestData {
  id?: string | number
  method: string
  url: string
  headers?: Record<string, any>
  request_body?: string
  request_body_kind?: string
  request_content_type?: string
  request_body_size?: number | null
  request_body_truncated?: boolean
  response_status?: number | null
  response_headers?: Record<string, any>
  response_body?: string
  response_body_truncated?: boolean
  response_body_kind?: 'text' | 'image' | string
  response_content_type?: string
  response_body_size?: number | null
  response_time?: number | null
  timestamp?: number
}

export const HTTP_STATUS_TEXT: Record<number, string> = {
  100: 'Continue',
  101: 'Switching Protocols',
  102: 'Processing',
  103: 'Early Hints',
  200: 'OK',
  201: 'Created',
  202: 'Accepted',
  203: 'Non-Authoritative Information',
  204: 'No Content',
  205: 'Reset Content',
  206: 'Partial Content',
  207: 'Multi-Status',
  208: 'Already Reported',
  226: 'IM Used',
  300: 'Multiple Choices',
  301: 'Moved Permanently',
  302: 'Found',
  303: 'See Other',
  304: 'Not Modified',
  305: 'Use Proxy',
  307: 'Temporary Redirect',
  308: 'Permanent Redirect',
  400: 'Bad Request',
  401: 'Unauthorized',
  402: 'Payment Required',
  403: 'Forbidden',
  404: 'Not Found',
  405: 'Method Not Allowed',
  406: 'Not Acceptable',
  407: 'Proxy Authentication Required',
  408: 'Request Timeout',
  409: 'Conflict',
  410: 'Gone',
  411: 'Length Required',
  412: 'Precondition Failed',
  413: 'Payload Too Large',
  414: 'URI Too Long',
  415: 'Unsupported Media Type',
  416: 'Range Not Satisfiable',
  417: 'Expectation Failed',
  418: "I'm a Teapot",
  421: 'Misdirected Request',
  422: 'Unprocessable Entity',
  423: 'Locked',
  424: 'Failed Dependency',
  425: 'Too Early',
  426: 'Upgrade Required',
  428: 'Precondition Required',
  429: 'Too Many Requests',
  431: 'Request Header Fields Too Large',
  451: 'Unavailable For Legal Reasons',
  500: 'Internal Server Error',
  501: 'Not Implemented',
  502: 'Bad Gateway',
  503: 'Service Unavailable',
  504: 'Gateway Timeout',
  505: 'HTTP Version Not Supported',
  506: 'Variant Also Negotiates',
  507: 'Insufficient Storage',
  508: 'Loop Detected',
  510: 'Not Extended',
  511: 'Network Authentication Required'
}

export const getUtf8ByteSize = (value: string) => new TextEncoder().encode(value).length

export const decodeHtmlEntitiesForHar = (text: string) => {
  return decodeHtmlEntities(text)
}

export const getHarHeaderValue = (headers: Record<string, any> | undefined, name: string) => {
  if (!headers) return ''
  const target = name.toLowerCase()
  const match = Object.entries(headers).find(([key]) => key.toLowerCase() === target)
  return match ? String(match[1] || '') : ''
}

export const getHarResponseContentType = (request: HarRequestData) => {
  return (
    request.response_content_type ||
    getHarHeaderValue(request.response_headers, 'content-type')
  ).split(';')[0].trim().toLowerCase()
}

export const getHttpStatusText = (status: number | null | undefined) => {
  return status ? (HTTP_STATUS_TEXT[status] || '') : ''
}

export const isHarImageResponse = (request: HarRequestData) => {
  return request.response_body_kind === 'image' || getHarResponseContentType(request).startsWith('image/')
}

export const isHarBinaryResponse = (request: HarRequestData) => {
  return isHarImageResponse(request) || request.response_body_kind === 'binary'
}

export const isHarBinaryRequest = (request: HarRequestData) => {
  return request.request_body_kind === 'binary'
}

export const hasHarResponseBodySize = (request: HarRequestData) => {
  return request.response_body_size !== undefined && request.response_body_size !== null
}

export const getHarResponseComment = (request: HarRequestData) => {
  const comments = []
  if (isHarBinaryResponse(request)) comments.push('二进制或图片响应体未写入 HAR 文本字段')
  if (request.response_body_truncated) comments.push('响应体在抓包时已截断')
  return comments.join('; ')
}

export const getHarRequestComment = (request: HarRequestData) => {
  const comments = []
  if (isHarBinaryRequest(request)) comments.push('二进制请求体未写入 HAR postData 文本字段')
  if (request.request_body_truncated) comments.push('请求体在抓包时已截断')
  return comments.join('; ')
}

const getHarStartedDateTime = (request: HarRequestData) => {
  const timestamp = request.timestamp ?? Date.now() / 1000
  return new Date(timestamp * 1000).toISOString()
}

export const buildHarArchive = (requests: HarRequestData[]) => ({
  log: {
    version: '1.2',
    creator: { name: 'NetProxy Pro', version: '1.0.0' },
    entries: requests.map((request) => {
      const decodedUrl = decodeHtmlEntitiesForHar(request.url || '')
      let parsedUrl: URL | null = null
      try {
        parsedUrl = new URL(decodedUrl)
      } catch {
        parsedUrl = null
      }

      const requestHeaders = Object.entries(request.headers || {})
        .map(([name, value]) => ({ name, value: String(value) }))
      const responseHeaders = Object.entries(request.response_headers || {})
        .map(([name, value]) => ({ name, value: String(value) }))
      const requestBody = isHarBinaryRequest(request)
        ? ''
        : decodeHtmlEntitiesForHar(request.request_body || '')
      const responseBody = isHarBinaryResponse(request)
        ? ''
        : decodeHtmlEntitiesForHar(request.response_body || '')
      const requestBodySize = isHarBinaryRequest(request) && request.request_body_size !== undefined && request.request_body_size !== null
        ? Number(request.request_body_size)
        : getUtf8ByteSize(requestBody)
      const responseBodySize = hasHarResponseBodySize(request)
        ? Number(request.response_body_size)
        : getUtf8ByteSize(responseBody)
      const requestComment = getHarRequestComment(request)
      const responseComment = getHarResponseComment(request)
      const queryString = parsedUrl
        ? Array.from(parsedUrl.searchParams.entries()).map(([name, value]) => ({ name, value }))
        : []

      return {
        startedDateTime: getHarStartedDateTime(request),
        time: request.response_time ?? 0,
        request: {
          method: request.method,
          url: decodedUrl,
          httpVersion: 'HTTP/1.1',
          cookies: [],
          headers: requestHeaders,
          queryString,
          headersSize: -1,
          bodySize: requestBodySize,
          ...(requestComment ? { comment: requestComment } : {}),
          ...(requestBody ? {
            postData: {
              mimeType: getHarHeaderValue(request.headers, 'content-type') || request.request_content_type || 'text/plain',
              text: requestBody
            }
          } : {})
        },
        response: {
          status: request.response_status ?? 0,
          statusText: getHttpStatusText(request.response_status),
          httpVersion: 'HTTP/1.1',
          cookies: [],
          headers: responseHeaders,
          content: {
            size: responseBodySize,
            mimeType: getHarResponseContentType(request) || 'text/plain',
            text: responseBody,
            ...(responseComment ? { comment: responseComment } : {})
          },
          redirectURL: getHarHeaderValue(request.response_headers, 'location') || '',
          headersSize: -1,
          bodySize: responseBodySize
        },
        cache: {},
        timings: { send: 0, wait: request.response_time ?? 0, receive: 0 }
      }
    })
  }
})
