import axios from 'axios'

function readable(value: string): string | null {
  const text = value.trim()
  if (!text || text.length > 240 || text.startsWith('<')) return null
  return text
}

function fieldText(value: unknown): string | null {
  if (typeof value === 'string') return readable(value)
  if (!Array.isArray(value)) return null
  const parts = value
    .map((item) => (typeof item === 'string' ? readable(item) : null))
    .filter((item): item is string => Boolean(item))
  return parts.length > 0 ? parts.join(' ') : null
}

function messageFromBody(data: unknown): string | null {
  if (typeof data === 'string') return readable(data)
  if (!data || typeof data !== 'object' || Array.isArray(data)) return null

  const record = data as Record<string, unknown>
  if ('detail' in record) {
    const detail = fieldText(record.detail)
    if (detail) return detail
  }

  const parts = Object.entries(record)
    .map(([key, value]) => {
      const text = fieldText(value)
      return text ? `${key}: ${text}` : null
    })
    .filter((item): item is string => Boolean(item))
  return parts.length > 0 ? parts.join(' ') : null
}

export function analysisErrorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    if (error.code === 'ECONNABORTED') return 'The route analysis timed out.'
    if (!error.response) return 'The analysis service could not be reached.'
    if (error.response.status >= 500) return 'The analysis service failed.'
    return messageFromBody(error.response.data) ?? 'The route analysis could not be completed.'
  }
  if (error instanceof Error && error.message) return error.message
  return 'The route analysis could not be completed.'
}
