import axios, {
  type AxiosError,
  type InternalAxiosRequestConfig,
} from 'axios'

interface RetriableRequestConfig extends InternalAxiosRequestConfig {
  _retry?: boolean
}

const api = axios.create({
  baseURL: 'http://localhost:8000/api',
  timeout: 10_000,
})

let refreshRequest: Promise<string> | null = null

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('access')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

api.interceptors.response.use(undefined, async (error: AxiosError) => {
  const config = error.config as RetriableRequestConfig | undefined
  const isAuthRequest = config?.url?.includes('/auth/login/')
    || config?.url?.includes('/auth/token/refresh/')

  if (
    error.response?.status !== 401
    || !config
    || config._retry
    || isAuthRequest
  ) {
    return Promise.reject(error)
  }

  const refresh = localStorage.getItem('refresh')
  if (!refresh) {
    localStorage.removeItem('access')
    return Promise.reject(error)
  }

  config._retry = true
  refreshRequest ??= axios
    .post<{ access: string; refresh?: string }>(
      `${api.defaults.baseURL}/auth/token/refresh/`,
      { refresh },
      { timeout: api.defaults.timeout },
    )
    .then(({ data }) => {
      localStorage.setItem('access', data.access)
      if (data.refresh) localStorage.setItem('refresh', data.refresh)
      return data.access
    })
    .catch((refreshError: unknown) => {
      localStorage.removeItem('access')
      localStorage.removeItem('refresh')
      throw refreshError
    })
    .finally(() => {
      refreshRequest = null
    })

  try {
    const access = await refreshRequest
    config.headers.Authorization = `Bearer ${access}`
    return await api(config)
  } catch {
    return Promise.reject(error)
  }
})

export default api
