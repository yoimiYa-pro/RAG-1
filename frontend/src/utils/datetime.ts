/**
 * Parse API datetimes. Backend stores UTC; naive ISO strings are treated as UTC.
 */
export function parseApiDateTime(iso: string): Date {
  const s = iso.trim()
  if (!s) {
    return new Date(Number.NaN)
  }
  if (/[zZ]$|[+-]\d{2}:?\d{2}$/.test(s)) {
    return new Date(s)
  }
  return new Date(`${s}Z`)
}

/** Session/document list: local time with seconds; recent items show relative label. */
export function formatSessionTime(iso?: string): string {
  if (!iso) {
    return ''
  }
  const date = parseApiDateTime(iso)
  if (Number.isNaN(date.getTime())) {
    return ''
  }
  const diffMs = Date.now() - date.getTime()
  if (diffMs >= 0 && diffMs < 60_000) {
    return '刚刚'
  }
  if (diffMs >= 0 && diffMs < 3_600_000) {
    const mins = Math.floor(diffMs / 60_000)
    return `${mins} 分钟前`
  }
  const now = new Date()
  const sameDay =
    date.getFullYear() === now.getFullYear() &&
    date.getMonth() === now.getMonth() &&
    date.getDate() === now.getDate()
  return date.toLocaleString('zh-CN', {
    month: sameDay ? undefined : 'numeric',
    day: sameDay ? undefined : 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  })
}
