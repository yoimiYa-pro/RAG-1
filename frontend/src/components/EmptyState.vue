<script setup lang="ts">
/**
 * 可复用空状态。内置原创线性插画（描边继承墨绿主题色、柔和色块用
 * currentColor 低透明度，随主题自适应），支持标题/副文案、示例查询 chips
 * 与紧凑模式（用于侧栏等窄区域）。
 */
withDefaults(
  defineProps<{
    illustration?: 'search' | 'chat' | 'docs' | 'graph' | 'book'
    title?: string
    description?: string
    examples?: string[]
    examplesLabel?: string
    compact?: boolean
  }>(),
  { illustration: 'book', examplesLabel: '试试这样搜' },
)

const emit = defineEmits<{ example: [text: string] }>()
</script>

<template>
  <div class="empty-state" :class="{ compact }">
    <svg
      class="es-art"
      viewBox="0 0 100 100"
      fill="none"
      stroke="currentColor"
      stroke-width="3.2"
      stroke-linecap="round"
      stroke-linejoin="round"
      aria-hidden="true"
    >
      <!-- 搜索：文档卡 + 放大镜 -->
      <template v-if="illustration === 'search'">
        <rect x="20" y="18" width="46" height="58" rx="7" :fill="undefined" style="fill: currentColor; opacity: 0.08" stroke="none" />
        <rect x="20" y="18" width="46" height="58" rx="7" />
        <path d="M30 34h26" />
        <path d="M30 44h26" />
        <path d="M30 54h17" />
        <circle cx="63" cy="64" r="16" />
        <path d="M75 76l11 11" stroke-width="4" />
      </template>

      <!-- 对话：两个气泡 -->
      <template v-else-if="illustration === 'chat'">
        <path
          d="M18 28a8 8 0 0 1 8-8h30a8 8 0 0 1 8 8v16a8 8 0 0 1-8 8H34l-10 9V52h-2a8 8 0 0 1-8-8Z"
          style="fill: currentColor; opacity: 0.08"
          stroke="none"
        />
        <path d="M18 28a8 8 0 0 1 8-8h30a8 8 0 0 1 8 8v16a8 8 0 0 1-8 8H34l-10 9V52h-2a8 8 0 0 1-8-8Z" />
        <circle cx="30" cy="36" r="2.2" fill="currentColor" stroke="none" />
        <circle cx="40" cy="36" r="2.2" fill="currentColor" stroke="none" />
        <circle cx="50" cy="36" r="2.2" fill="currentColor" stroke="none" />
        <path d="M66 58a6 6 0 0 1 6-6h8a6 6 0 0 1 6 6v9a6 6 0 0 1-6 6h-1v6l-7-6h-6a6 6 0 0 1-6-6Z" />
      </template>

      <!-- 文档：错位叠放的卡片 -->
      <template v-else-if="illustration === 'docs'">
        <rect x="24" y="26" width="42" height="54" rx="6" transform="rotate(-7 45 53)" style="fill: currentColor; opacity: 0.08" stroke="none" />
        <rect x="24" y="26" width="42" height="54" rx="6" transform="rotate(-7 45 53)" />
        <rect x="36" y="24" width="42" height="54" rx="6" style="fill: currentColor; opacity: 0.05" stroke="none" />
        <rect x="36" y="24" width="42" height="54" rx="6" />
        <path d="M46 40h22" />
        <path d="M46 50h22" />
        <path d="M46 60h14" />
      </template>

      <!-- 知识图谱：节点网络 -->
      <template v-else-if="illustration === 'graph'">
        <path d="M30 34 52 26" />
        <path d="M52 26 74 38" />
        <path d="M30 34 42 62" />
        <path d="M52 26 56 56" />
        <path d="M74 38 70 66" />
        <path d="M42 62 70 66" />
        <circle cx="52" cy="26" r="9" style="fill: currentColor; opacity: 0.1" />
        <circle cx="30" cy="34" r="5.5" fill="currentColor" stroke="none" />
        <circle cx="74" cy="38" r="5.5" fill="currentColor" stroke="none" />
        <circle cx="42" cy="62" r="5.5" fill="currentColor" stroke="none" />
        <circle cx="70" cy="66" r="5.5" fill="currentColor" stroke="none" />
        <circle cx="56" cy="56" r="4" fill="currentColor" stroke="none" />
      </template>

      <!-- 书本（通用） -->
      <template v-else>
        <path d="M50 30C40 24 26 24 18 27v42c8-3 22-3 32 3" style="fill: currentColor; opacity: 0.08" stroke="none" />
        <path d="M50 30c10-6 24-6 32-3v42c-8-3-22-3-32 3" style="fill: currentColor; opacity: 0.04" stroke="none" />
        <path d="M50 30C40 24 26 24 18 27v42c8-3 22-3 32 3" />
        <path d="M50 30c10-6 24-6 32-3v42c-8-3-22-3-32 3" />
        <path d="M50 30v42" />
      </template>
    </svg>

    <h3 v-if="title" class="es-title">{{ title }}</h3>
    <p v-if="description" class="es-desc">{{ description }}</p>

    <slot name="extra" />

    <div v-if="examples?.length" class="es-examples">
      <span class="es-examples-label">{{ examplesLabel }}</span>
      <div class="es-chips">
        <button
          v-for="(ex, i) in examples"
          :key="i"
          type="button"
          class="es-chip"
          @click="emit('example', ex)"
        >
          {{ ex }}
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  text-align: center;
  padding: 48px 24px;
  color: var(--el-text-color-secondary);
}
.es-art {
  width: 104px;
  height: 104px;
  color: var(--el-color-primary);
  margin-bottom: 18px;
}
.es-title {
  margin: 0 0 6px;
  font-family: var(--font-serif);
  font-size: 17px;
  font-weight: 600;
  color: var(--el-text-color-primary);
  letter-spacing: 0.01em;
}
.es-desc {
  margin: 0;
  max-width: 360px;
  font-size: 13px;
  line-height: 1.6;
  color: var(--el-text-color-secondary);
}
.es-examples {
  margin-top: 22px;
}
.es-examples-label {
  display: block;
  margin-bottom: 10px;
  font-size: 12px;
  letter-spacing: 0.04em;
  color: var(--el-text-color-placeholder);
}
.es-chips {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 8px;
  max-width: 460px;
}
.es-chip {
  padding: 6px 14px;
  border: 1px solid var(--el-color-primary-light-7);
  border-radius: 999px;
  background: var(--el-color-primary-light-9);
  color: var(--el-color-primary-dark-2);
  font-size: 13px;
  font-family: inherit;
  cursor: pointer;
  transition:
    background 0.15s ease,
    border-color 0.15s ease,
    transform 0.15s ease;
}
.es-chip:hover {
  background: var(--el-color-primary-light-8);
  border-color: var(--el-color-primary-light-5);
  transform: translateY(-1px);
}

/* 紧凑模式：用于侧栏等窄区域 */
.empty-state.compact {
  padding: 28px 12px;
}
.empty-state.compact .es-art {
  width: 64px;
  height: 64px;
  margin-bottom: 10px;
}
.empty-state.compact .es-title {
  font-size: 14px;
}
.empty-state.compact .es-desc {
  font-size: 12px;
}
</style>
