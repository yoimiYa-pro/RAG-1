<script setup lang="ts">
import { ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import type { SessionListItem } from '@/types/api'
import { formatSessionTime } from '@/utils/datetime'
import EmptyState from '@/components/EmptyState.vue'

defineProps<{
  sessions: SessionListItem[]
  currentSessionId: string | null
  loading?: boolean
  listMode?: 'active' | 'archived'
}>()

const emit = defineEmits<{
  select: [sessionId: string]
  create: []
  rename: [sessionId: string, title: string]
  archive: [sessionId: string]
  restore: [sessionId: string]
  delete: [sessionId: string]
}>()

const renameVisible = ref(false)
const renameTargetId = ref<string | null>(null)
const renameInput = ref('')

function sessionTimeLabel(s: SessionListItem): string {
  return formatSessionTime(s.updated_at ?? s.created_at)
}

function openRename(s: SessionListItem) {
  renameTargetId.value = s.session_id
  renameInput.value = s.title || '新会话'
  renameVisible.value = true
}

function confirmRename() {
  const id = renameTargetId.value
  const title = renameInput.value.trim()
  if (!id || !title) {
    ElMessage.warning('标题不能为空')
    return
  }
  emit('rename', id, title)
  renameVisible.value = false
}

async function onArchive(s: SessionListItem) {
  try {
    await ElMessageBox.confirm('归档后该会话将移至「已归档」，且不可继续提问。', '归档会话', {
      type: 'info',
      confirmButtonText: '归档',
      cancelButtonText: '取消',
    })
    emit('archive', s.session_id)
  } catch {
    /* cancelled */
  }
}

async function onDelete(s: SessionListItem) {
  try {
    await ElMessageBox.confirm('删除后无法恢复，确定删除该会话？', '删除会话', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
    emit('delete', s.session_id)
  } catch {
    /* cancelled */
  }
}

function onMenuCommand(command: string, s: SessionListItem) {
  if (command === 'rename') {
    openRename(s)
  } else if (command === 'archive') {
    void onArchive(s)
  } else if (command === 'restore') {
    emit('restore', s.session_id)
  } else if (command === 'delete') {
    void onDelete(s)
  }
}
</script>

<template>
  <aside class="sidebar">
    <div class="sidebar-header">
      <span>会话</span>
      <el-button
        v-if="listMode !== 'archived'"
        type="primary"
        size="small"
        @click="emit('create')"
      >
        新建
      </el-button>
    </div>
    <el-scrollbar v-loading="loading" class="session-list">
      <div
        v-for="s in sessions"
        :key="s.session_id"
        class="session-item"
        :class="{ active: s.session_id === currentSessionId }"
        @click="emit('select', s.session_id)"
      >
        <div class="session-row">
          <div class="session-main">
            <div class="session-title">
              {{ s.title || '未命名会话' }}
            </div>
            <div class="session-time">{{ sessionTimeLabel(s) }}</div>
          </div>
          <el-dropdown
            trigger="click"
            @click.stop
            @command="(cmd: string) => onMenuCommand(cmd, s)"
          >
            <el-button text class="session-menu-btn" @click.stop>⋯</el-button>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item command="rename">重命名</el-dropdown-item>
                <el-dropdown-item
                  v-if="listMode !== 'archived'"
                  command="archive"
                >
                  归档
                </el-dropdown-item>
                <el-dropdown-item v-else command="restore">
                  恢复
                </el-dropdown-item>
                <el-dropdown-item command="delete" divided>
                  删除
                </el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </div>
      <EmptyState
        v-if="!loading && sessions.length === 0"
        illustration="chat"
        compact
        :title="listMode === 'archived' ? '暂无归档会话' : '暂无会话'"
        :description="
          listMode === 'archived' ? '归档的会话会出现在这里。' : '点右上角「新建」开始。'
        "
      />
    </el-scrollbar>

    <el-dialog
      v-model="renameVisible"
      title="重命名会话"
      width="360px"
      destroy-on-close
    >
      <el-input
        v-model="renameInput"
        maxlength="64"
        show-word-limit
        placeholder="输入会话标题"
        @keyup.enter="confirmRename"
      />
      <template #footer>
        <el-button @click="renameVisible = false">取消</el-button>
        <el-button type="primary" @click="confirmRename">确定</el-button>
      </template>
    </el-dialog>
  </aside>
</template>

<style scoped>
.sidebar {
  width: 260px;
  border-right: 1px solid var(--el-border-color-light);
  display: flex;
  flex-direction: column;
  background: var(--el-fill-color-lighter);
}
.sidebar-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px;
  font-weight: 600;
  border-bottom: 1px solid var(--el-border-color-lighter);
}
.session-list {
  flex: 1;
  padding: 8px;
}
.session-item {
  position: relative;
  padding: 8px 10px;
  margin-bottom: 6px;
  border-radius: 8px;
  cursor: pointer;
  transition: background 0.15s;
}
.session-item:hover {
  background: var(--el-fill-color);
}
.session-item.active {
  background: var(--el-color-primary-light-9);
}
.session-item.active::before {
  content: '';
  position: absolute;
  left: 0;
  top: 8px;
  bottom: 8px;
  width: 3px;
  border-radius: 0 2px 2px 0;
  background: var(--el-color-primary);
}
.session-row {
  display: flex;
  align-items: flex-start;
  gap: 4px;
}
.session-main {
  flex: 1;
  min-width: 0;
}
.session-title {
  font-size: 14px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.session-time {
  font-size: 12px;
  color: var(--el-text-color-secondary);
  margin-top: 4px;
}
.session-menu-btn {
  padding: 4px;
  font-size: 16px;
  line-height: 1;
}
</style>
