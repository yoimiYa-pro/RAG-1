<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import ChatPanel from '@/components/ChatPanel.vue'
import DocumentPanel from '@/components/DocumentPanel.vue'
import SearchPanel from '@/components/SearchPanel.vue'
import SessionSidebar from '@/components/SessionSidebar.vue'
import SummarizePanel from '@/components/SummarizePanel.vue'
import WritingPanel from '@/components/WritingPanel.vue'
import KnowledgeGraphPanel from '@/components/KnowledgeGraphPanel.vue'
import AppIcon from '@/components/AppIcon.vue'
import { getFeatureFlags } from '@/api/config'
import { getErrorMessage } from '@/api/http'
import {
  createSession,
  deleteSession,
  listSessions,
  setSessionArchived,
  updateSessionTitle,
} from '@/api/sessions'
import type { SessionListItem } from '@/types/api'

const activeSessions = ref<SessionListItem[]>([])
const archivedSessions = ref<SessionListItem[]>([])
const currentSessionId = ref<string | null>(null)
const loadingSessions = ref(false)
const activeTab = ref('chat')
const knowledgeGraphTabVisible = ref(false)
const sessionListTab = ref<'active' | 'archived'>('active')

const displayedSessions = computed(() =>
  sessionListTab.value === 'archived'
    ? archivedSessions.value
    : activeSessions.value,
)

const currentSession = computed(() => {
  const id = currentSessionId.value
  if (!id) {
    return null
  }
  return (
    activeSessions.value.find((s) => s.session_id === id) ??
    archivedSessions.value.find((s) => s.session_id === id) ??
    null
  )
})

const chatReadonly = computed(() => currentSession.value?.archived === true)

function sortSessions(list: SessionListItem[]) {
  return [...list].sort((a, b) => {
    const ta = a.updated_at ? new Date(a.updated_at).getTime() : 0
    const tb = b.updated_at ? new Date(b.updated_at).getTime() : 0
    return tb - ta
  })
}

async function loadSessions(selectLatest = false) {
  loadingSessions.value = true
  try {
    const [active, archived] = await Promise.all([
      listSessions(false),
      listSessions(true),
    ])
    activeSessions.value = sortSessions(active)
    archivedSessions.value = sortSessions(archived)

    const allIds = new Set([
      ...activeSessions.value.map((s) => s.session_id),
      ...archivedSessions.value.map((s) => s.session_id),
    ])

    if (selectLatest && activeSessions.value.length > 0) {
      currentSessionId.value = activeSessions.value[0].session_id
      sessionListTab.value = 'active'
    } else if (currentSessionId.value && !allIds.has(currentSessionId.value)) {
      currentSessionId.value = activeSessions.value[0]?.session_id ?? null
      sessionListTab.value = 'active'
    }
  } catch (err) {
    ElMessage.error(getErrorMessage(err))
  } finally {
    loadingSessions.value = false
  }
}

async function onCreateSession() {
  try {
    await createSession('新会话')
    await loadSessions(true)
    activeTab.value = 'chat'
    sessionListTab.value = 'active'
    ElMessage.success('已创建会话')
  } catch (err) {
    ElMessage.error(getErrorMessage(err))
  }
}

function onSelectSession(id: string) {
  currentSessionId.value = id
  activeTab.value = 'chat'
  if (archivedSessions.value.some((s) => s.session_id === id)) {
    sessionListTab.value = 'archived'
  } else {
    sessionListTab.value = 'active'
  }
}

async function onRenameSession(sessionId: string, title: string) {
  try {
    await updateSessionTitle(sessionId, title)
    await loadSessions()
    ElMessage.success('已重命名')
  } catch (err) {
    ElMessage.error(getErrorMessage(err))
  }
}

async function onArchiveSession(sessionId: string) {
  try {
    await setSessionArchived(sessionId, true)
    await loadSessions()
    if (currentSessionId.value === sessionId) {
      currentSessionId.value = activeSessions.value[0]?.session_id ?? null
    }
    ElMessage.success('已归档')
  } catch (err) {
    ElMessage.error(getErrorMessage(err))
  }
}

async function onRestoreSession(sessionId: string) {
  try {
    await setSessionArchived(sessionId, false)
    await loadSessions()
    sessionListTab.value = 'active'
    currentSessionId.value = sessionId
    ElMessage.success('已恢复')
  } catch (err) {
    ElMessage.error(getErrorMessage(err))
  }
}

async function onDeleteSession(sessionId: string) {
  try {
    await deleteSession(sessionId)
    await loadSessions()
    if (currentSessionId.value === sessionId) {
      const pool =
        sessionListTab.value === 'archived'
          ? archivedSessions.value
          : activeSessions.value
      currentSessionId.value = pool[0]?.session_id ?? null
    }
    ElMessage.success('已删除')
  } catch (err) {
    ElMessage.error(getErrorMessage(err))
  }
}

