import { describe, expect, it } from 'vitest'
import {
  buildNormalizedPageText,
  computeHighlightRects,
  findMatchRange,
  normalizeForMatch,
  prepareSnippetForMatch,
  type PdfTextItem,
} from '@/utils/pdf-highlight'

describe('pdf-highlight', () => {
  it('normalizes whitespace and ellipsis for matching', () => {
    expect(normalizeForMatch('hello  world')).toBe('helloworld')
    expect(prepareSnippetForMatch('片段内容…')).toBe('片段内容')
  })

  it('builds normalized page text from pdf text items', () => {
    const { text, index } = buildNormalizedPageText([
      { str: '第一' },
      { str: '段' },
      { str: ' ' },
      { str: '文字' },
    ])
    expect(text).toBe('第一段文字')
    expect(index).toHaveLength(3)
    expect(index[1].normStart).toBe(2)
  })

  it('finds exact and prefix snippet matches', () => {
    const pageText = 'AnthropicClaudeOpus4.7在多项基准测试中表现优异'
    expect(findMatchRange(pageText, 'Claude Opus 4.7 在多项')?.[0]).toBe(9)
    expect(findMatchRange(pageText, '完全不存在的片段xyz123')).toBeNull()
  })

  it('computes highlight rectangles for overlapping text items', () => {
    const items: PdfTextItem[] = [
      {
        str: 'Claude',
        transform: [12, 0, 0, 12, 72, 700],
        width: 48,
        height: 12,
      },
      {
        str: 'Opus',
        transform: [12, 0, 0, 12, 130, 700],
        width: 36,
        height: 12,
      },
    ]
    const { index } = buildNormalizedPageText(items)
    const viewportTransform = [1.5, 0, 0, -1.5, 0, 792]
    const rects = computeHighlightRects(items, index, 0, 10, viewportTransform, 1.5)
    expect(rects.length).toBeGreaterThan(0)
    expect(rects[0].width).toBeGreaterThan(0)
  })
})
