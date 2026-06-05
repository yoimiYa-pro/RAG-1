<script setup lang="ts">
import { nextTick, onBeforeUnmount, ref, watch } from 'vue'
import * as pdfjs from 'pdfjs-dist'
import pdfjsWorker from 'pdfjs-dist/build/pdf.worker.min.mjs?url'
import {
  findSnippetHighlightRects,
  type HighlightRect,
} from '@/utils/pdf-highlight'

pdfjs.GlobalWorkerOptions.workerSrc = pdfjsWorker

const props = defineProps<{
  url: string
  page: number
  snippet: string
}>()

const containerRef = ref<HTMLElement | null>(null)
const canvasRef = ref<HTMLCanvasElement | null>(null)
const loading = ref(true)
const error = ref('')
const highlightRects = ref<HighlightRect[]>([])
const pageWidth = ref(0)
const pageHeight = ref(0)
const highlightFound = ref(true)

let renderTask: pdfjs.RenderTask | null = null
let loadingTask: pdfjs.PDFDocumentLoadingTask | null = null
let resizeObserver: ResizeObserver | null = null
let resizeTimer: ReturnType<typeof setTimeout> | null = null
let renderGeneration = 0

function rectStyle(rect: HighlightRect): Record<string, string> {
  return {
    left: `${rect.left}px`,
    top: `${rect.top}px`,
    width: `${rect.width}px`,
    height: `${rect.height}px`,
  }
}

async function renderPage(): Promise<void> {
  if (!props.url || !props.page || !containerRef.value) {
    return
  }

  await nextTick()
  if (!canvasRef.value) {
    return
  }

  loading.value = true
  error.value = ''
  highlightRects.value = []
  highlightFound.value = true

  if (renderTask) {
    renderTask.cancel()
    renderTask = null
  }
  if (loadingTask) {
    await loadingTask.destroy()
    loadingTask = null
  }

  const generation = ++renderGeneration

  try {
    loadingTask = pdfjs.getDocument({ url: props.url, withCredentials: true })
    const pdf = await loadingTask.promise
    const pageNumber = Math.min(Math.max(props.page, 1), pdf.numPages)
    const page = await pdf.getPage(pageNumber)

    const containerWidth = Math.max(containerRef.value.clientWidth - 32, 320)
    const baseViewport = page.getViewport({ scale: 1 })
    const scale = containerWidth / baseViewport.width
    const viewport = page.getViewport({ scale })

    pageWidth.value = viewport.width
    pageHeight.value = viewport.height

    const canvas = canvasRef.value
    const context = canvas.getContext('2d')
    if (!context) {
      throw new Error('无法创建画布上下文')
    }

    canvas.width = viewport.width
    canvas.height = viewport.height
    canvas.style.width = `${viewport.width}px`
    canvas.style.height = `${viewport.height}px`

    renderTask = page.render({ canvasContext: context, viewport })
    await renderTask.promise

    const rects = await findSnippetHighlightRects(page, props.snippet, scale)
    highlightRects.value = rects
    highlightFound.value = rects.length > 0

    await nextTick()
    containerRef.value
      ?.querySelector('.pdf-highlight')
      ?.scrollIntoView({ block: 'center', behavior: 'smooth' })
  } catch (err) {
    if (generation !== renderGeneration) {
      return
    }
    if (err instanceof Error && err.name === 'RenderingCancelledException') {
      return
    }
    error.value = err instanceof Error ? err.message : 'PDF 加载失败'
  } finally {
    if (generation === renderGeneration) {
      loading.value = false
    }
  }
}

function scheduleRender(): void {
  if (resizeTimer) {
    clearTimeout(resizeTimer)
  }
  resizeTimer = setTimeout(() => {
    resizeTimer = null
    void renderPage()
  }, 200)
}

function setupResizeObserver(): void {
  if (!containerRef.value || resizeObserver) {
    return
  }
  resizeObserver = new ResizeObserver(() => {
    scheduleRender()
  })
  resizeObserver.observe(containerRef.value)
}

watch(
  () => [props.url, props.page, props.snippet] as const,
  async () => {
    await nextTick()
    setupResizeObserver()
    await renderPage()
  },
  { immediate: true },
)

onBeforeUnmount(() => {
  renderGeneration += 1
  if (resizeTimer) {
    clearTimeout(resizeTimer)
    resizeTimer = null
  }
  resizeObserver?.disconnect()
  resizeObserver = null
  renderTask?.cancel()
  loadingTask?.destroy()
})
</script>

<template>
  <div ref="containerRef" class="pdf-highlight-viewer">
    <div v-if="error" class="viewer-state viewer-state--error">{{ error }}</div>
    <div
      v-else
      class="page-shell"
      :class="{ 'page-shell--loading': loading }"
      :style="pageWidth > 0 ? { width: `${pageWidth}px`, height: `${pageHeight}px` } : undefined"
    >
      <canvas ref="canvasRef" class="page-canvas" />
      <div
        v-if="pageWidth > 0 && pageHeight > 0"
        class="highlight-layer"
        :style="{ width: `${pageWidth}px`, height: `${pageHeight}px` }"
      >
        <div
          v-for="(rect, index) in highlightRects"
          :key="index"
          class="pdf-highlight"
          :style="rectStyle(rect)"
        />
      </div>
      <div v-if="!loading && !highlightFound" class="highlight-hint">
        未能精确定位引用片段，已显示对应页
      </div>
      <div v-if="loading" class="loading-overlay">
        正在加载 PDF…
      </div>
    </div>
  </div>
</template>

<style scoped>
.pdf-highlight-viewer {
  width: 100%;
  height: 100%;
  overflow: auto;
  background: #525659;
  display: flex;
  justify-content: center;
  align-items: flex-start;
  padding: 16px;
  box-sizing: border-box;
}
.viewer-state {
  margin: auto;
  color: #e8e8e8;
  font-size: 14px;
}
.viewer-state--error {
  color: #ffb4b4;
}
.page-shell {
  position: relative;
  flex-shrink: 0;
  min-width: 320px;
  min-height: 420px;
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.35);
}
.page-shell--loading {
  background: #fff;
}
.loading-overlay {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  background: rgba(82, 86, 89, 0.72);
  color: #f0f0f0;
  font-size: 14px;
  z-index: 2;
}
.page-canvas {
  display: block;
  background: #fff;
}
.highlight-layer {
  position: absolute;
  left: 0;
  top: 0;
  pointer-events: none;
}
.pdf-highlight {
  position: absolute;
  background: rgba(255, 196, 0, 0.42);
  border-radius: 2px;
  mix-blend-mode: multiply;
}
.highlight-hint {
  position: absolute;
  left: 12px;
  bottom: 12px;
  padding: 6px 10px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
  background: rgba(255, 255, 255, 0.92);
  border-radius: 4px;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.12);
}
</style>
