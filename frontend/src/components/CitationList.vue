<script setup lang="ts">

import { ref } from 'vue'

import type { Citation } from '@/types/api'

import PdfSourcePreviewDialog from '@/components/PdfSourcePreviewDialog.vue'

import { formatPosition } from '@/utils/position'

import { canPreviewCitation } from '@/utils/citation-preview'



defineProps<{

  citations: Citation[]

  sourcePreviewEnabled?: boolean

}>()



const previewVisible = ref(false)

const previewCitation = ref<Citation | null>(null)



function openPreview(citation: Citation) {

  previewCitation.value = citation

  previewVisible.value = true

}

</script>



<template>

  <div v-if="citations.length" class="citations">

    <div class="citations-title">参考出处</div>

    <el-collapse accordion>

      <el-collapse-item

        v-for="(c, idx) in citations"

        :key="`${c.document_id}-${c.index ?? idx}`"

        :name="idx"

        :class="{ 'cite-uncited': c.cited === false }"

      >

        <template #title>

          <span class="cite-title">

            [{{ c.index ?? idx + 1 }}] {{ c.filename }} · {{ formatPosition(c.position_meta) }}

          </span>

          <el-button

            v-if="canPreviewCitation(c, sourcePreviewEnabled ?? false)"

            type="primary"

            link

            size="small"

            class="preview-btn"

            @click.stop="openPreview(c)"

          >

            查看原文

          </el-button>

        </template>

        <p class="cite-snippet">{{ c.snippet }}</p>

      </el-collapse-item>

    </el-collapse>

    <PdfSourcePreviewDialog

      v-model:visible="previewVisible"

      :citation="previewCitation"

    />

  </div>

</template>



<style scoped>

.citations {

  margin-top: 8px;

  padding: 8px 12px;

  background: var(--el-fill-color-light);

  border-radius: 6px;

  font-size: 13px;

}

.citations-title {

  font-weight: 600;

  margin-bottom: 6px;

  color: var(--el-text-color-secondary);

}

.cite-title {

  font-size: 13px;

}

.preview-btn {

  margin-left: 8px;

  vertical-align: baseline;

}

.cite-snippet {

  margin: 0;

  white-space: pre-wrap;

  line-height: 1.5;

  color: var(--el-text-color-regular);

}

:deep(.cite-uncited .cite-title) {

  color: var(--el-text-color-placeholder);

}

.citations :deep(.el-collapse-item__header) {
  height: 34px;
  line-height: 34px;
  font-size: 13px;
}

.citations :deep(.el-collapse-item__content) {
  padding-bottom: 10px;
  font-size: 13px;
}

</style>

