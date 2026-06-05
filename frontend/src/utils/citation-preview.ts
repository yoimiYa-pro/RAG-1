/** Citation helpers for document source preview (IM27). */
import type { Citation } from '@/types/api'

export type PreviewKind = 'pdf' | 'text'

const TEXT_PREVIEW_EXTENSIONS = new Set([
  '.md',
  '.markdown',
  '.txt',
  '.docx',
  '.pptx',
  '.xlsx',
])

export function getFileExtension(filename: string): string {
  const index = filename.lastIndexOf('.')
  if (index < 0) {
    return ''
  }
  return filename.slice(index).toLowerCase()
}

export function isPdfFilename(filename: string): boolean {
  return getFileExtension(filename) === '.pdf'
}

export function getPreviewKind(filename: string): PreviewKind | null {
  const ext = getFileExtension(filename)
  if (ext === '.pdf') {
    return 'pdf'
  }
  if (TEXT_PREVIEW_EXTENSIONS.has(ext)) {
    return 'text'
  }
  return null
}

export function getCitationPage(meta: Record<string, unknown>): number | null {
  const page = meta.page
  if (typeof page === 'number' && Number.isFinite(page) && page > 0) {
    return Math.trunc(page)
  }
  if (typeof page === 'string' && page.trim() !== '') {
    const parsed = Number.parseInt(page, 10)
    if (Number.isFinite(parsed) && parsed > 0) {
      return parsed
    }
  }
  return null
}

export function canPreviewCitation(
  citation: Citation,
  sourcePreviewEnabled: boolean,
): boolean {
  if (!sourcePreviewEnabled) {
    return false
  }
  if (citation.cited === false) {
    return false
  }
  const kind = getPreviewKind(citation.filename)
  if (!kind) {
    return false
  }
  if (kind === 'pdf') {
    return getCitationPage(citation.position_meta) != null
  }
  return Boolean(citation.snippet?.trim())
}

export function buildDocumentRawUrl(documentId: string, page?: number | null): string {
  const base = `/api/documents/${encodeURIComponent(documentId)}/raw`
  if (page != null && page > 0) {
    return `${base}#page=${page}`
  }
  return base
}
