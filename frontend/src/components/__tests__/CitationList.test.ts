import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import ElementPlus from 'element-plus'
import CitationList from '@/components/CitationList.vue'

describe('CitationList', () => {
  it('renders citation titles', () => {
    const wrapper = mount(CitationList, {
      global: { plugins: [ElementPlus] },
      props: {
        citations: [
          {
            document_id: 'd1',
            filename: 'report.pdf',
            position_meta: { page: 2 },
            snippet: '示例片段内容',
          },
        ],
      },
    })
    expect(wrapper.text()).toContain('report.pdf')
    expect(wrapper.text()).toContain('第 2 页')
  })

  it('uses citation index and dims uncited entries', () => {
    const wrapper = mount(CitationList, {
      global: { plugins: [ElementPlus] },
      props: {
        citations: [
          {
            index: 2,
            document_id: 'd1',
            filename: 'a.pdf',
            position_meta: {},
            snippet: '已引用',
            cited: true,
          },
          {
            index: 3,
            document_id: 'd1',
            filename: 'b.pdf',
            position_meta: {},
            snippet: '未引用',
            cited: false,
          },
        ],
      },
    })
    expect(wrapper.text()).toContain('[2]')
    expect(wrapper.find('.cite-uncited').exists()).toBe(true)
  })

  it('shows preview button for cited pdf when feature enabled', () => {
    const wrapper = mount(CitationList, {
      global: { plugins: [ElementPlus] },
      props: {
        sourcePreviewEnabled: true,
        citations: [
          {
            index: 1,
            document_id: 'd1',
            filename: 'guide.pdf',
            position_meta: { page: 4 },
            snippet: '引用内容',
            cited: true,
          },
        ],
      },
    })
    expect(wrapper.text()).toContain('查看原文')
  })

  it('shows preview button for cited markdown when feature enabled', () => {
    const wrapper = mount(CitationList, {
      global: { plugins: [ElementPlus] },
      props: {
        sourcePreviewEnabled: true,
        citations: [
          {
            index: 1,
            document_id: 'd2',
            filename: 'notes.md',
            position_meta: { paragraph: 2 },
            snippet: 'Markdown 引用内容',
            cited: true,
          },
        ],
      },
    })
    expect(wrapper.text()).toContain('查看原文')
  })

  it('hides preview button when feature disabled', () => {
    const wrapper = mount(CitationList, {
      global: { plugins: [ElementPlus] },
      props: {
        sourcePreviewEnabled: false,
        citations: [
          {
            document_id: 'd1',
            filename: 'guide.pdf',
            position_meta: { page: 4 },
            snippet: '引用内容',
            cited: true,
          },
        ],
      },
    })
    expect(wrapper.text()).not.toContain('查看原文')
  })
})
