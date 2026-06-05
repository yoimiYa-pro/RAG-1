import { describe, expect, it } from 'vitest'
import { formatPosition } from '@/utils/position'

describe('formatPosition', () => {
  it('formats page number', () => {
    expect(formatPosition({ page: 3 })).toBe('第 3 页')
  })

  it('formats slide', () => {
    expect(formatPosition({ slide: 2 })).toBe('幻灯片 2')
  })

  it('formats sheet with rows', () => {
    expect(formatPosition({ sheet: 'Sheet1', row_start: 5, row_end: 8 })).toBe(
      '工作表 Sheet1 行 5-8',
    )
  })

  it('returns fallback for empty meta', () => {
    expect(formatPosition({})).toBe('未知位置')
  })
})
