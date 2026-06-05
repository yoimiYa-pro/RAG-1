/** PDF snippet text matching and highlight rectangle helpers (IM27). */
import { Util, type PDFPageProxy } from 'pdfjs-dist'

export interface HighlightRect {
  left: number
  top: number
  width: number
  height: number
}

export interface PdfTextItem {
  str: string
  transform: number[]
  width: number
  height: number
}

export interface IndexedTextSegment {
  itemIndex: number
  normStart: number
  normEnd: number
}

export function normalizeForMatch(text: string): string {
  return text.replace(/\s+/g, '').replace(/…+/g, '')
}

export function prepareSnippetForMatch(snippet: string): string {
  let prepared = snippet.trim()
  prepared = prepared.replace(/…+$/g, '').replace(/\.{3,}$/g, '')
  return normalizeForMatch(prepared)
}

export function buildNormalizedPageText(
  items: Array<{ str: string }>,
): { text: string; index: IndexedTextSegment[] } {
  let text = ''
  const index: IndexedTextSegment[] = []

  for (let itemIndex = 0; itemIndex < items.length; itemIndex += 1) {
    const normalized = normalizeForMatch(items[itemIndex].str)
    if (!normalized) {
      continue
    }
    const normStart = text.length
    text += normalized
    index.push({ itemIndex, normStart, normEnd: text.length })
  }

  return { text, index }
}

export function findMatchRange(pageText: string, snippet: string): [number, number] | null {
  const prepared = prepareSnippetForMatch(snippet)
  if (!prepared) {
    return null
  }

  const exactIndex = pageText.indexOf(prepared)
  if (exactIndex >= 0) {
    return [exactIndex, exactIndex + prepared.length]
  }

  const minLength = Math.min(12, prepared.length)
  for (let length = prepared.length; length >= minLength; length -= Math.max(1, Math.floor(length * 0.15))) {
    const prefix = prepared.slice(0, length)
    const prefixIndex = pageText.indexOf(prefix)
    if (prefixIndex >= 0) {
      return [prefixIndex, prefixIndex + prefix.length]
    }
  }

  return null
}

export function computeHighlightRects(
  items: PdfTextItem[],
  index: IndexedTextSegment[],
  matchStart: number,
  matchEnd: number,
  viewportTransform: number[],
  viewportScale: number,
): HighlightRect[] {
  const rects: HighlightRect[] = []

  for (const segment of index) {
    if (segment.normEnd <= matchStart || segment.normStart >= matchEnd) {
      continue
    }

    const item = items[segment.itemIndex]
    const itemNormLength = segment.normEnd - segment.normStart
    if (itemNormLength <= 0) {
      continue
    }

    const overlapStart = Math.max(matchStart, segment.normStart) - segment.normStart
    const overlapEnd = Math.min(matchEnd, segment.normEnd) - segment.normStart
    const ratioStart = overlapStart / itemNormLength
    const ratioEnd = overlapEnd / itemNormLength

    const transform = Util.transform(viewportTransform, item.transform)
    const fontHeight = Math.hypot(transform[2], transform[3])
    const left = transform[4]
    const top = transform[5] - fontHeight
    const width = item.width * viewportScale
    const height = fontHeight * 1.15

    rects.push({
      left: left + width * ratioStart,
      top,
      width: Math.max(width * (ratioEnd - ratioStart), 2),
      height,
    })
  }

  return rects
}

function extractTextItems(items: Awaited<ReturnType<PDFPageProxy['getTextContent']>>['items']): PdfTextItem[] {
  const textItems: PdfTextItem[] = []
  for (const item of items) {
    if (!('str' in item)) {
      continue
    }
    textItems.push({
      str: item.str,
      transform: item.transform,
      width: item.width,
      height: item.height,
    })
  }
  return textItems
}

export async function findSnippetHighlightRects(
  page: PDFPageProxy,
  snippet: string,
  scale: number,
): Promise<HighlightRect[]> {
  const textContent = await page.getTextContent()
  const textItems = extractTextItems(textContent.items)
  const { text, index } = buildNormalizedPageText(textItems)
  const matchRange = findMatchRange(text, snippet)
  if (!matchRange) {
    return []
  }

  const viewport = page.getViewport({ scale })
  const [matchStart, matchEnd] = matchRange
  return computeHighlightRects(
    textItems,
    index,
    matchStart,
    matchEnd,
    viewport.transform,
    viewport.scale,
  )
}
