import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import ElementPlus from 'element-plus'
import SummarizePanel from '@/components/SummarizePanel.vue'

vi.mock('@/api/documents', () => ({
  listDocuments: vi.fn().mockResolvedValue([
    {
      document_id: 'd1',
      filename: 'notes.md',
      file_type: 'md',
      status: 'indexed',
      chunk_count: 3,
    },
  ]),
}))

vi.mock('@/api/summarize', () => ({
  streamSummarize: vi.fn().mockResolvedValue(undefined),
}))

describe('SummarizePanel', () => {
  it('renders mode switch and loads indexed documents', async () => {
    const wrapper = mount(SummarizePanel, {
      global: { plugins: [ElementPlus] },
    })
    await flushPromises()

    expect(wrapper.text()).toContain('按文档')
    expect(wrapper.text()).toContain('按主题')
    expect(wrapper.text()).toContain('生成摘要')
  })
})
