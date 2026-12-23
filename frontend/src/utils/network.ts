const IPV4_PART_PATTERN = /^\d{1,3}$/

const parseIpv4Octets = (host: string): number[] | null => {
  const value = String(host || '').trim().toLowerCase()
  if (!value || value === 'localhost') return null

  const parts = value.split('.')
  if (parts.length !== 4) return null

  const octets = parts.map((part) => {
    if (!IPV4_PART_PATTERN.test(part)) return Number.NaN
    return Number(part)
  })

  if (octets.some((octet) => !Number.isInteger(octet) || octet < 0 || octet > 255)) {
    return null
  }

  return octets
}

export const isUsableLanHost = (host: string): boolean => {
  const octets = parseIpv4Octets(host)
  if (!octets) return false

  const [first, second] = octets
  if (first === 0) return false
  if (first === 10) return true
  if (first === 127) return false
  if (first === 169 && second === 254) return false
  if (first === 172 && second >= 16 && second <= 31) return true
  if (first === 192 && second === 168) return true

  return first > 0 && first < 224
}
