import { describe, expect, it } from 'vitest'
import { findSnippetRange, splitTextWithHighlight } from '@/utils/text-highlight'

describe('text-highlight', () => {
  it('finds direct snippet matches', () => {
    const content = '前文。引用片段在这里。'
    expect(findSnippetRange(content, '引用片段在这里')?.[0]).toBe(3)
  })

  it('splits content with highlighted part', () => {
    const content = '前文内容。目标片段。后文内容。'
    const { parts, found } = splitTextWithHighlight(content, '目标片段')
    expect(found).toBe(true)
    expect(parts).toHaveLength(3)
    expect(parts[1]).toEqual({ text: '目标片段', highlight: true })
  })

  it('returns full content when snippet is missing', () => {
    const content = '只有这些内容'
    const { parts, found } = splitTextWithHighlight(content, '不存在')
    expect(found).toBe(false)
    expect(parts).toEqual([{ text: content, highlight: false }])
  })
})
