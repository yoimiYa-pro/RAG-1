<script setup lang="ts">
import { computed } from 'vue'
import type { Citation } from '@/types/api'
import { getDocumentRawUrl } from '@/api/documents'
import {
  getCitationPage,
  getPreviewKind,
} from '@/utils/citation-preview'
import { formatPosition } from '@/utils/position'
import PdfHighlightedViewer from '@/components/PdfHighlightedViewer.vue'
import TextHighlightedViewer from '@/components/TextHighlightedViewer.vue'

const props = defineProps<{
  visible: boolean
  citation: Citation | null
}>()

const emit = defineEmits<{
  'update:visible': [value: boolean]
}>()

const previewKind = computed(() =>
  props.citation ? getPreviewKind(props.citation.filename) : null,
)

const page = computed(() =>
  props.citation ? getCitationPage(props.citation.position_meta) : null,
)

const previewUrl = computed(() => {
  if (!props.citation) {
    return ''
  }
  return getDocumentRawUrl(props.citation.document_id)
})

const dialogTitle = computed(() => {
  if (!props.citation) {
    return '原文预览'
  }
  const position = formatPosition(props.citation.position_meta)
  return `${props.citation.filename} · ${position}`
})

const dialogVisible = computed({
  get: () => props.visible,
  set: (value: boolean) => emit('update:visible', value),
})
</script>

<template>
  <el-dialog
    v-model="dialogVisible"
    fullscreen
    :title="dialogTitle"
    destroy-on-close
    class="source-preview-dialog"
  >
    <PdfHighlightedViewer
      v-if="citation && previewKind === 'pdf' && previewUrl && page != null"
      :url="previewUrl"
      :page="page"
      :snippet="citation.snippet"
    />
    <TextHighlightedViewer
      v-else-if="citation && previewKind === 'text'"
      :document-id="citation.document_id"
      :snippet="citation.snippet"
    />
  </el-dialog>
</template>

<style scoped>
.source-preview-dialog :deep(.el-dialog__body) {
  padding: 0;
  height: calc(100vh - 54px);
  overflow: hidden;
}
</style>
