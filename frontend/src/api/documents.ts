import { http } from '@/api/http'
import type {
  DocumentDeleteResponse,
  DocumentListItem,
  DocumentReindexResponse,
  DocumentUploadResponse,
} from '@/types/api'

export async function uploadDocument(
  file: File,
  options?: { kbId?: string; tags?: string[] },
): Promise<DocumentUploadResponse> {
  const form = new FormData()
  form.append('file', file)
  if (options?.kbId) {
    form.append('kb_id', options.kbId)
  }
  if (options?.tags?.length) {
    form.append('tags', options.tags.join(','))
  }
  const { data } = await http.post<DocumentUploadResponse>('/documents', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
  return data
}

export async function listDocuments(): Promise<DocumentListItem[]> {
  const { data } = await http.get<DocumentListItem[]>('/documents')
  return data
}

export async function deleteDocument(
  documentId: string,
): Promise<DocumentDeleteResponse> {
  const { data } = await http.delete<DocumentDeleteResponse>(
    `/documents/${documentId}`,
  )
  return data
}

export async function importUrlDocument(
  url: string,
  options?: { kbId?: string; tags?: string[] },
): Promise<DocumentUploadResponse> {
  const { data } = await http.post<DocumentUploadResponse>(
    '/documents/import-url',
    {
      url,
      kb_id: options?.kbId,
      tags: options?.tags,
    },
  )
  return data
}

export async function reindexDocument(
  documentId: string,
): Promise<DocumentReindexResponse> {
  const { data } = await http.post<DocumentReindexResponse>(
    `/documents/${documentId}/reindex`,
  )
  return data
}

export interface DocumentTextPreviewResponse {
  document_id: string
  filename: string
  file_type: string
  content: string
}

export async function fetchDocumentTextPreview(
  documentId: string,
): Promise<DocumentTextPreviewResponse> {
  const { data } = await http.get<DocumentTextPreviewResponse>(
    `/documents/${encodeURIComponent(documentId)}/text`,
  )
  return data
}

export function getDocumentRawUrl(documentId: string, page?: number | null): string {
  const base = `/api/documents/${encodeURIComponent(documentId)}/raw`
  if (page != null && page > 0) {
    return `${base}#page=${page}`
  }
  return base
}
