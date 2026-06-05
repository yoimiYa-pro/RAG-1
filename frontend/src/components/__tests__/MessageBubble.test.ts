import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import ElementPlus from 'element-plus'
import MessageBubble from '@/components/MessageBubble.vue'

describe('MessageBubble', () => {
  it('renders assistant markdown as html', () => {
    const wrapper = mount(MessageBubble, {
      global: { plugins: [ElementPlus] },
      props: {
        role: 'assistant',
        content: '# 标题\n\n- 列表项\n\n**加粗**',
      },
    })
    const html = wrapper.find('.markdown-body').html()
    expect(html).toContain('<h1')
    expect(html).toContain('<li>列表项</li>')
    expect(html).toContain('<strong>加粗</strong>')
  })

  it('sanitizes dangerous markup from assistant content', () => {
    const wrapper = mount(MessageBubble, {
      global: { plugins: [ElementPlus] },
      props: {
        role: 'assistant',
        content: '正常文本<script>window.x=1<\/script><img src=x onerror=alert(1)>',
      },
    })
    const html = wrapper.find('.markdown-body').html()
    expect(html).toContain('正常文本')
    expect(html).not.toContain('<script')
    expect(html).not.toContain('onerror')
  })

  it('keeps user content as plain text without markdown rendering', () => {
    const wrapper = mount(MessageBubble, {
      global: { plugins: [ElementPlus] },
      props: {
        role: 'user',
        content: '**这不是加粗**',
      },
    })
    expect(wrapper.find('.markdown-body').exists()).toBe(false)
    expect(wrapper.text()).toContain('**这不是加粗**')
  })

  it('shows streaming cursor while streaming', () => {
    const wrapper = mount(MessageBubble, {
      global: { plugins: [ElementPlus] },
      props: {
        role: 'assistant',
        content: '生成中',
        streaming: true,
      },
    })
    expect(wrapper.find('.cursor').exists()).toBe(true)
  })
})
