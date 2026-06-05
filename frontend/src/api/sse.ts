import { ApiError } from '@/api/http'
import type {
  ApiErrorBody,
  ChatRequest,
  ChatStreamHandlers,
  ChatSseEventType,
  ChatSseStage,
  Citation,
} from '@/types/api'

interface ParsedSseFrame {
  event: ChatSseEventType
  data: string
}

/** Parse accumulated SSE text into complete frames. */
export function parseSseBuffer(buffer: string): {
  frames: ParsedSseFrame[]
  remainder: string
} {
  const parts = buffer.split('\n\n')
  const remainder = parts.pop() ?? ''
  const frames: ParsedSseFrame[] = []

  for (const part of parts) {
    if (!part.trim()) {
      continue
    }
    let event: ChatSseEventType = 'token'
    const dataLines: string[] = []
    for (const line of part.split('\n')) {
      if (line.startsWith('event:')) {
        event = line.slice(6).trim() as ChatSseEventType
      } else if (line.startsWith('data:')) {
        dataLines.push(line.slice(5).trim())
      }
    }
    if (dataLines.length > 0) {
      frames.push({ event, data: dataLines.join('\n') })
    }
  }

  return { frames, remainder }
}

/** Dispatch a single SSE frame to handlers. */
export function dispatchSseFrame(
  frame: ParsedSseFrame,
  handlers: ChatStreamHandlers,
): void {
  const payload = JSON.parse(frame.data) as Record<string, unknown>

  switch (frame.event) {
    case 'stage': {
      const stage = payload.stage as ChatSseStage
      if (stage === 'retrieving' || stage === 'generating') {
        handlers.onStage?.(stage)
      }
      break
    }
    case 'token': {
      const delta = (payload.delta as string) ?? ''
      handlers.onToken?.(delta)
      break
    }
    case 'citations': {
      const citations = (payload.citations as Citation[]) ?? []
      handlers.onCitations?.(citations, payload.cited_indices as number[] | undefined)
      break
    }
    case 'done': {
      const messageId = (payload.message_id as string) ?? ''
      const sessionTitle = payload.session_title as string | undefined
      const rawSuggestions = payload.followup_suggestions
      const followupSuggestions = Array.isArray(rawSuggestions)
        ? rawSuggestions.filter((s): s is string => typeof s === 'string' && s.trim() !== '')
        : undefined
      handlers.onDone?.(messageId, sessionTitle, followupSuggestions)
      break
    }
    case 'error': {
      const code = (payload.code as string) ?? 'error'
      const message = (payload.message as string) ?? '未知错误'
      handlers.onError?.(code, message)
      break
    }
    default:
      break
  }
}

/** Stream chat answer via POST SSE (fetch + ReadableStream). */
export async function streamChat(
  sessionId: string,
  question: string,
  handlers: ChatStreamHandlers,
  signal?: AbortSignal,
  scope?: Pick<ChatRequest, 'document_ids' | 'tags' | 'kb_ids'>,
): Promise<void> {
  const body: ChatRequest = {
    session_id: sessionId,
    question,
  }
  if (scope?.document_ids?.length) {
    body.document_ids = scope.document_ids
  }
  if (scope?.tags?.length) {
    body.tags = scope.tags
  }
  if (scope?.kb_ids?.length) {
    body.kb_ids = scope.kb_ids
  }
  const response = await fetch('/api/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
  })

  if (!response.ok) {
    let body: ApiErrorBody | null = null
    try {
      body = (await response.json()) as ApiErrorBody
    } catch {
      body = null
    }
    throw new ApiError(
      body?.code ?? 'http_error',
      body?.message ?? `请求失败 (${response.status})`,
      body?.detail,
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
