<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  deleteDocument,
  importUrlDocument,
  listDocuments,
  reindexDocument,
  uploadDocument,
} from '@/api/documents'
import { getFeatureFlags } from '@/api/config'
import {
  createKnowledgeBase,
  deleteKnowledgeBase,
  listKnowledgeBases,
} from '@/api/knowledgeBases'
import type { KnowledgeBaseListItem } from '@/api/knowledgeBases'
import { getErrorMessage } from '@/api/http'
import type { DocumentListItem } from '@/types/api'
import EmptyState from '@/components/EmptyState.vue'

const documents = ref<DocumentListItem[]>([])
const knowledgeBases = ref<KnowledgeBaseListItem[]>([])
const loading = ref(false)
const uploading = ref(false)
const reindexingId = ref<string | null>(null)
const multiKbEnabled = ref(false)
const urlImportEnabled = ref(false)
const importUrl = ref('')
const urlImporting = ref(false)
const uploadKbId = ref('default')
const uploadTags = ref('')
const newKbName = ref('')
const kbLoading = ref(false)

const statusMap: Record<string, string> = {
  pending: '待处理',
  indexing: '索引中',
  indexed: '已索引',
  failed: '失败',
}

async function refreshKnowledgeBases() {
  if (!multiKbEnabled.value) {
    return
  }
  kbLoading.value = true
  try {
    knowledgeBases.value = await listKnowledgeBases()
    if (!knowledgeBases.value.some((kb) => kb.kb_id === uploadKbId.value)) {
      uploadKbId.value = knowledgeBases.value[0]?.kb_id ?? 'default'
    }
  } catch (err) {
    ElMessage.error(getErrorMessage(err))
  } finally {
    kbLoading.value = false
  }
}

async function refresh() {
  loading.value = true
  try {
    documents.value = await listDocuments()
    await refreshKnowledgeBases()
  } catch (err) {
    ElMessage.error(getErrorMessage(err))
  } finally {
    loading.value = false
  }
}

async function onImportUrl() {
  const url = importUrl.value.trim()
  if (!url) {
    ElMessage.warning('请输入网页链接')
    return
  }
  urlImporting.value = true
  try {
    const tags = uploadTags.value
      .split(',')
      .map((t) => t.trim())
      .filter(Boolean)
    const result = await importUrlDocument(
      url,
      multiKbEnabled.value
        ? { kbId: uploadKbId.value, tags }
        : undefined,
    )
    ElMessage.success(
      `已导入「${result.filename}」，${result.chunk_count} 个分块`,
    )
    importUrl.value = ''
    await refresh()
  } catch (err) {
    ElMessage.error(getErrorMessage(err))
  } finally {
    urlImporting.value = false
  }
}

async function onFileChange(uploadFile: { raw?: File }) {
  const file = uploadFile.raw
  if (!file) {
    return
  }
  uploading.value = true
  try {
    const tags = uploadTags.value
      .split(',')
      .map((t) => t.trim())
      .filter(Boolean)
    const result = await uploadDocument(
      file,
      multiKbEnabled.value
        ? { kbId: uploadKbId.value, tags }
        : undefined,
    )
    ElMessage.success(
      `已上传「${result.filename}」，${result.chunk_count} 个分块`,
    )
    await refresh()
  } catch (err) {
    ElMessage.error(getErrorMessage(err))
  } finally {
    uploading.value = false
  }
}

async function onReindex(row: DocumentListItem) {
  reindexingId.value = row.document_id
  try {
    const result = await reindexDocument(row.document_id)
    ElMessage.success(`已重新索引，${result.chunk_count} 个分块`)
    await refresh()
  } catch (err) {
    ElMessage.error(getErrorMessage(err))
  } finally {
    reindexingId.value = null
  }
}

async function onDelete(row: DocumentListItem) {
  try {
    await ElMessageBox.confirm(
      `确定删除「${row.filename}」？将向量和元数据一并移除。`,
      '删除文档',
      { type: 'warning' },
    )
    await deleteDocument(row.document_id)
    ElMessage.success('已删除')
    await refresh()
  } catch (err) {
    if (err !== 'cancel' && err !== 'close') {
      ElMessage.error(getErrorMessage(err))
    }
  }
}

function formatTime(iso?: string): string {
  if (!iso) {
    return '-'
  }
  try {
    return new Date(iso).toLocaleString('zh-CN')
  } catch {
    return '-'
  }
}

async function onCreateKnowledgeBase() {
  const name = newKbName.value.trim()
  if (!name) {
    ElMessage.warning('请输入知识库名称')
    return
  }
  try {
    const created = await createKnowledgeBase({ name })
    newKbName.value = ''
    ElMessage.success(`已创建「${created.name}」`)
    await refreshKnowledgeBases()
    uploadKbId.value = created.kb_id
  } catch (err) {
    ElMessage.error(getErrorMessage(err))
  }
}

async function onDeleteKnowledgeBase(kbId: string) {
  if (kbId === 'default') {
    return
  }
  try {
    await ElMessageBox.confirm('确定删除该知识库？库内不能有文档。', '删除知识库', {
      type: 'warning',
    })
    await deleteKnowledgeBase(kbId)
    ElMessage.success('已删除知识库')
    await refreshKnowledgeBases()
  } catch (err) {
    if (err !== 'cancel' && err !== 'close') {
      ElMessage.error(getErrorMessage(err))
    }
  }
}

