import { ApiError } from '@/api/http'
import { dispatchSseFrame, parseSseBuffer } from '@/api/sse'
import type { ChatStreamHandlers, SummarizeRequest } from '@/types/api'

export async function streamSummarize(
  body: SummarizeRequest,
  handlers: ChatStreamHandlers,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch('/api/summarize', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
  })

  if (!response.ok) {
    let payload: { code?: string; message?: string; detail?: string } | null = null
    try {
      payload = (await response.json()) as {
        code?: string
        message?: string
        detail?: string
      }
    } catch {
      payload = null
    }
    throw new ApiError(
      payload?.code ?? 'http_error',
      payload?.message ?? `请求失败 (${response.status})`,
      payload?.detail,
    )
  }

  const reader = response.body?.getReader()
  if (!reader) {
    throw new ApiError('stream_error', '无法读取流式响应')
  }

  const decoder = new TextDecoder()
  let buffer = ''

  for (;;) {
    const { done, value } = await reader.read()
    if (done) {
      break
    }
    buffer += decoder.decode(value, { stream: true })
    const { frames, remainder } = parseSseBuffer(buffer)
    buffer = remainder
    for (const frame of frames) {
      dispatchSseFrame(frame, handlers)
    }
  }

  if (buffer.trim()) {
    const { frames } = parseSseBuffer(`${buffer}\n\n`)
    for (const frame of frames) {
      dispatchSseFrame(frame, handlers)
    }
  }
}
