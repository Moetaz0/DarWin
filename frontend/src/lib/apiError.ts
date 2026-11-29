import axios from 'axios'

function responseMessage(value: unknown): string | null {
  if (typeof value === 'string') return value
  if (Array.isArray(value)) {
    const messages = value.map(responseMessage).filter((message): message is string => !!message)
    return messages.length ? messages.join(' ') : null
  }
  if (typeof value !== 'object' || value === null) return null

  const body = value as Record<string, unknown>
  if (typeof body.detail === 'string') return body.detail
  const fields = ['latitude', 'longitude']
  for (const field of fields) {
    const message = responseMessage(body[field])
    if (message) return message
  }
  return null
}

export function apiErrorMessage(
  error: unknown,
  fallback: string,
  connectionError = fallback,
  serverError = fallback,
): string {
  if (!axios.isAxiosError(error)) return fallback
  if (error.response && error.response.status >= 500) return serverError
  if (error.response) return responseMessage(error.response.data) ?? fallback
  return connectionError
}
