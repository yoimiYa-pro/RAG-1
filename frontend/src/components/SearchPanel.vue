<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { searchDocuments } from '@/api/search'
import { getFeatureFlags } from '@/api/config'
import DocumentScopeSelector from '@/components/DocumentScopeSelector.vue'
import KnowledgeBaseScopeSelector from '@/components/KnowledgeBaseScopeSelector.vue'
import EmptyState from '@/components/EmptyState.vue'
import { getErrorMessage } from '@/api/http'
import { formatPosition } from '@/utils/position'
import type { SearchFragment } from '@/types/api'

const query = ref('')
const scopedDocumentIds = ref<string[]>([])
const scopedTags = ref<string[]>([])
const scopedKbIds = ref<string[]>([])
const multiKbEnabled = ref(false)
const scopedQaEnabled = ref(false)
const loading = ref(false)
const hasSearched = ref(false)
const scopeOpen = ref(false)
const fragments = ref<SearchFragment[]>([])

const activeScopeCount = computed(
  () =>
    scopedKbIds.value.length +
    scopedDocumentIds.value.length +
    scopedTags.value.length,
)

const exampleQueries = [
  '核心结论与要点',
  '主要风险与限制',
  '关键数据与指标',
  '方法 / 方案对比',
]

function useExample(text: string) {
  query.value = text
  void onSearch()
}

async function onSearch() {
  const q = query.value.trim()
  if (!q) {
    ElMessage.warning('请输入搜索关键词')
    return
  }
  loading.value = true
  try {
    const res = await searchDocuments({
      query: q,
      document_ids: scopedDocumentIds.value.length ? scopedDocumentIds.value : undefined,
      tags: scopedTags.value.length ? scopedTags.value : undefined,
      kb_ids: scopedKbIds.value.length ? scopedKbIds.value : undefined,
    })
    fragments.value = res.fragments
    hasSearched.value = true
  } catch (err) {
    ElMessage.error(getErrorMessage(err))
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void getFeatureFlags()
    .then((flags) => {
      multiKbEnabled.value = flags.multi_kb_enabled
      scopedQaEnabled.value = flags.scoped_qa_enabled
    })
    .catch(() => {
      multiKbEnabled.value = false
      scopedQaEnabled.value = false
    })
})
</script>

<template>
  <div class="search-panel">
    <div class="search-inner">
      <div class="search-toolbar">
        <el-input
          v-model="query"
          placeholder="自然语言搜索知识库片段"
          clearable
          @keyup.enter="onSearch"
        />
        <el-button type="primary" :loading="loading" @click="onSearch">
          搜索
        </el-button>
      </div>
      <div
        v-if="multiKbEnabled || scopedQaEnabled"
        class="scope-bar"
      >
        <el-button
          text
          size="small"
          class="scope-toggle"
          @click="scopeOpen = !scopeOpen"
        >
          检索范围
          <span v-if="activeScopeCount" class="scope-count">
            {{ activeScopeCount }}
          </span>
          <span class="scope-arrow">{{ scopeOpen ? '▴' : '▾' }}</span>
        </el-button>
        <div v-show="scopeOpen" class="scope-selectors">
          <KnowledgeBaseScopeSelector
            v-if="multiKbEnabled"
            v-model:kb-ids="scopedKbIds"
          />
          <DocumentScopeSelector
            v-if="scopedQaEnabled"
            v-model:document-ids="scopedDocumentIds"
            v-model:tags="scopedTags"
          />
        </div>
      </div>

      <div v-loading="loading" class="results">
        <div
          v-if="hasSearched && fragments.length"
          class="results-count"
        >
          共 {{ fragments.length }} 条相关片段
        </div>
        <div
          v-for="(f, i) in fragments"
          :key="f.chunk_id ?? i"
          class="result-card"
        >
          <div class="result-head">
            <span class="result-file">{{ f.filename || '未命名文档' }}</span>
            <span
              v-if="formatPosition(f.position_meta)"
              class="result-pos"
            >
              {{ formatPosition(f.position_meta) }}
            </span>
            <el-tag size="small" type="info" class="result-score">
              相关度 {{ f.score.toFixed(3) }}
            </el-tag>
          </div>
          <p class="result-snippet">{{ f.content }}</p>
        </div>
        <EmptyState
          v-if="!loading && hasSearched && fragments.length === 0"
          illustration="search"
          title="未找到相关片段"
          description="换个说法，或放宽「检索范围」后再试一次。"
        />
        <EmptyState
          v-else-if="!loading && !hasSearched"
          illustration="search"
          title="搜索你的知识库"
          description="用自然语言描述你想找的内容，系统会按语义检索最相关的片段。"
          :examples="exampleQueries"
          @example="useExample"
        />
      </div>
    </div>
  </div>
</template>

<style scoped>
.search-panel {
  padding: 16px;
  height: 100%;
  overflow-y: auto;
}
.search-inner {
  max-width: 820px;
  margin: 0 auto;
}
.search-toolbar {
  display: flex;
  gap: 12px;
  margin-bottom: 12px;
}
.scope-bar {
  margin-bottom: 16px;
}
.scope-toggle {
  padding: 0;
  height: auto;
}
.scope-count {
  display: inline-block;
  min-width: 16px;
  margin-left: 4px;
  padding: 0 5px;
  border-radius: 8px;
  background: var(--el-color-primary);
  color: var(--el-color-white);
  font-size: 12px;
  line-height: 16px;
  text-align: center;
}
.scope-arrow {
  margin-left: 4px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
.scope-selectors {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 8px;
}
.results-count {
  font-size: 13px;
  color: var(--el-text-color-secondary);
  margin-bottom: 8px;
}
.result-card {
  padding: 14px 16px;
  margin-bottom: 12px;
  border-radius: 12px;
  background: var(--el-bg-color);
  box-shadow:
    0 1px 2px rgba(31, 41, 36, 0.05),
    0 2px 12px rgba(47, 106, 79, 0.05);
  transition: box-shadow 0.15s ease;
}
.result-card:hover {
  box-shadow:
    0 2px 4px rgba(31, 41, 36, 0.06),
    0 6px 20px rgba(47, 106, 79, 0.1);
}
.result-head {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 6px;
}
.result-file {
  font-weight: 600;
  font-size: 14px;
  word-break: break-all;
}
.result-pos {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
.result-score {
  margin-left: auto;
}
.result-snippet {
  margin: 0;
  font-size: 13px;
  line-height: 1.6;
  color: var(--el-text-color-regular);
  white-space: pre-wrap;
  word-break: break-word;
}
</style>
