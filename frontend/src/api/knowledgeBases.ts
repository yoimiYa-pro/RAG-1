import { http } from '@/api/http'

export interface KnowledgeBaseListItem {
  kb_id: string
  name: string
  description?: string | null
  document_count: number
  created_at?: string
  updated_at?: string
}

export interface KnowledgeBaseMutationResponse {
  kb_id: string
  name: string
  description?: string | null
  deleted?: boolean
}

export async function listKnowledgeBases(): Promise<KnowledgeBaseListItem[]> {
  const { data } = await http.get<KnowledgeBaseListItem[]>('/knowledge-bases')
  return data
}

export async function createKnowledgeBase(payload: {
  name: string
  kb_id?: string
  description?: string
}): Promise<KnowledgeBaseMutationResponse> {
  const { data } = await http.post<KnowledgeBaseMutationResponse>(
    '/knowledge-bases',
    payload,
  )
  return data
}

export async function deleteKnowledgeBase(
  kbId: string,
): Promise<KnowledgeBaseMutationResponse> {
  const { data } = await http.delete<KnowledgeBaseMutationResponse>(
    `/knowledge-bases/${encodeURIComponent(kbId)}`,
  )
  return data
}
