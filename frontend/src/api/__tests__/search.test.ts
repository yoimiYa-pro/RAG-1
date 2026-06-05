import { describe, expect, it, vi } from 'vitest'
import { searchDocuments } from '@/api/search'

vi.mock('@/api/http', () => ({
  http: {
    post: vi.fn(),
  },
  ApiError: class ApiError extends Error {
    code: string
    detail?: string
    constructor(code: string, message: string, detail?: string) {
      super(message)
      this.code = code
      this.detail = detail
    }
  },
  getErrorMessage: (err: unknown) => String(err),
}))

import { http } from '@/api/http'

describe('searchDocuments', () => {
  it('posts query with optional scope filters', async () => {
    vi.mocked(http.post).mockResolvedValue({
      data: { fragments: [] },
    })

    await searchDocuments({
      query: '关键词',
      document_ids: ['doc-1'],
      tags: ['tag-a'],
    })

    expect(http.post).toHaveBeenCalledWith('/search', {
      query: '关键词',
      document_ids: ['doc-1'],
      tags: ['tag-a'],
    })
  })
})
