<script setup lang="ts">
import { ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { listDocuments } from '@/api/documents'
import { streamSummarize } from '@/api/summarize'
import { getErrorMessage } from '@/api/http'
import type { DocumentListItem } from '@/types/api'

const props = defineProps<{
  /** 父级当前是否在「总结」标签页 */
  active?: boolean
}>()

type SummarizeMode = 'document' | 'topic'

const mode = ref<SummarizeMode>('document')
const documents = ref<DocumentListItem[]>([])
const documentId = ref<string>('')
const topic = ref('')
const summary = ref('')
const loading = ref(false)
const loadingDocs = ref(false)
let abort: AbortController | null = null

async function loadDocuments() {
  loadingDocs.value = true
  try {
    const list = await listDocuments()
    documents.value = list.filter((d) => d.status === 'indexed')
    if (!documentId.value && documents.value.length > 0) {
      documentId.value = documents.value[0].document_id
    }
  } catch (err) {
    ElMessage.error(getErrorMessage(err))
  } finally {
    loadingDocs.value = false
  }
}

async function onSummarize() {
  const body =
    mode.value === 'document'
      ? {
          document_id: documentId.value || undefined,
          topic: topic.value.trim() || undefined,
        }
      : { topic: topic.value.trim() || undefined }

  if (mode.value === 'document' && !body.document_id) {
    ElMessage.warning('请选择已索引的文档')
    return
  }
  if (mode.value === 'topic' && !body.topic) {
    ElMessage.warning('请输入总结主题')
    return
  }

  abort?.abort()
  abort = new AbortController()
  summary.value = ''
  loading.value = true
  try {
    await streamSummarize(body, {
      onToken: (delta) => {
        summary.value += delta
      },
      onError: (code, message) => {
        ElMessage.error(`${code}: ${message}`)
      },
    }, abort.signal)
  } catch (err) {
    ElMessage.error(getErrorMessage(err))
  } finally {
    loading.value = false
  }
}

function onStop() {
  abort?.abort()
  loading.value = false
}

watch(
  () => props.active,
  (isActive) => {
    if (isActive) {
      void loadDocuments()
    }
  },
  { immediate: true },
)
</script>

<template>
  <div class="summarize-panel">
    <div class="summarize-form">
      <el-radio-group v-model="mode" class="mode-switch">
        <el-radio-button value="document">按文档</el-radio-button>
        <el-radio-button value="topic">按主题</el-radio-button>
      </el-radio-group>

      <template v-if="mode === 'document'">
        <el-select
          v-model="documentId"
          v-loading="loadingDocs"
          :placeholder="
            documents.length === 0 && !loadingDocs
              ? '暂无已索引文档'
              : '选择文档'
          "
          filterable
          style="width: 100%; max-width: 480px"
        >
          <el-option
            v-for="doc in documents"
            :key="doc.document_id"
            :label="doc.filename"
            :value="doc.document_id"
          />
          <template v-if="!loadingDocs && documents.length === 0" #empty>
            <span class="select-empty-hint">
              请先在「文档管理」上传并等待状态为「已索引」，或点「刷新文档」
            </span>
          </template>
        </el-select>
        <el-input
          v-model="topic"
          placeholder="可选：限定总结角度（如「风险点」）"
        />
      </template>

      <template v-else>
        <el-input
          v-model="topic"
          placeholder="输入主题，将检索相关知识库片段后总结"
        />
      </template>

      <div class="actions">
        <el-button type="primary" :loading="loading" @click="onSummarize">
          生成摘要
        </el-button>
        <el-button v-if="loading" @click="onStop">停止</el-button>
        <el-button :loading="loadingDocs" @click="loadDocuments">刷新文档</el-button>
      </div>
    </div>
    <el-input
      v-model="summary"
      type="textarea"
      :rows="16"
      placeholder="摘要将在此流式显示"
      readonly
    />
  </div>
</template>

<style scoped>
.summarize-panel {
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
  height: 100%;
}
.summarize-form {
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-width: 720px;
}
.mode-switch {
  margin-bottom: 4px;
}
.actions {
  display: flex;
  gap: 8px;
}
.select-empty-hint {
  display: block;
  padding: 8px 12px;
  font-size: 13px;
  color: var(--el-text-color-secondary);
  line-height: 1.4;
}
</style>
