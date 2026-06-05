<script setup lang="ts">
import { ref } from 'vue'
import { ElMessage } from 'element-plus'
import { streamWrite } from '@/api/write'
import { getErrorMessage } from '@/api/http'

const topic = ref('')
const requirements = ref('')
const draft = ref('')
const loading = ref(false)
let abort: AbortController | null = null

async function onGenerate() {
  const t = topic.value.trim()
  if (!t) {
    ElMessage.warning('请输入写作主题')
    return
  }
  abort?.abort()
  abort = new AbortController()
  draft.value = ''
  loading.value = true
  try {
    await streamWrite(
      {
        topic: t,
        requirements: requirements.value.trim() || undefined,
      },
      {
        onToken: (delta) => {
          draft.value += delta
        },
        onError: (code, message) => {
          ElMessage.error(`${code}: ${message}`)
        },
      },
      abort.signal,
    )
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
</script>

<template>
  <div class="writing-panel">
    <div class="writing-form">
      <el-input v-model="topic" placeholder="写作主题" />
      <el-input
        v-model="requirements"
        type="textarea"
        :rows="2"
        placeholder="写作要求（可选）"
      />
      <div class="actions">
        <el-button type="primary" :loading="loading" @click="onGenerate">
          生成草稿
        </el-button>
        <el-button v-if="loading" @click="onStop">停止</el-button>
      </div>
    </div>
    <el-input
      v-model="draft"
      type="textarea"
      :rows="16"
      placeholder="草稿将在此流式显示"
      readonly
    />
  </div>
</template>

<style scoped>
.writing-panel {
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
  height: 100%;
}
.writing-form {
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-width: 720px;
}
.actions {
  display: flex;
  gap: 8px;
}
</style>