onMounted(() => {
  void getFeatureFlags()
    .then((flags) => {
      multiKbEnabled.value = flags.multi_kb_enabled
      urlImportEnabled.value = flags.url_import_enabled
    })
    .catch(() => {
      multiKbEnabled.value = false
      urlImportEnabled.value = false
    })
    .finally(() => {
      void refresh()
    })
})

defineExpose({ refresh })
</script>

<template>
  <div class="doc-panel">
    <div v-if="multiKbEnabled" class="kb-section">
      <div class="kb-toolbar">
        <el-input
          v-model="newKbName"
          placeholder="新知识库名称"
          clearable
          class="kb-name-input"
        />
        <el-button type="primary" @click="onCreateKnowledgeBase">
          新建知识库
        </el-button>
      </div>
      <el-table
        v-loading="kbLoading"
        :data="knowledgeBases"
        size="small"
        stripe
        class="kb-table"
      >
        <el-table-column prop="name" label="知识库" min-width="120" />
        <el-table-column prop="kb_id" label="ID" width="120" />
        <el-table-column prop="document_count" label="文档数" width="80" />
        <el-table-column label="操作" width="80">
          <template #default="{ row }">
            <el-button
              v-if="row.kb_id !== 'default'"
              type="danger"
              link
              @click="onDeleteKnowledgeBase(row.kb_id)"
            >
              删除
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>
    <div class="doc-toolbar">
      <el-select
        v-if="multiKbEnabled"
        v-model="uploadKbId"
        placeholder="目标知识库"
        class="upload-kb-select"
      >
        <el-option
          v-for="kb in knowledgeBases"
          :key="kb.kb_id"
          :label="kb.name"
          :value="kb.kb_id"
        />
      </el-select>
      <el-input
        v-if="multiKbEnabled"
        v-model="uploadTags"
        placeholder="标签（逗号分隔，可选）"
        clearable
        class="upload-tags-input"
      />
      <el-upload
        :auto-upload="false"
        :show-file-list="false"
        :disabled="uploading"
        accept=".pdf,.docx,.pptx,.xlsx,.md,.txt"
        @change="onFileChange"
      >
        <el-button type="primary" :loading="uploading">
          上传文档
        </el-button>
      </el-upload>
      <template v-if="urlImportEnabled">
        <el-input
          v-model="importUrl"
          placeholder="粘贴网页链接 (http/https)"
          clearable
          class="import-url-input"
        />
        <el-button
          type="success"
          :loading="urlImporting"
          :disabled="!importUrl.trim()"
          @click="onImportUrl"
        >
          导入网页
        </el-button>
      </template>
      <el-button :loading="loading" @click="refresh">刷新</el-button>
      <span class="hint">支持 pdf / docx / pptx / xlsx / md / txt</span>
    </div>
    <el-table v-loading="loading" :data="documents" stripe style="width: 100%">
      <template #empty>
        <EmptyState
          illustration="docs"
          compact
          title="还没有文档"
          description="点上方「上传文档」导入 pdf / docx / pptx / xlsx / md / txt。"
        />
      </template>
      <el-table-column prop="filename" label="文件名" min-width="180" />
      <el-table-column prop="file_type" label="类型" width="80" />
      <el-table-column
        v-if="multiKbEnabled"
        prop="kb_id"
        label="知识库"
        width="100"
      />
      <el-table-column
        v-if="multiKbEnabled"
        label="标签"
        min-width="120"
      >
        <template #default="{ row }">
          <el-tag
            v-for="tag in row.tags ?? []"
            :key="tag"
            size="small"
            class="doc-tag"
          >
            {{ tag }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="状态" width="100">
        <template #default="{ row }">
          <el-tag
            :type="row.status === 'indexed' ? 'success' : row.status === 'failed' ? 'danger' : 'info'"
            size="small"
          >
            {{ statusMap[row.status] ?? row.status }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="chunk_count" label="分块数" width="90" />
      <el-table-column label="上传时间" width="170">
        <template #default="{ row }">
          {{ formatTime(row.created_at) }}
        </template>
      </el-table-column>
      <el-table-column label="操作" width="160" fixed="right">
        <template #default="{ row }">
          <el-button
            link
            type="primary"
            :loading="reindexingId === row.document_id"
            :disabled="row.status !== 'indexed'"
            @click="onReindex(row)"
          >
            重索引
          </el-button>
          <el-button type="danger" link @click="onDelete(row)">
            删除
          </el-button>
        </template>
      </el-table-column>
    </el-table>
  </div>
</template>

<style scoped>
.doc-panel {
  padding: 16px;
}
.doc-toolbar {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 16px;
}
.hint {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
.kb-section {
  margin-bottom: 16px;
}
.kb-toolbar {
  display: flex;
  gap: 12px;
  margin-bottom: 8px;
  max-width: 480px;
}
.kb-name-input {
  flex: 1;
}
.kb-table {
  max-width: 560px;
}
.upload-kb-select {
  width: 160px;
}
.upload-tags-input {
  width: 200px;
}
.import-url-input {
  width: 280px;
}
.doc-tag {
  margin-right: 4px;
}
</style>
