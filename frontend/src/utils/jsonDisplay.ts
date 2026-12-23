const HTML_ENTITY_MAP: Record<string, string> = {
  amp: '&',
  lt: '<',
  gt: '>',
  quot: '"',
  apos: "'",
  nbsp: ' ',
}

const decodeNumericHtmlEntity = (entity: string, original: string): string => {
  const radix = entity.toLowerCase().startsWith('#x') ? 16 : 10
  const numericText = radix === 16 ? entity.slice(2) : entity.slice(1)
  const codePoint = Number.parseInt(numericText, radix)

  if (!Number.isFinite(codePoint) || codePoint <= 0 || codePoint > 0x10ffff) {
    return original
  }

  try {
    return String.fromCodePoint(codePoint)
  } catch {
    return original
  }
}

export const decodeHtmlEntities = (text: string): string => {
  if (!text || typeof text !== 'string') return ''

  let decoded = text
  for (let pass = 0; pass < 2; pass += 1) {
    const next = decoded.replace(/&(#\d+|#x[0-9a-f]+|[a-z]+);/gi, (match, entity: string) => {
      const normalized = entity.toLowerCase()
      if (normalized.startsWith('#')) return decodeNumericHtmlEntity(normalized, match)
      return HTML_ENTITY_MAP[normalized] ?? match
    })

    if (next === decoded) break
    decoded = next
  }

  return decoded
}

export const escapeHtml = (text: string): string => {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}

export const highlightJson = (json: string): string => {
  if (!json || typeof json !== 'string') return ''

  return json
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/("(\\u[a-zA-Z0-9]{4}|\\[^u]|[^\\"])*"(\s*:)?|\b(true|false|null)\b|-?\d+(?:\.\d*)?(?:[eE][+-]?\d+)?)/g, (match) => {
      let cls = 'json-number'
      if (/^"/.test(match)) {
        if (/:$/.test(match)) {
          cls = 'json-key'
        } else {
          cls = 'json-string'
        }
      } else if (/true|false/.test(match)) {
        cls = 'json-boolean'
      } else if (/null/.test(match)) {
        cls = 'json-null'
      }
      return `<span class="${cls}">${match}</span>`
    })
}
