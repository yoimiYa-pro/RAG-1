<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { fetchDocumentTextPreview } from '@/api/documents'
import { splitTextWithHighlight } from '@/utils/text-highlight'

const props = defineProps<{
  documentId: string
  snippet: string
}>()

const loading = ref(true)
const error = ref('')
const content = ref('')
const highlightRef = ref<HTMLElement | null>(null)

const highlighted = computed(() => splitTextWithHighlight(content.value, props.snippet))

async function loadContent(): Promise<void> {
  loading.value = true
  error.value = ''
  content.value = ''

  try {
    const response = await fetchDocumentTextPreview(props.documentId)
    content.value = response.content
    await nextTick()
    highlightRef.value?.scrollIntoView({ block: 'center', behavior: 'smooth' })
  } catch (err) {
    error.value = err instanceof Error ? err.message : '文档加载失败'
  } finally {
    loading.value = false
  }
}

watch(
  () => [props.documentId, props.snippet] as const,
  () => {
    void loadContent()
  },
  { immediate: true },
)

onBeforeUnmount(() => {
  content.value = ''
})
</script>

<template>
  <div class="text-highlight-viewer">
    <div v-if="loading" class="viewer-state">正在加载文档…</div>
    <div v-else-if="error" class="viewer-state viewer-state--error">{{ error }}</div>
    <template v-else>
      <pre class="text-content"><template
        v-for="(part, index) in highlighted.parts"
        :key="index"
      ><mark
        v-if="part.highlight"
        ref="highlightRef"
        class="text-highlight"
      >{{ part.text }}</mark><template v-else>{{ part.text }}</template></template></pre>
      <div v-if="!highlighted.found" class="highlight-hint">
        未能精确定位引用片段，已显示全文
      </div>
    </template>
  </div>
</template>

<style scoped>
.text-highlight-viewer {
  width: 100%;
  height: 100%;
  overflow: auto;
  background: var(--el-bg-color-page);
  position: relative;
}
.viewer-state {
  margin: auto;
  padding: 48px 16px;
  text-align: center;
  color: var(--el-text-color-secondary);
  font-size: 14px;
}
.viewer-state--error {
  color: var(--el-color-danger);
}
.text-content {
  max-width: 920px;
  margin: 0 auto;
  padding: 24px 28px 48px;
  line-height: 1.8;
  font-size: 14px;
  white-space: pre-wrap;
  word-break: break-word;
  color: var(--el-text-color-primary);
  font-family: inherit;
}
.text-highlight {
  background: rgba(255, 196, 0, 0.35);
  color: inherit;
  padding: 0 2px;
  border-radius: 2px;
}
.highlight-hint {
  position: sticky;
  bottom: 16px;
  left: 50%;
  transform: translateX(-50%);
  width: fit-content;
  max-width: calc(100% - 32px);
  padding: 6px 12px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
  background: rgba(255, 255, 255, 0.95);
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 4px;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.08);
}
</style>
