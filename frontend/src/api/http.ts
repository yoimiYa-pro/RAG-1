import axios, { type AxiosError } from 'axios'
import type { ApiErrorBody } from '@/types/api'

export class ApiError extends Error {
  code: string
  detail?: string

  constructor(code: string, message: string, detail?: string) {
    super(message)
    this.name = 'ApiError'
    this.code = code
    this.detail = detail
  }
}

export const http = axios.create({
  baseURL: '/api',
  timeout: 120_000,
})

http.interceptors.response.use(
  (response) => response,
  (error: AxiosError<ApiErrorBody>) => {
    const data = error.response?.data
    if (data?.message) {
      throw new ApiError(
        data.code ?? 'http_error',
        data.message,
        data.detail,
      )
    }
    throw new ApiError(
      'network_error',
      error.message || '网络请求失败',
    )
  },
)

export function getErrorMessage(err: unknown): string {
  if (err instanceof ApiError) {
    return err.message
  }
  if (err instanceof Error) {
    return err.message
  }
  return '未知错误'
}
