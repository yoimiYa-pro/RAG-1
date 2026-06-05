import { describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import ElementPlus from 'element-plus'

import KnowledgeGraphPanel from '@/components/KnowledgeGraphPanel.vue'

const mockSetOption = vi.fn()
const mockResize = vi.fn()
const mockDispose = vi.fn()
const mockInit = vi.fn((_el?: unknown) => ({
  setOption: mockSetOption,
  resize: mockResize,
  dispose: mockDispose,
}))

vi.mock('echarts/core', () => ({
  init: (el: unknown) => mockInit(el),
  use: vi.fn(),
}))

vi.mock('echarts/charts', () => ({
  GraphChart: {},
}))

vi.mock('echarts/components', () => ({
  TooltipComponent: {},
}))

vi.mock('echarts/renderers', () => ({
  CanvasRenderer: {},
}))

vi.mock('@/api/config', () => ({
  getFeatureFlags: vi.fn(),
}))

vi.mock('@/api/knowledgeGraph', () => ({
  fetchKnowledgeGraph: vi.fn(),
}))

import { getFeatureFlags } from '@/api/config'
import { fetchKnowledgeGraph } from '@/api/knowledgeGraph'

const featureFlagsOn = {
  pdf_source_preview_enabled: false,
  multi_kb_enabled: false,
  scoped_qa_enabled: false,
  url_import_enabled: false,
  folder_watch_enabled: false,
  near_duplicate_detection_enabled: false,
  conversation_export_enabled: false,
  followup_suggestions_enabled: false,
  voice_input_enabled: false,
  tts_enabled: false,
  knowledge_graph_enabled: true,
  multimodal_enabled: false,
}

describe('KnowledgeGraphPanel', () => {
  it('shows disabled hint when feature off', async () => {
    vi.mocked(getFeatureFlags).mockResolvedValue({
      ...featureFlagsOn,
      knowledge_graph_enabled: false,
    })
    const wrapper = mount(KnowledgeGraphPanel, {
      global: { plugins: [ElementPlus] },
    })
    await flushPromises()
    expect(wrapper.text()).toContain('知识图谱未开启')
    expect(fetchKnowledgeGraph).not.toHaveBeenCalled()
  })

  it('loads co-occurrence graph when feature on', async () => {
    vi.mocked(getFeatureFlags).mockResolvedValue(featureFlagsOn)
    vi.mocked(fetchKnowledgeGraph).mockResolvedValue({
      nodes: [
        { id: 'ent:rag', label: 'RAG', kind: 'entity', frequency: 3, degree: 2 },
        { id: 'ent:neo4j', label: 'Neo4j', kind: 'entity', frequency: 2, degree: 1 },
      ],
      edges: [
        { source: 'ent:rag', target: 'ent:neo4j', kind: 'co_occurs', weight: 2 },
      ],
      document_count: 0,
      chunk_count: 2,
      truncated: false,
    })
    const wrapper = mount(KnowledgeGraphPanel, {
      global: { plugins: [ElementPlus] },
    })
    await flushPromises()
    await nextTick()
    await flushPromises()
    expect(fetchKnowledgeGraph).toHaveBeenCalledWith({
      top_entities: 60,
      min_cooccur_weight: 2,
      min_entity_freq: 2,
      edge_kinds: ['co_occurs'],
      include_documents: false,
    })
    expect(wrapper.text()).toContain('刷新图谱')
    expect(wrapper.find('[data-testid="kg-chart"]').exists()).toBe(true)
    expect(mockInit).toHaveBeenCalled()
    expect(mockSetOption).toHaveBeenCalled()
  })
})
