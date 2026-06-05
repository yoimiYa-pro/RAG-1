import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest'
import { exportSessionMarkdown } from '@/api/sessions'

vi.mock('@/api/http', () => ({
  http: {
    get: vi.fn(),
  },
}))

import { http } from '@/api/http'

describe('exportSessionMarkdown', () => {
  const createElement = vi.fn()
  const click = vi.fn()
  const revokeObjectURL = vi.fn()

  beforeEach(() => {
    vi.mocked(http.get).mockResolvedValue({
      data: '# hello',
      headers: { 'content-disposition': 'attachment; filename="chat.md"' },
    } as never)
    vi.stubGlobal('URL', {
      createObjectURL: vi.fn(() => 'blob:mock'),
      revokeObjectURL,
    })
    createElement.mockReturnValue({ href: '', download: '', click })
    vi.stubGlobal('document', {
      createElement,
    })
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.clearAllMocks()
  })

  it('downloads markdown via blob link', async () => {
    await exportSessionMarkdown('sess-1')
    expect(http.get).toHaveBeenCalledWith('/sessions/sess-1/export', {
      params: { format: 'md' },
      responseType: 'blob',
    })
    expect(createElement).toHaveBeenCalledWith('a')
    expect(click).toHaveBeenCalled()
    expect(revokeObjectURL).toHaveBeenCalledWith('blob:mock')
  })
})
