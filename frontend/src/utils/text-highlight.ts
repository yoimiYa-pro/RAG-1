/** Plain-text snippet matching helpers for source preview. */
import { findMatchRange, normalizeForMatch, prepareSnippetForMatch } from '@/utils/pdf-highlight'

export interface TextHighlightPart {
  text: string
  highlight: boolean
}

export function findSnippetRange(content: string, snippet: string): [number, number] | null {
  const trimmed = snippet.trim().replace(/…+$/g, '').replace(/\.{3,}$/g, '')
  if (!trimmed) {
    return null
  }

  const direct = content.indexOf(trimmed)
  if (direct >= 0) {
    return [direct, direct + trimmed.length]
  }

  const normalizedRange = findMatchRange(normalizeForMatch(content), prepareSnippetForMatch(snippet))
  if (normalizedRange) {
    return mapNormalizedRangeToOriginal(content, normalizedRange[0], normalizedRange[1])
  }

  const minLength = Math.min(16, trimmed.length)
  for (let length = trimmed.length; length >= minLength; length -= Math.max(1, Math.floor(length * 0.2))) {
    const prefix = trimmed.slice(0, length)
    const prefixIndex = content.indexOf(prefix)
    if (prefixIndex >= 0) {
      return [prefixIndex, Math.min(prefixIndex + trimmed.length, content.length)]
    }
  }

  return null
}

function mapNormalizedRangeToOriginal(
  content: string,
  normStart: number,
  normEnd: number,
): [number, number] | null {
  let normIndex = 0
  let start = -1
  let end = -1

  for (let i = 0; i < content.length; i += 1) {
    const piece = normalizeForMatch(content[i])
    if (!piece) {
      continue
    }
    if (normIndex === normStart) {
      start = i
    }
    normIndex += piece.length
    if (normIndex >= normEnd) {
      end = i + 1
      break
    }
  }

  if (start < 0) {
    return null
  }
  return [start, end > start ? end : content.length]
}

export function splitTextWithHighlight(content: string, snippet: string): {
  parts: TextHighlightPart[]
  found: boolean
} {
  const range = findSnippetRange(content, snippet)
  if (!range) {
    return { parts: [{ text: content, highlight: false }], found: false }
  }

  const [start, end] = range
  const parts: TextHighlightPart[] = []
  if (start > 0) {
    parts.push({ text: content.slice(0, start), highlight: false })
  }
  parts.push({ text: content.slice(start, end), highlight: true })
  if (end < content.length) {
    parts.push({ text: content.slice(end), highlight: false })
  }
  return { parts, found: true }
}
