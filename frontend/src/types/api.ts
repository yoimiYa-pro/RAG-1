export type DocumentStatus = 'pending' | 'indexing' | 'indexed' | 'failed'

export interface ApiErrorBody {
  code: string
  message: string
  detail?: string
}

export interface DocumentUploadResponse {
  document_id: string
  filename: string
  chunk_count: number
  status: DocumentStatus
}

export interface DocumentListItem {
  document_id: string
  filename: string
  file_type: string
  status: DocumentStatus
  chunk_count: number
  kb_id?: string
  tags?: string[]
  created_at?: string
}

export interface DocumentDeleteResponse {
  deleted: boolean
}

export interface CreateSessionResponse {
  session_id: string
  title?: string | null
  created_at?: string
  updated_at?: string
}

export interface SessionListItem {
  session_id: string
  title?: string | null
  archived?: boolean
  title_manual?: boolean
  created_at?: string
  updated_at?: string
}

export interface SessionMutationResponse {
  session_id: string
  title?: string | null
  archived?: boolean
  title_manual?: boolean
  deleted?: boolean
}

export interface Citation {
  index?: number
  document_id: string
  filename: string
  position_meta: Record<string, unknown>
  snippet: string
  cited?: boolean
}

export interface MessageListItem {
  role: 'user' | 'assistant' | string
  content: string
  citations?: Citation[] | null
  created_at?: string
}

export interface ChatRequest {
  session_id: string
  question: string
  document_ids?: string[] | null
  tags?: string[] | null
  kb_ids?: string[] | null
}

export type ChatSseStage = 'retrieving' | 'generating'
export type ChatSseEventType =
  | 'stage'
  | 'token'
  | 'citations'
  | 'done'
  | 'error'

export interface SearchRequest {
  query: string
  top_k?: number
  document_ids?: string[] | null
  tags?: string[] | null
  kb_ids?: string[] | null
}

export interface SearchFragment {
  chunk_id: string
  document_id: string
  content: string
  score: number
  filename?: string | null
  position_meta: Record<string, unknown>
}

export interface SearchResponse {
  fragments: SearchFragment[]
}

export interface SummarizeRequest {
  document_id?: string | null
  topic?: string | null
}

export interface WriteRequest {
  topic: string
  requirements?: string | null
}

export interface DocumentReindexResponse {
  document_id: string
  chunk_count: number
  status: DocumentStatus
}

export interface ChatStreamHandlers {
  onStage?: (stage: ChatSseStage) => void
  onToken?: (delta: string) => void
  onCitations?: (citations: Citation[], citedIndices?: number[]) => void
  onDone?: (
    messageId: string,
    sessionTitle?: string,
    followupSuggestions?: string[],
  ) => void
  onError?: (code: string, message: string) => void
}
