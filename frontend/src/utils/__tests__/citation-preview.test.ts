import { describe, expect, it } from 'vitest'
import {
  buildDocumentRawUrl,
  canPreviewCitation,
  getCitationPage,
  getPreviewKind,
  isPdfFilename,
} from '@/utils/citation-preview'

describe('citation-preview', () => {
  it('detects pdf filenames', () => {
    expect(isPdfFilename('report.PDF')).toBe(true)
    expect(isPdfFilename('notes.md')).toBe(false)
  })

  it('detects preview kind by extension', () => {
    expect(getPreviewKind('report.pdf')).toBe('pdf')
    expect(getPreviewKind('notes.md')).toBe('text')
    expect(getPreviewKind('sheet.xlsx')).toBe('text')
    expect(getPreviewKind('image.png')).toBeNull()
  })

  it('parses page from position_meta', () => {
    expect(getCitationPage({ page: 3 })).toBe(3)
    expect(getCitationPage({ page: '5' })).toBe(5)
    expect(getCitationPage({})).toBeNull()
  })

  it('builds raw url with page fragment', () => {
    expect(buildDocumentRawUrl('doc-1', 2)).toBe('/api/documents/doc-1/raw#page=2')
  })

  it('allows pdf preview only with page when enabled', () => {
    const citation = {
      document_id: 'd1',
      filename: 'a.pdf',
      position_meta: { page: 1 },
      snippet: 'text',
      cited: true,
    }
    expect(canPreviewCitation(citation, false)).toBe(false)
    expect(canPreviewCitation(citation, true)).toBe(true)
    expect(canPreviewCitation({ ...citation, cited: false }, true)).toBe(false)
    expect(canPreviewCitation({ ...citation, position_meta: {} }, true)).toBe(false)
  })

  it('allows text preview for supported office and text files', () => {
    const base = {
      document_id: 'd1',
      position_meta: { paragraph: 1 },
      snippet: '引用内容',
      cited: true,
    }
    expect(canPreviewCitation({ ...base, filename: 'a.md' }, true)).toBe(true)
    expect(canPreviewCitation({ ...base, filename: 'a.docx' }, true)).toBe(true)
    expect(canPreviewCitation({ ...base, filename: 'a.pptx', position_meta: { slide: 2 } }, true)).toBe(true)
    expect(canPreviewCitation({ ...base, filename: 'a.xlsx', position_meta: { sheet: 'Sheet1' } }, true)).toBe(true)
    expect(canPreviewCitation({ ...base, filename: 'a.md', snippet: '' }, true)).toBe(false)
  })
})
