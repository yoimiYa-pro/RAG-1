import { describe, expect, it, vi } from 'vitest'
import { formatSessionTime, parseApiDateTime } from '../datetime'

describe('parseApiDateTime', () => {
  it('treats naive ISO as UTC', () => {
    const d = parseApiDateTime('2026-06-04T04:30:00')
    expect(d.getUTCHours()).toBe(4)
    expect(d.getUTCMinutes()).toBe(30)
  })

  it('parses Z suffix', () => {
    const d = parseApiDateTime('2026-06-04T04:30:00Z')
    expect(d.getUTCHours()).toBe(4)
  })
})

describe('formatSessionTime', () => {
  it('shows 刚刚 for recent UTC timestamp', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-06-04T12:00:00Z'))
    expect(formatSessionTime('2026-06-04T11:59:30Z')).toBe('刚刚')
    vi.useRealTimers()
  })
})
