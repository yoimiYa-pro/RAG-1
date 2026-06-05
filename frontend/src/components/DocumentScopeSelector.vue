<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { listDocuments } from '@/api/documents'
import type { DocumentListItem } from '@/types/api'

const documentIds = defineModel<string[]>('documentIds', { default: () => [] })
const tags = defineModel<string[]>('tags', { default: () => [] })

const documents = ref<DocumentListItem[]>([])
const tagInput = ref('')
const loading = ref(false)

const indexedDocuments = computed(() =>
  documents.value.filter((doc) => doc.status === 'indexed'),
)

async function loadDocuments() {
  loading.value = true
  try {
    documents.value = await listDocuments()
  } finally {
    loading.value = false
  }
}

function addTag() {
  const value = tagInput.value.trim()
  if (!value || tags.value.includes(value)) {
    tagInput.value = ''
    return
  }
  tags.value = [...tags.value, value]
  tagInput.value = ''
}

function removeTag(tag: string) {
  tags.value = tags.value.filter((item) => item !== tag)
}

onMounted(() => {
  void loadDocuments()
})
</script>

<template>
  <div class="scope-selector">
    <el-select
      v-model="documentIds"
      multiple
      filterable
      collapse-tags
      collapse-tags-tooltip
      clearable
      :loading="loading"
      placeholder="限定文档（可选）"
      class="scope-doc-select"
    >
      <el-option
        v-for="doc in indexedDocuments"
        :key="doc.document_id"
        :label="doc.filename"
        :value="doc.document_id"
      />
    </el-select>
    <div class="scope-tags">
      <el-input
        v-model="tagInput"
        placeholder="输入标签后回车（可选）"
        clearable
        @keyup.enter="addTag"
      />
      <el-tag
        v-for="tag in tags"
        :key="tag"
        closable
        class="scope-tag"
        @close="removeTag(tag)"
      >
        {{ tag }}
      </el-tag>
    </div>
  </div>
</template>

<style scoped>
.scope-selector {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.scope-doc-select {
  width: 100%;
  max-width: 480px;
}
.scope-tags {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  max-width: 640px;
}
.scope-tags .el-input {
  width: 220px;
}
.scope-tag {
  margin: 0;
}
</style>
