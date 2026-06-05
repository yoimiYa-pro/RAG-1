/** Format backend position_meta for display in citations. */
export function formatPosition(meta: Record<string, unknown>): string {
  if (meta.page != null) {
    return `第 ${meta.page} 页`
  }
  if (meta.slide != null) {
    return `幻灯片 ${meta.slide}`
  }
  if (meta.sheet != null) {
    const row = meta.row_start != null ? ` 行 ${meta.row_start}` : ''
    const rowEnd =
      meta.row_end != null && meta.row_end !== meta.row_start
        ? `-${meta.row_end}`
        : ''
    return `工作表 ${meta.sheet}${row}${rowEnd}`
  }
  if (meta.paragraph != null) {
    return `段落 ${meta.paragraph}`
  }
  const keys = Object.keys(meta)
  if (keys.length === 0) {
    return '未知位置'
  }
  return keys.map((k) => `${k}: ${String(meta[k])}`).join(', ')
}