onMounted(async () => {
  void getFeatureFlags()
    .then((flags) => {
      knowledgeGraphTabVisible.value = flags.knowledge_graph_enabled
    })
    .catch(() => {
      knowledgeGraphTabVisible.value = false
    })
  await loadSessions(true)
  if (!currentSessionId.value) {
    await onCreateSession()
  }
})
</script>

<template>
  <el-container class="app-layout">
    <div class="sidebar-column">
      <div class="brand">
        <div class="brand-head">
          <span class="brand-mark"><AppIcon name="logo" /></span>
          <h1>RAG 个人知识库</h1>
        </div>
        <span class="subtitle">上传文档 · 多轮问答 · 出处可追溯</span>
      </div>
      <el-tabs v-model="sessionListTab" class="session-tabs" stretch>
        <el-tab-pane label="进行中" name="active" />
        <el-tab-pane label="已归档" name="archived" />
      </el-tabs>
      <SessionSidebar
        :sessions="displayedSessions"
        :current-session-id="currentSessionId"
        :loading="loadingSessions"
        :list-mode="sessionListTab"
        @select="onSelectSession"
        @create="onCreateSession"
        @rename="onRenameSession"
        @archive="onArchiveSession"
        @restore="onRestoreSession"
        @delete="onDeleteSession"
      />
    </div>
    <el-main class="app-main">
      <el-tabs v-model="activeTab" class="main-tabs">
        <el-tab-pane name="chat">
          <template #label>
            <span class="tab-label"><AppIcon name="chat" />对话</span>
          </template>
          <ChatPanel
            :session-id="currentSessionId"
            :readonly="chatReadonly"
            @session-updated="loadSessions()"
          />
        </el-tab-pane>
        <el-tab-pane name="docs">
          <template #label>
            <span class="tab-label"><AppIcon name="docs" />文档管理</span>
          </template>
          <DocumentPanel />
        </el-tab-pane>
        <el-tab-pane name="search">
          <template #label>
            <span class="tab-label"><AppIcon name="search" />搜索</span>
          </template>
          <SearchPanel />
        </el-tab-pane>
        <el-tab-pane name="summarize">
          <template #label>
            <span class="tab-label"><AppIcon name="summarize" />总结</span>
          </template>
          <SummarizePanel :active="activeTab === 'summarize'" />
        </el-tab-pane>
        <el-tab-pane name="writing">
          <template #label>
            <span class="tab-label"><AppIcon name="writing" />写作</span>
          </template>
          <WritingPanel />
        </el-tab-pane>
        <el-tab-pane
          v-if="knowledgeGraphTabVisible"
          name="knowledge-graph"
        >
          <template #label>
            <span class="tab-label"><AppIcon name="graph" />知识图谱</span>
          </template>
          <KnowledgeGraphPanel />
        </el-tab-pane>
      </el-tabs>
    </el-main>
  </el-container>
</template>

<style scoped>
.app-layout {
  height: 100vh;
}
.sidebar-column {
  width: 264px;
  display: flex;
  flex-direction: column;
  border-right: 1px solid var(--el-border-color-lighter);
  background: var(--el-fill-color-lighter);
}
.brand {
  position: relative;
  padding: 20px 20px 16px;
  border-bottom: 1px solid var(--el-border-color-lighter);
}
.brand-head {
  display: flex;
  align-items: center;
  gap: 9px;
}
/* 品牌标识：墨绿描边书本，外加一层浅底圆角块衬托 */
.brand-mark {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 30px;
  height: 30px;
  flex-shrink: 0;
  border-radius: 8px;
  background: var(--el-color-primary-light-9);
  color: var(--el-color-primary);
  font-size: 19px;
}
.brand h1 {
  margin: 0;
  font-family: var(--font-serif);
  font-size: 18px;
  font-weight: 600;
  letter-spacing: 0.02em;
  color: var(--el-color-primary);
}
.subtitle {
  display: block;
  margin-top: 7px;
  font-size: 12px;
  letter-spacing: 0.01em;
  color: var(--el-text-color-secondary);
}
.session-tabs {
  padding: 8px 12px 0;
}
.session-tabs :deep(.el-tabs__header) {
  margin: 0;
}
.app-main {
  padding: 0;
  height: 100vh;
  overflow: hidden;
}
.main-tabs {
  height: 100%;
  display: flex;
  flex-direction: column;
}
.main-tabs :deep(.el-tabs__header) {
  margin: 0;
  padding: 0 20px;
  border-bottom: 1px solid var(--el-border-color-light);
  background: var(--el-bg-color);
}
.main-tabs :deep(.el-tabs__item) {
  font-size: 14px;
}
.tab-label {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.tab-label .app-icon {
  width: 16px;
  height: 16px;
}
.main-tabs :deep(.el-tabs__content) {
  flex: 1;
  overflow: hidden;
}
.main-tabs :deep(.el-tab-pane) {
  height: 100%;
}
</style>
