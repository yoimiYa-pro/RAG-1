import { describe, expect, it, vi } from 'vitest'
import { fetchKnowledgeGraph } from '@/api/knowledgeGraph'

vi.mock('@/api/http', () => ({
  http: {
    get: vi.fn(),
  },
}))

import { http } from '@/api/http'

describe('knowledgeGraph api', () => {
  it('fetches graph json without params', async () => {
    vi.mocked(http.get).mockResolvedValue({
      data: {
        nodes: [],
        edges: [],
        document_count: 0,
        chunk_count: 0,
        truncated: false,
      },
    })
    const data = await fetchKnowledgeGraph()
    expect(data.document_count).toBe(0)
    expect(http.get).toHaveBeenCalledWith('/knowledge-graph', { params: undefined })
  })

  it('passes co-occurrence query params', async () => {
    vi.mocked(http.get).mockResolvedValue({
      data: {
        nodes: [],
        edges: [],
        document_count: 0,
        chunk_count: 0,
        truncated: false,
      },
    })
    await fetchKnowledgeGraph({
      top_entities: 40,
      min_cooccur_weight: 2,
      min_entity_freq: 2,
      edge_kinds: ['co_occurs'],
      include_documents: false,
    })
    expect(http.get).toHaveBeenCalledWith('/knowledge-graph', {
      params: {
        top_entities: 40,
        min_cooccur_weight: 2,
        min_entity_freq: 2,
        edge_kinds: ['co_occurs'],
        include_documents: false,
      },
    })
  })
})
