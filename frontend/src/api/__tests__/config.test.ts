import { describe, expect, it, vi } from 'vitest'
import { getFeatureFlags } from '@/api/config'

vi.mock('@/api/http', () => ({
  http: {
    get: vi.fn(),
  },
}))

import { http } from '@/api/http'

describe('config api', () => {
  it('fetches feature flags', async () => {
    vi.mocked(http.get).mockResolvedValue({
      data: {
        pdf_source_preview_enabled: true,
        multi_kb_enabled: false,
        scoped_qa_enabled: true,
        url_import_enabled: false,
        folder_watch_enabled: false,
        near_duplicate_detection_enabled: false,
        conversation_export_enabled: true,
        followup_suggestions_enabled: true,
        voice_input_enabled: true,
        tts_enabled: false,
        knowledge_graph_enabled: false,
        multimodal_enabled: false,
      },
    })
    const flags = await getFeatureFlags()
    expect(flags.pdf_source_preview_enabled).toBe(true)
    expect(flags.multi_kb_enabled).toBe(false)
    expect(flags.scoped_qa_enabled).toBe(true)
    expect(flags.url_import_enabled).toBe(false)
    expect(flags.conversation_export_enabled).toBe(true)
    expect(flags.followup_suggestions_enabled).toBe(true)
    expect(flags.voice_input_enabled).toBe(true)
    expect(flags.tts_enabled).toBe(false)
    expect(http.get).toHaveBeenCalledWith('/config/features')
  })
})
