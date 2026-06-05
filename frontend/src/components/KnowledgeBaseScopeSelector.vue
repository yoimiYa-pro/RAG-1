<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { listKnowledgeBases } from '@/api/knowledgeBases'
import type { KnowledgeBaseListItem } from '@/api/knowledgeBases'

const kbIds = defineModel<string[]>('kbIds', { default: () => [] })

const knowledgeBases = ref<KnowledgeBaseListItem[]>([])
const loading = ref(false)

async function loadKnowledgeBases() {
  loading.value = true
  try {
    knowledgeBases.value = await listKnowledgeBases()
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void loadKnowledgeBases()
})
</script>

<template>
  <el-select
    v-model="kbIds"
    multiple
    filterable
    collapse-tags
    collapse-tags-tooltip
    clearable
    :loading="loading"
    placeholder="限定知识库（可选）"
    class="scope-kb-select"
  >
    <el-option
      v-for="kb in knowledgeBases"
      :key="kb.kb_id"
      :label="kb.name"
      :value="kb.kb_id"
    />
  </el-select>
</template>

<style scoped>
.scope-kb-select {
  width: 100%;
  max-width: 320px;
}
</style>
