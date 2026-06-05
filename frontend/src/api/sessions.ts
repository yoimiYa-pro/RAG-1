import { http } from '@/api/http'
import type {
  CreateSessionResponse,
  MessageListItem,
  SessionListItem,
  SessionMutationResponse,
} from '@/types/api'

export async function createSession(
  title?: string,
): Promise<CreateSessionResponse> {
  const { data } = await http.post<CreateSessionResponse>('/sessions', {
    title: title ?? null,
  })
  return data
}

export async function listSessions(
  archived = false,
): Promise<SessionListItem[]> {
  const { data } = await http.get<SessionListItem[]>('/sessions', {
    params: { archived },
  })
  return data
}

export async function updateSessionTitle(
  sessionId: string,
  title: string,
): Promise<SessionMutationResponse> {
  const { data } = await http.patch<SessionMutationResponse>(
    `/sessions/${sessionId}`,
    { title },
  )
  return data
}

export async function setSessionArchived(
  sessionId: string,
  archived: boolean,
): Promise<SessionMutationResponse> {
  const { data } = await http.post<SessionMutationResponse>(
    `/sessions/${sessionId}/archive`,
    { archived },
  )
  return data
}

export async function deleteSession(
  sessionId: string,
): Promise<SessionMutationResponse> {
  const { data } = await http.delete<SessionMutationResponse>(
    `/sessions/${sessionId}`,
  )
  return data
}

export async function getSessionMessages(
  sessionId: string,
): Promise<MessageListItem[]> {
  const { data } = await http.get<MessageListItem[]>(
    `/sessions/${sessionId}/messages`,
  )
  return data
}

export async function exportSessionMarkdown(sessionId: string): Promise<void> {
  const response = await http.get(`/sessions/${sessionId}/export`, {
    params: { format: 'md' },
    responseType: 'blob',
  })
  const disposition = response.headers['content-disposition'] ?? ''
  const match = /filename="([^"]+)"/i.exec(disposition)
  const filename = match?.[1] ?? `session-${sessionId}.md`
  const blob = new Blob([response.data], {
    type: 'text/markdown;charset=utf-8',
  })
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = filename
  anchor.click()
  URL.revokeObjectURL(url)
}

