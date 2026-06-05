<script setup lang="ts">
import { computed } from 'vue'
import CitationList from '@/components/CitationList.vue'
import { renderMarkdown } from '@/utils/markdown'
import type { Citation } from '@/types/api'

const props = defineProps<{
  role: string
  content: string
  citations?: Citation[] | null
  streaming?: boolean
  stageHint?: string | null
  sourcePreviewEnabled?: boolean
}>()

const renderedContent = computed(() =>
  props.role === 'assistant' ? renderMarkdown(props.content) : '',
)
</script>

<template>
  <div class="message" :class="role">
    <div class="bubble">
      <span v-if="role === 'user'" class="role-label">你</span>
      <span v-else class="role-label">助手</span>
      <p
        v-if="role === 'assistant' && stageHint"
        class="stage-hint"
      >
        {{ stageHint }}
      </p>
      <div v-if="role === 'assistant'" class="content markdown-body">
        <span v-html="renderedContent" />
        <span v-if="streaming" class="cursor" aria-hidden="true">▌</span>
      </div>
      <div v-else class="content">
        {{ content }}<span v-if="streaming" class="cursor" aria-hidden="true">▌</span>
      </div>
      <CitationList
        v-if="role === 'assistant' && citations?.length"
        :citations="citations"
        :source-preview-enabled="sourcePreviewEnabled"
      />
    </div>
  </div>
</template>

<style scoped>
.message {
  display: flex;
  margin-bottom: 16px;
}
.message.user {
  justify-content: flex-end;
}
.message.assistant {
  justify-content: flex-start;
}
.bubble {
  max-width: 85%;
  padding: 12px 16px;
  border-radius: 14px;
  line-height: 1.68;
}
/* 用户气泡：墨绿浅调实底，无冷硬边框，右下角收窄做指向感 */
.user .bubble {
  background: var(--el-color-primary-light-9);
  color: var(--el-color-primary-dark-2);
  border-radius: 14px 14px 4px 14px;
}
/* 助手气泡：阅读主体，用暖白底 + 极轻投影替代 1px 边框，更柔和有质感 */
.assistant .bubble {
  background: var(--el-bg-color);
  border-radius: 14px 14px 14px 4px;
  box-shadow:
    0 1px 2px rgba(31, 41, 36, 0.05),
    0 2px 12px rgba(47, 106, 79, 0.05);
}
.role-label {
  display: block;
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.08em;
  margin-bottom: 5px;
}
.assistant .role-label {
  color: var(--el-color-primary);
}
.user .role-label {
  color: var(--el-color-primary-dark-2);
  opacity: 0.7;
  text-align: right;
}
.stage-hint {
  margin: 0 0 6px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
.content {
  white-space: pre-wrap;
  word-break: break-word;
}
.markdown-body {
  white-space: normal;
}
.markdown-body :deep(p) {
  margin: 0 0 8px;
}
.markdown-body :deep(p:last-child) {
  margin-bottom: 0;
}
.markdown-body :deep(ul),
.markdown-body :deep(ol) {
  margin: 4px 0 8px;
  padding-left: 22px;
}
.markdown-body :deep(li) {
  margin: 2px 0;
}
.markdown-body :deep(h1),
.markdown-body :deep(h2),
.markdown-body :deep(h3),
.markdown-body :deep(h4) {
  margin: 12px 0 6px;
  line-height: 1.3;
}
.markdown-body :deep(h1) {
  font-size: 1.3em;
}
.markdown-body :deep(h2) {
  font-size: 1.2em;
}
.markdown-body :deep(h3) {
  font-size: 1.1em;
}
.markdown-body :deep(code) {
  padding: 1px 5px;
  border-radius: 4px;
  background: var(--el-fill-color);
  font-family: var(--el-font-family-mono, ui-monospace, monospace);
  font-size: 0.9em;
}
.markdown-body :deep(pre) {
  margin: 8px 0;
  padding: 10px 12px;
  border-radius: 8px;
  background: var(--el-fill-color-dark);
  overflow-x: auto;
}
.markdown-body :deep(pre code) {
  padding: 0;
  background: transparent;
}
.markdown-body :deep(blockquote) {
  margin: 8px 0;
  padding: 2px 12px;
  border-left: 3px solid var(--el-border-color);
  color: var(--el-text-color-secondary);
}
.markdown-body :deep(table) {
  border-collapse: collapse;
  margin: 8px 0;
  width: 100%;
}
.markdown-body :deep(th),
.markdown-body :deep(td) {
  border: 1px solid var(--el-border-color-light);
  padding: 6px 10px;
  text-align: left;
}
.markdown-body :deep(a) {
  color: var(--el-color-primary);
  word-break: break-all;
}
.markdown-body :deep(img) {
  max-width: 100%;
}
.cursor {
  animation: blink 1s step-end infinite;
}
@keyframes blink {
  50% {
    opacity: 0;
  }
}
</style>
